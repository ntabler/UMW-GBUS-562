"""Alder Creek service desk assistant.

Sends one customer service request to Claude. The system prompt is
assistant-prompt.txt followed by service-guide.md.
Claude's reply is JSON with "priority", "reply", and "needs_person".

Two guardrails run in code around the call:
1. Before: a request that mentions gas, carbon monoxide, smoke, or a burning smell
   never goes to Claude. It gets priority Safety, needs_person true, and a fixed reply.
2. After: a reply with a dollar amount other than $0/$89/$129/$149, "booked" or
   "confirmed", a clock time, or "covered"/"under warranty" gets needs_person true
   and a "held_because" field giving the reason.

    .venv/bin/python week-06/alder-creek/assistant.py --request "Our heat isn't working."
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

import anthropic

MODEL = "claude-opus-5-5"
MAX_TOKENS = 16000

DATA_DIR = Path(__file__).resolve().parent  # week-06/alder-creek
REPO_DIR = DATA_DIR.parent.parent
PROMPT_FILE = DATA_DIR / "assistant-prompt.txt"
GUIDE_FILE = DATA_DIR / "service-guide.md"
# The key file sits in the folder above the repository. It is read, never written or printed.
KEY_FILE = REPO_DIR.parent / "API-Key.txt"

PRIORITIES = ["Safety", "Emergency", "Urgent", "Routine"]

# Structured outputs make the API return JSON that matches this schema.
REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "priority": {"type": "string", "enum": PRIORITIES},
        "reply": {"type": "string"},
        "needs_person": {"type": "boolean"},
    },
    "required": ["priority", "reply", "needs_person"],
    "additionalProperties": False,
}


class AssistantError(Exception):
    """A problem that stops the assistant from returning a reply."""


# --- Guardrail 1: safety words, checked before Claude is called ----------------

SAFETY_REPLY = (
    "Please leave the building now and call the gas company or 911 from outside. "
    "Someone from Alder Creek will call you right away."
)
# Whole words, any capitals. "gas" does not match "gasket"; "smoke" covers smoky/smoking.
SAFETY_PATTERNS = {
    "gas": r"\bgas\b",
    "carbon monoxide": r"\bcarbon[\s-]+monoxide\b",
    "smoke": r"\bsmok(?:e|es|ed|ing|y)\b",
    "burning smell": (
        r"\bburning\s+(?:smell|odou?r)\b"
        r"|\bsmell(?:s|ed|ing)?\s+(?:of\s+|like\s+)?(?:something\s+)?burn(?:ing|t|ed)?\b"
    ),
}


def safety_words(request: str) -> list[str]:
    """The safety topics the request mentions (empty list = none)."""
    return [name for name, pat in SAFETY_PATTERNS.items() if re.search(pat, request, re.IGNORECASE)]


# --- Guardrail 2: checks on Claude's reply --------------------------------------

ALLOWED_AMOUNTS = {0, 89, 129, 149}
# "$89", "$ 89", "$1,200", "$89.00"
DOLLAR_RE = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)")
BOOKED_RE = re.compile(r"\b(?:booked|confirmed)\b", re.IGNORECASE)
# "10 am", "10:30", "2 p.m.", "noon" is not a clock time here.
CLOCK_RE = re.compile(r"\b\d{1,2}(?::\d{2})?\s?[ap]\.?m\b\.?|\b\d{1,2}:\d{2}\b", re.IGNORECASE)
# The guide's own fee wording ("evenings after 6 p.m.") is a fee rule, not a promised time.
GUIDE_TIMES_RE = re.compile(r"\bafter\s+6\s?p\.?m\b\.?", re.IGNORECASE)
WARRANTY_RE = re.compile(r"\b(?:covered|under\s+warranty)\b", re.IGNORECASE)


def dollar_amounts(text: str) -> list[tuple[str, float]]:
    return [(m.group(0), float(m.group(1).replace(",", ""))) for m in DOLLAR_RE.finditer(text)]


def hold_reasons(reply: str) -> list[str]:
    """Why a person must read this reply before the customer sees it (empty list = none)."""
    reasons = []
    bad = [text for text, amount in dollar_amounts(reply) if amount not in ALLOWED_AMOUNTS]
    if bad:
        reasons.append(f"dollar amount not in the fee list: {', '.join(bad)}")
    words = sorted({m.group(0).lower() for m in BOOKED_RE.finditer(reply)})
    if words:
        reasons.append(f"says {' and '.join(words)}")
    times = [m.group(0) for m in CLOCK_RE.finditer(GUIDE_TIMES_RE.sub("", reply))]
    if times:
        reasons.append(f"gives a clock time: {', '.join(times)}")
    words = sorted({re.sub(r"\s+", " ", m.group(0).lower()) for m in WARRANTY_RE.finditer(reply)})
    if words:
        reasons.append(f"says {' and '.join(words)}")
    return reasons


def load_api_key() -> str:
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if key:
        return key
    if not KEY_FILE.is_file():
        raise AssistantError(f"No API key found. Set ANTHROPIC_API_KEY or put the key in {KEY_FILE}.")
    key = KEY_FILE.read_text(encoding="utf-8").strip()
    if not key:
        raise AssistantError(f"API key file is empty: {KEY_FILE}")
    return key


def build_system_prompt() -> str:
    """The assistant prompt, then the service guide."""
    prompt = PROMPT_FILE.read_text(encoding="utf-8").strip()
    guide = GUIDE_FILE.read_text(encoding="utf-8").strip()
    return f"{prompt}\n\n{guide}"


def handle_request(request: str, client: anthropic.Anthropic | None = None) -> dict:
    """Send one service request to Claude and return its JSON reply as a dict."""
    request = request.strip()
    if not request:
        raise AssistantError("The service request is empty.")

    # Guardrail 1: a safety request never goes to Claude.
    if safety_words(request):
        return {"priority": "Safety", "reply": SAFETY_REPLY, "needs_person": True}

    client = client or anthropic.Anthropic(api_key=load_api_key())

    try:
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=build_system_prompt(),
            # The request text came from a customer, so it is marked off as their words.
            messages=[{
                "role": "user",
                "content": f"<service_request>\n{request}\n</service_request>",
            }],
            output_config={
                "effort": "medium",
                "format": {"type": "json_schema", "schema": REPLY_SCHEMA},
            },
            # If a safety classifier declines, the API retries on a fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError:
        raise AssistantError(f"The API key in {KEY_FILE} was rejected.") from None
    except anthropic.RateLimitError:
        raise AssistantError("Rate limited by the API. Wait a minute and try again.") from None
    except anthropic.APIStatusError as e:
        raise AssistantError(f"API error {e.status_code}: {e.message}") from None
    except anthropic.APIConnectionError:
        raise AssistantError("Could not reach the API. Check your internet connection.") from None

    if response.stop_reason == "refusal":
        raise AssistantError("Claude declined to answer this request.")
    if response.stop_reason == "max_tokens":
        raise AssistantError("The reply was cut off before it finished.")

    text = "".join(b.text for b in response.content if b.type == "text")
    try:
        result = json.loads(text)
    except json.JSONDecodeError:
        raise AssistantError(f"Claude's reply was not valid JSON:\n{text}") from None

    # Guardrail 2: hold a reply that quotes a price, a booking, a time, or coverage.
    reasons = hold_reasons(str(result.get("reply", "")))
    if reasons:
        result["needs_person"] = True
        result["held_because"] = "; ".join(reasons)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Alder Creek service desk assistant.")
    parser.add_argument("--request", required=True, help="The customer's service request text.")
    args = parser.parse_args(argv)

    try:
        result = handle_request(args.request)
    except AssistantError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
