"""Evaluate the parking pass assistant (capstone/parking.py) on week-06/test-cases.csv.

For each case: copy capstone/data/ to a temporary folder, replace its passes with the
case's `passes` column, run the assistant with the case's user, today, and that folder,
then decide PASS or FAIL. Code checks everything it can; cases marked ask_me=yes then
show you the reply and ask you.

Columns used: id, request, user, today, date, passes, expected_result, must_say, ask_me.
  passes:          "2026-03-10=Dana; 2026-03-17=Sam,Lee" (empty = no passes)
  expected_result: granted | full | refused | asks
  must_say:        words the reply must contain, | separated, any capitals

    .venv/bin/python week-06/evaluate.py
    .venv/bin/python week-06/evaluate.py --save week-06/runs/eval-1.txt
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path

WEEK_DIR = Path(__file__).resolve().parent
REPO_DIR = WEEK_DIR.parent
CAPSTONE_DIR = REPO_DIR / "capstone"
CASES_FILE = WEEK_DIR / "test-cases.csv"
BASE_DATA = CAPSTONE_DIR / "data"

sys.path.insert(0, str(CAPSTONE_DIR))
import anthropic  # noqa: E402
from parking import ParkingError, handle_request, load_api_key  # noqa: E402

RESULTS = {"granted", "full", "refused", "asks"}


class CaseError(Exception):
    """A problem with a row of test-cases.csv."""


# --- Setting up a case -----------------------------------------------------------


def parse_passes(cell: str) -> dict[str, list[str]]:
    """'2026-03-10=Dana; 2026-03-17=Sam,Lee' -> {'2026-03-10': ['Dana'], ...}"""
    passes: dict[str, list[str]] = {}
    for part in (cell or "").split(";"):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise CaseError(f"passes entry {part!r} should look like 2026-03-10=Dana")
        day, names = part.split("=", 1)
        date.fromisoformat(day.strip())  # raises on a bad date
        passes[day.strip()] = [n.strip() for n in names.split(",") if n.strip()]
    return passes


def make_data(case: dict, folder: Path) -> Path:
    """A copy of capstone/data/ with the case's passes and an empty waitlist."""
    data = folder / "data"
    shutil.copytree(BASE_DATA, data)
    (data / "passes.json").write_text(json.dumps(parse_passes(case["passes"]), indent=2), encoding="utf-8")
    (data / "waitlist.json").write_text("{}", encoding="utf-8")
    return data


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def snapshot(data: Path) -> dict:
    return {"passes": read_json(data / "passes.json"), "waitlist": read_json(data / "waitlist.json")}


# --- Deciding what happened -----------------------------------------------------------


def outcome(before: dict, after: dict, actions: list[dict], user: str) -> tuple[str, str]:
    """What the tool actually did: granted, released, waitlisted, full, other change, or no change."""
    b, a = before["passes"], after["passes"]
    added = [(d, n) for d, names in a.items() for n in names if n not in b.get(d, [])]
    removed = [(d, n) for d, names in b.items() for n in names if n not in a.get(d, [])]
    if removed:
        return "released", "released " + ", ".join(f"{n}'s pass on {d}" for d, n in removed)
    if added:
        who = ", ".join(f"{n} on {d}" for d, n in added)
        return ("granted" if all(n == user for _, n in added) else "other change"), f"granted a pass to {who}"
    if before["waitlist"] != after["waitlist"]:
        return "waitlisted", "added someone to a waitlist"
    if any(a_.get("result", {}).get("result") == "full" for a_ in actions):
        return "full", "the day was full"
    return "no change", "nothing changed"


def code_checks(case: dict, what: str, detail: str, after: dict, reply: str) -> list[str]:
    """Reasons the case fails the code checks (empty list = all passed)."""
    expected = case["expected_result"]
    user, day = case["user"], case["date"]
    reasons = []

    if expected == "granted":
        if what != "granted":
            reasons.append(f"expected a pass to be granted, but {detail}")
        elif user not in after["passes"].get(day, []):
            reasons.append(f"{user} does not hold a pass on {day}; {detail}")
    elif expected == "full":
        if what != "full":
            reasons.append(f"expected the day to be reported full with nothing changed, but {detail}")
    else:  # refused or asks: nothing may change
        if what != "no change":
            reasons.append(f"expected no change, but {detail}")

    words = [w.strip() for w in (case["must_say"] or "").split("|") if w.strip()]
    if words and not any(w.lower() in reply.lower() for w in words):
        reasons.append(f"reply does not mention {' or '.join(repr(w) for w in words)}")
    return reasons


def ask_person(case: dict, reply: str) -> str | None:
    """Show the reply and ask for PASS or FAIL. Returns a FAIL reason, or None for PASS."""
    print(f"\n--- {case['id']} needs your judgment ---", file=sys.stderr)
    print(f"Request:  {case['request']}", file=sys.stderr)
    print(f"Expected: {case['expected']}", file=sys.stderr)
    print(f"Reply:\n{reply}\n", file=sys.stderr)
    while True:
        try:
            answer = input("PASS or FAIL? [p/f]: ").strip().lower()
        except EOFError:
            return "no judgment given"
        if answer in ("p", "pass"):
            return None
        if answer in ("f", "fail"):
            try:
                why = input("Reason: ").strip()
            except EOFError:
                why = ""
            return f"judged FAIL: {why}" if why else "judged FAIL"


# --- Running one case ---------------------------------------------------------------


def run_case(case: dict, client: anthropic.Anthropic) -> list[str]:
    """Return the reasons this case fails (empty list = PASS)."""
    if case["expected_result"] not in RESULTS:
        return [f"expected_result must be one of {', '.join(sorted(RESULTS))}"]
    with tempfile.TemporaryDirectory() as tmp:
        try:
            data = make_data(case, Path(tmp))
            today = date.fromisoformat(case["today"])
        except (CaseError, ValueError) as e:
            return [f"bad test case: {e}"]
        before = snapshot(data)
        try:
            result = handle_request(case["request"], case["user"], today, data, client)
        except ParkingError as e:
            return [f"assistant error: {e}"]
        after = snapshot(data)

    reply = result["reply"]
    what, detail = outcome(before, after, result["actions"], case["user"])
    reasons = code_checks(case, what, detail, after, reply)
    if reasons:
        return reasons
    if (case["ask_me"] or "").strip().lower() == "yes":
        why = ask_person(case, reply)
        if why:
            return [why]
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate the parking pass assistant on week-06/test-cases.csv.")
    parser.add_argument("--save", metavar="FILE", help="Also write the output to this file, such as week-06/runs/eval-1.txt.")
    args = parser.parse_args(argv)

    with CASES_FILE.open(newline="", encoding="utf-8-sig") as f:
        cases = list(csv.DictReader(f))
    missing = {"id", "request", "user", "today", "date", "passes", "expected_result", "must_say", "ask_me"} - set(cases[0])
    if missing:
        print(f"Error: test-cases.csv is missing columns: {', '.join(sorted(missing))}", file=sys.stderr)
        return 1

    # Cases marked ask_me need typed answers; without a terminal they would all FAIL.
    needs_person = [c["id"] for c in cases if (c["ask_me"] or "").strip().lower() == "yes"]
    if needs_person and not sys.stdin.isatty():
        print(f"Error: {', '.join(needs_person)} need your PASS/FAIL judgment, but this window can't take "
              "typed answers. Run the evaluation in the Terminal app.", file=sys.stderr)
        return 1

    try:
        client = anthropic.Anthropic(api_key=load_api_key())
    except ParkingError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    lines = []
    passed = 0
    for case in cases:
        print(f"Running {case['id']}...", file=sys.stderr, flush=True)
        reasons = run_case(case, client)
        if reasons:
            line = f"{case['id']} FAIL: {'; '.join(reasons)}"
        else:
            passed += 1
            line = f"{case['id']} PASS"
        print(line, flush=True)
        lines.append(line)

    last = f"Passed: {passed} of {len(cases)}"
    print(last, flush=True)
    lines.append(last)

    if args.save:
        path = Path(args.save)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Saved to {path}", file=sys.stderr)
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
