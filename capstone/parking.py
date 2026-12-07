"""Parking Pass Assistant (v1).

A contractor or manager types a request in plain language. Claude reads it, calls
tools to check and change the pass schedule, and replies. The claim rules are
enforced in code (passes.py); the full rules from rules.md are in the system prompt
so Claude can answer policy questions and explain refusals.

    .venv/bin/python capstone/parking.py --user Dana --today 2026-03-02 \
        --request "I would like a pass for Tuesday March 10th"

Prints JSON: {"reply": ..., "actions": [...], "changed": true|false, "usage": {...}}.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import date, datetime
from pathlib import Path

import anthropic

from passes import Desk, Store, nice, parse_date

MODEL = "claude-sonnet-5-5"  # chosen in Week 7: same quality as Opus on the tests, cheaper and faster
MAX_TOKENS = 16000
MAX_ROUNDS = 10

CAPSTONE_DIR = Path(__file__).resolve().parent
REPO_DIR = CAPSTONE_DIR.parent
RULES_FILE = CAPSTONE_DIR / "rules.md"
DEFAULT_DATA = CAPSTONE_DIR / "data"
# Every request is logged, one JSON line each. Real use (this file's command line and the
# web page, web.py) goes to log.jsonl; requests from test programs (week-06, week-07) go to
# test-log.jsonl.
# Only the tool writes these files.
LOG_FILE = CAPSTONE_DIR / "runs" / "log.jsonl"
TEST_LOG_FILE = CAPSTONE_DIR / "runs" / "test-log.jsonl"
# The key file sits in the folder above the repository. It is read, never written or printed.
KEY_FILE = REPO_DIR.parent / "API-Key.txt"

TOOLS = [
    {
        "name": "check_day",
        "description": "Look up one day: whether passes are allowed, why not (weekend, federal "
                       "holiday, blackout), whether it is in the booking window, open slots, and "
                       "waitlist length.",
        "input_schema": {
            "type": "object",
            "properties": {"date": {"type": "string", "description": "YYYY-MM-DD"}},
            "required": ["date"],
        },
    },
    {
        "name": "my_passes",
        "description": "List the current user's passes, waitlist entries, denial count, and "
                       "booking window.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "claim_pass",
        "description": "Claim a pass for the current user on one date. The rules are checked in "
                       "code; the result is granted, full (offer the waitlist), or refused with "
                       "a reason.",
        "input_schema": {
            "type": "object",
            "properties": {"date": {"type": "string", "description": "YYYY-MM-DD"}},
            "required": ["date"],
        },
    },
    {
        "name": "join_waitlist",
        "description": "Put the current user on the waitlist for a full day. Only use this when "
                       "the user asks to join the waitlist.",
        "input_schema": {
            "type": "object",
            "properties": {"date": {"type": "string", "description": "YYYY-MM-DD"}},
            "required": ["date"],
        },
    },
    {
        "name": "release_pass",
        "description": "Release a pass on one date. holder is whose pass it is; leave it out for "
                       "the current user's own pass.",
        "input_schema": {
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "YYYY-MM-DD"},
                "holder": {"type": "string", "description": "Name of the pass holder"},
            },
            "required": ["date"],
        },
    },
]


class ParkingError(Exception):
    """A problem that stops the assistant.

    usage holds the tokens and seconds spent before the problem, so they can still be counted.
    """

    usage: dict | None = None


def load_api_key() -> str:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if key:
        return key
    if not KEY_FILE.is_file():
        raise ParkingError(f"No API key found. Set ANTHROPIC_API_KEY or put the key in {KEY_FILE}.")
    key = KEY_FILE.read_text(encoding="utf-8").strip()
    if not key:
        raise ParkingError(f"API key file is empty: {KEY_FILE}")
    return key


def system_prompt(desk: Desk) -> str:
    rules = RULES_FILE.read_text(encoding="utf-8").strip()
    start, end = desk.window()
    role = desk.role or "not a registered contractor or manager"
    return f"""You are the parking pass assistant for a government contractor office. Contractors
and the manager send you requests in plain language: claiming a pass, releasing one,
joining a waitlist, or asking about the rules.

Today is {nice(desk.today)} ({desk.today.isoformat()}).
The person writing to you is {desk.user} ({role}). Every tool acts as {desk.user}.
The booking window is {nice(start)} to {nice(end)}.

How to work:
- Turn the dates in the request into YYYY-MM-DD before calling a tool. If a date could mean
  two different days (for example "next Monday"), do not claim anything: ask which date
  they mean, naming both.
- Before you ask which date they mean or offer any dates to choose from, call my_passes
  and only offer dates they could actually claim. If they already hold a pass on one of
  those dates, say so instead of offering it. If a rule (one pass per week, the 2-pass
  cap, the booking window) rules out a date, say which rule.
- Use the tools to check and change passes. Never say a pass was granted, released, or
  waitlisted unless a tool result says so.
- If a tool refuses, explain the reason in plain words. If a day is full, offer the
  waitlist; only join it if they ask.
- Only change another person's pass if the person writing is the manager.
- Keep replies short and friendly, and state the full date of any pass you mention.

The parking pass rules:

{rules}"""


def log_run(log_file: Path, model: str, request: str, output: str, usage: dict) -> None:
    """Append one line to the run log. The file is only ever appended to."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "model": model,
        "input": request,
        "output": output,
        "input_tokens": usage["input_tokens"],
        "output_tokens": usage["output_tokens"],
        "seconds": round(usage["seconds"], 2),
    }
    with log_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def handle_request(request: str, user: str, today: date, data_dir: Path,
                   client: anthropic.Anthropic | None = None, model: str = MODEL,
                   log_file: Path = TEST_LOG_FILE) -> dict:
    """Run one request and return {"reply", "actions", "changed", "usage"}. Saves the data if it changed.

    usage is {"input_tokens", "output_tokens", "seconds"}, totaled across every Claude call
    for this request (thinking tokens are part of output_tokens; seconds is time spent
    waiting on the API). Every request, including one that ends in an error, is logged to
    log_file: test-log.jsonl unless the caller says otherwise (the command line uses log.jsonl).
    """
    usage = {"input_tokens": 0, "output_tokens": 0, "seconds": 0.0}
    try:
        result = _handle(request, user, today, data_dir, client, model, usage)
    except ParkingError as e:
        e.usage = usage
        log_run(log_file, model, request, f"Error: {e}", usage)
        raise
    log_run(log_file, model, request, result["reply"], usage)
    return result


def _handle(request: str, user: str, today: date, data_dir: Path,
            client: anthropic.Anthropic | None, model: str, usage: dict) -> dict:
    request = request.strip()
    if not request:
        raise ParkingError("The request is empty.")
    store = Store.load(data_dir)
    desk = Desk(store, user, today)
    client = client or anthropic.Anthropic(api_key=load_api_key())

    messages = [{"role": "user", "content": f"<request>\n{request}\n</request>"}]
    actions = []
    for _ in range(MAX_ROUNDS):
        started = time.perf_counter()
        try:
            response = client.beta.messages.create(
                model=model,
                max_tokens=MAX_TOKENS,
                system=system_prompt(desk),
                tools=TOOLS,
                messages=messages,
                output_config={"effort": "medium"},
                # If a safety classifier declines, the API retries on a fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.AuthenticationError:
            raise ParkingError(f"The API key in {KEY_FILE} was rejected.") from None
        except anthropic.RateLimitError:
            raise ParkingError("Rate limited by the API. Wait a minute and try again.") from None
        except anthropic.APIStatusError as e:
            raise ParkingError(f"API error {e.status_code}: {e.message}") from None
        except anthropic.APIConnectionError:
            raise ParkingError("Could not reach the API. Check your internet connection.") from None
        finally:
            usage["seconds"] += time.perf_counter() - started
        usage["input_tokens"] += response.usage.input_tokens
        usage["output_tokens"] += response.usage.output_tokens

        if response.stop_reason == "refusal":
            raise ParkingError("Claude declined to answer this request.")
        # Keep the whole response (thinking blocks included) in the conversation.
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            reply = "".join(b.text for b in response.content if b.type == "text").strip()
            if desk.changed:
                store.save()
            usage["seconds"] = round(usage["seconds"], 2)
            return {"reply": reply, "actions": actions, "changed": desk.changed, "usage": usage}

        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            result = desk.run(block.name, dict(block.input or {}))
            actions.append({"tool": block.name, "input": block.input, "result": result})
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(result)})
        messages.append({"role": "user", "content": results})

    raise ParkingError(f"No reply after {MAX_ROUNDS} rounds of tool calls.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Parking Pass Assistant.")
    parser.add_argument("--user", required=True, help="Who is sending the request (from the data's people.json).")
    parser.add_argument("--request", required=True, help="The request, in plain language.")
    parser.add_argument("--today", default=date.today().isoformat(), help="Today's date, YYYY-MM-DD (default: the real date).")
    parser.add_argument("--data", default=str(DEFAULT_DATA), help="Folder of data files (default: capstone/data).")
    args = parser.parse_args(argv)

    try:
        today = parse_date(args.today)
        data_dir = Path(args.data)
        if not data_dir.is_dir():
            raise ParkingError(f"Data folder not found: {data_dir}")
        result = handle_request(args.request, args.user, today, data_dir, log_file=LOG_FILE)
    except (ParkingError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
