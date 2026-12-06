"""Compare Claude models on the parking pass assistant's test cases.

Runs every case in week-06/test-cases.csv on each model, decides PASS or FAIL the same
way as week-06/evaluate.py (its code checks, then your p/f where ask_me is yes), and
adds one line per case to week-07/runs/compare.jsonl. Prices come from
week-07/prices.csv. Ends with a summary for each model: passed (N of M), cost per run
(the average cost of one case), and average seconds per run.

    .venv/bin/python week-07/compare.py
    .venv/bin/python week-07/compare.py --model claude-sonnet-5-5
    .venv/bin/python week-07/compare.py --summary    # figures from the whole log, no Claude calls

Run it in the Terminal app: cases marked ask_me need typed answers.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

WEEK_DIR = Path(__file__).resolve().parent
REPO_DIR = WEEK_DIR.parent
PRICES_FILE = WEEK_DIR / "prices.csv"
LOG_FILE = WEEK_DIR / "runs" / "compare.jsonl"
DEFAULT_MODELS = ["claude-opus-5-5", "claude-sonnet-5-5"]
PRICE_COLUMNS = ["model", "input_per_million", "output_per_million"]

# Reuse Week 6's case setup and checks unchanged (it also makes capstone/ importable).
sys.path.insert(0, str(REPO_DIR / "week-06"))
import evaluate  # noqa: E402
from evaluate import RESULTS, CaseError, ask_person, code_checks, make_data, outcome, snapshot  # noqa: E402

import anthropic  # noqa: E402
from parking import ParkingError, handle_request, load_api_key  # noqa: E402


class PriceError(Exception):
    """A problem with prices.csv."""


def load_prices() -> dict[str, tuple[float, float]]:
    """model -> (input $ per million tokens, output $ per million tokens)."""
    path = PRICES_FILE
    if not path.is_file():
        raise PriceError(f"Price file not found: {path}")
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if [c.strip() for c in (reader.fieldnames or [])] != PRICE_COLUMNS:
            raise PriceError(f"{path.name} must have the header {','.join(PRICE_COLUMNS)}")
        prices = {}
        for row in reader:
            try:
                prices[row["model"].strip()] = (float(row["input_per_million"]), float(row["output_per_million"]))
            except (TypeError, ValueError):
                raise PriceError(f"{path.name} has a bad price for {row.get('model')!r}") from None
    return prices


def case_cost(input_tokens: int, output_tokens: int, price: tuple[float, float]) -> float:
    return (input_tokens * price[0] + output_tokens * price[1]) / 1_000_000


def run_case(case: dict, model: str, client) -> dict:
    """Run one case on one model. Returns the reply, token and time totals, and FAIL reasons."""
    usage = {"input_tokens": 0, "output_tokens": 0, "seconds": 0.0}
    if case["expected_result"] not in RESULTS:
        return {"output": "", "usage": usage,
                "reasons": [f"expected_result must be one of {', '.join(sorted(RESULTS))}"]}
    with tempfile.TemporaryDirectory() as tmp:
        try:
            data = make_data(case, Path(tmp))
            today = date.fromisoformat(case["today"])
        except (CaseError, ValueError) as e:
            return {"output": "", "usage": usage, "reasons": [f"bad test case: {e}"]}
        before = snapshot(data)
        try:
            result = handle_request(case["request"], case["user"], today, data, client, model=model)
        except ParkingError as e:
            return {"output": f"Error: {e}", "usage": e.usage or usage, "reasons": [f"assistant error: {e}"]}
        after = snapshot(data)

    reply = result["reply"]
    what, detail = outcome(before, after, result["actions"], case["user"])
    reasons = code_checks(case, what, detail, after, reply)
    if not reasons and (case["ask_me"] or "").strip().lower() == "yes":
        print(f"\n[{model}]", file=sys.stderr)
        why = ask_person(case, reply)
        if why:
            reasons = [why]
    return {"output": reply, "usage": result["usage"], "reasons": reasons}


def log_line(record: dict) -> None:
    """Add one line to the log. The file is only ever appended to."""
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare Claude models on week-06/test-cases.csv.")
    parser.add_argument("--model", nargs="+", default=DEFAULT_MODELS, metavar="MODEL",
                        help=f"One or more model names (default: {' '.join(DEFAULT_MODELS)}).")
    parser.add_argument("--summary", action="store_true",
                        help="Print each model's figures from the log only; makes no Claude calls.")
    args = parser.parse_args(argv)
    models = list(dict.fromkeys(args.model))  # drop repeats, keep order

    # Prices first: stop before any Claude call if a model can't be priced.
    try:
        prices = load_prices()
    except PriceError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    missing = [m for m in models if m not in prices]
    if missing:
        print(f"Error: no price in {PRICES_FILE.name} for {', '.join(missing)}. "
              f"Add a row for it before running.", file=sys.stderr)
        return 1
    if args.summary:
        return summary_from_log(models, prices)

    with evaluate.CASES_FILE.open(newline="", encoding="utf-8-sig") as f:
        cases = list(csv.DictReader(f))
    needed = {"id", "request", "user", "today", "date", "passes", "expected_result", "must_say", "ask_me"}
    if not cases or needed - set(cases[0]):
        print(f"Error: test-cases.csv is missing columns: {', '.join(sorted(needed - set(cases[0] if cases else {})))}",
              file=sys.stderr)
        return 1

    needs_person = [c["id"] for c in cases if (c["ask_me"] or "").strip().lower() == "yes"]
    if needs_person and not sys.stdin.isatty():
        print(f"Error: {', '.join(needs_person)} need your PASS/FAIL judgment, but this window can't take "
              "typed answers. Run the comparison in the Terminal app.", file=sys.stderr)
        return 1

    try:
        client = anthropic.Anthropic(api_key=load_api_key())
    except ParkingError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    records = []
    for model in models:
        print(f"\n=== {model} ===", flush=True)
        for case in cases:
            print(f"Running {case['id']}...", file=sys.stderr, flush=True)
            done = run_case(case, model, client)
            u = done["usage"]
            result = "FAIL" if done["reasons"] else "PASS"
            record = {
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "model": model,
                "case_id": case["id"],
                "input": case["request"],
                "output": done["output"],
                "input_tokens": u["input_tokens"],
                "output_tokens": u["output_tokens"],
                "seconds": round(u["seconds"], 2),
                "result": result,
            }
            log_line(record)
            records.append(record)
            line = f"{case['id']} PASS" if result == "PASS" else f"{case['id']} FAIL: {'; '.join(done['reasons'])}"
            print(line, flush=True)

    print_summary("Summary (this run)", records, models, prices)
    print(f"\nLogged to {LOG_FILE}", file=sys.stderr)
    return 0


def print_summary(title: str, records: list[dict], models: list[str], prices: dict) -> None:
    """For each model: passed N of M, cost per run (the average cost of one case), and average seconds."""
    print(f"\n=== {title} ===", flush=True)
    for model in models:
        runs = [r for r in records if r["model"] == model]
        print(model)
        if not runs:
            print("  No runs logged.")
            continue
        passed = sum(r["result"] == "PASS" for r in runs)
        cost = sum(case_cost(r["input_tokens"], r["output_tokens"], prices[model]) for r in runs) / len(runs)
        seconds = sum(r["seconds"] for r in runs) / len(runs)
        print(f"  Passed: {passed} of {len(runs)}")
        print(f"  Cost per run: ${cost:.4f}")
        print(f"  Average seconds per run: {seconds:.1f}", flush=True)


def summary_from_log(models: list[str], prices: dict) -> int:
    """Print each model's figures from every run in compare.jsonl. Reads the log only; no Claude calls."""
    if not LOG_FILE.is_file():
        print(f"Error: no log yet at {LOG_FILE}", file=sys.stderr)
        return 1
    with LOG_FILE.open(encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]
    for model in models:
        print(f"\n=== {model} ===")
        for r in records:
            if r["model"] == model:
                print(f"{r['case_id']} {r['result']}")
    print_summary(f"Summary (all runs in {LOG_FILE.name})", records, models, prices)
    return 0


if __name__ == "__main__":
    sys.exit(main())
