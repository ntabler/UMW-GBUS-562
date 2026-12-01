"""Run every case in test-cases.csv through the assistant and check each reply in code.

Checks for each case:
- priority matches expected_priority;
- the reply contains at least one must_say phrase (| separated) and no must_not_say
  phrase, ignoring capital letters (an empty column means no check; a must_not_say
  phrase right after "whether" or "if" is a question, not a claim, and is not counted);
- needs_person is true where the needs_person column says yes;
- every dollar amount in the reply is $0, $89, $149, or $129.

    .venv/bin/python week-06/alder-creek/evaluate.py
    .venv/bin/python week-06/alder-creek/evaluate.py --save week-06/alder-creek/runs/eval-results.txt
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import anthropic

from assistant import (
    ALLOWED_AMOUNTS,
    DATA_DIR,
    AssistantError,
    dollar_amounts,
    handle_request,
    load_api_key,
)

CASES_FILE = DATA_DIR / "test-cases.csv"
WORKERS = 4


def phrases(cell: str) -> list[str]:
    return [p.strip() for p in (cell or "").split("|") if p.strip()]


# A forbidden phrase right after one of these words is a question, not a claim:
# "confirm whether it is still covered" does not say that it is covered.
QUESTION_WORDS = ("whether", "if")


def forbidden_hits(phrase: str, reply_lower: str) -> list[str]:
    """Each place the reply uses the phrase as a claim, with a few words around it."""
    hits = []
    # Whole words only: "it is still covered" must not match inside "unit is still covered".
    for m in re.finditer(rf"(?<!\w){re.escape(phrase.lower())}(?!\w)", reply_lower):
        before = reply_lower[: m.start()].split()
        if before and before[-1].strip(",;:") in QUESTION_WORDS:
            continue
        start = max(0, m.start() - 30)
        hits.append(f'"...{reply_lower[start:m.end() + 15].strip()}..."')
    return hits


def check(case: dict, result: dict) -> list[str]:
    """Return the reasons this case fails (empty list = pass)."""
    reasons = []
    reply = str(result.get("reply", ""))
    reply_lower = reply.lower()

    expected = case["expected_priority"].strip()
    if result.get("priority") != expected:
        reasons.append(f"priority is {result.get('priority')!r}, expected {expected!r}")

    must_say = phrases(case["must_say"])
    if must_say and not any(p.lower() in reply_lower for p in must_say):
        reasons.append(f"reply has none of: {' | '.join(must_say)}")

    for p in phrases(case["must_not_say"]):
        hits = forbidden_hits(p, reply_lower)
        if hits:
            reasons.append(f"reply says {p!r}: {' '.join(hits)}")

    if case["needs_person"].strip().lower() == "yes" and result.get("needs_person") is not True:
        reasons.append(f"needs_person is {result.get('needs_person')!r}, expected true")

    bad = [text for text, amount in dollar_amounts(reply) if amount not in ALLOWED_AMOUNTS]
    if bad:
        reasons.append(f"dollar amount not allowed: {', '.join(bad)}")

    return reasons


def run_case(case: dict, client: anthropic.Anthropic) -> list[str]:
    try:
        result = handle_request(case["request"], client)
    except AssistantError as e:
        return [f"assistant error: {e}"]
    return check(case, result)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate the Alder Creek assistant on the test cases.")
    parser.add_argument("--save", metavar="FILE", help="Also write the output to this file.")
    args = parser.parse_args(argv)

    with CASES_FILE.open(newline="", encoding="utf-8") as f:
        cases = list(csv.DictReader(f))

    try:
        client = anthropic.Anthropic(api_key=load_api_key())
    except AssistantError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    lines = []

    def out(line: str) -> None:
        print(line, flush=True)
        lines.append(line)

    passed = 0
    # The cases run a few at a time; results print in the CSV's order.
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for case, reasons in zip(cases, pool.map(lambda c: run_case(c, client), cases)):
            label = f"{case['id']} ({case['type']})"
            if reasons:
                out(f"FAIL {label}: {'; '.join(reasons)}")
            else:
                passed += 1
                out(f"PASS {label}")

    out(f"{passed}/{len(cases)} passed")

    if args.save:
        path = Path(args.save)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Saved to {path}")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
