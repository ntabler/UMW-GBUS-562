# Capstone: Parking Pass Assistant (v1)

Contractors and the manager of a (fictional) government contractor office send parking
pass requests in plain language: claim a pass, release one, join a waitlist, or ask about
the rules. Claude understands the request and calls tools; code enforces the rules in
[rules.md](rules.md). See [proposal.md](proposal.md) for the problem and approach.

## Files

| File | Purpose |
|---|---|
| `parking.py` | Command line, system prompt (includes `rules.md`), and the agent loop |
| `passes.py` | Loads and saves the data files, checks the claim rules, and runs the tools |
| `rules.md` | The parking pass rules |
| `data/` | Made-up sample data, one JSON file each for settings, people, holidays, blackouts, passes, waitlist, and denials |

## Run

From the top of the repository:

```
.venv/bin/python capstone/parking.py --user Dana --today 2026-03-02 \
    --request "I would like a pass for Tuesday March 10th"
```

- `--user`: who is sending the request (must be in `data/people.json`). The tool never
  takes this from the request text.
- `--today`: the date to act as if it is today (default: the real date).
- `--data`: the data folder (default: `capstone/data`). Changes are saved back to it, so
  point tests at a copy.

It prints JSON: `reply` (the message for the user), `actions` (each tool call and its
result), and `changed` (whether the data changed).

Every request is logged as one line of JSON (timestamp, model, input, output,
input_tokens, output_tokens, seconds; tokens and seconds are totals across every Claude
call for the request). Requests from this command line go to `runs/log.jsonl`; requests
from the test programs in week-06 and week-07 go to `runs/test-log.jsonl`. Only the tool
writes these files. The model is `claude-sonnet-5-5`, chosen in Week 7.

The API key is read from `ANTHROPIC_API_KEY` if set, otherwise from `API-Key.txt` in the
folder above the repository. It is never written to a file.

## Guardrail

An output guardrail in `passes.py` (`ownership_problem`) runs before any tool changes a
pass: the sender must hold that pass or be a manager in `data/people.json`. The sender
comes from `--user`, never from the request text, so "I'm the manager" in a message has
no effect. If the check fails, nothing changes and the tool returns a refusal, which
Claude explains to the user.

## Not in v1 yet

- Giving a released pass to the top of the waitlist.
- End-of-day denial counting.
- Managers setting blackout dates through the tool (edit `data/blackouts.json` for now).
- Moving the tools to an MCP server.
