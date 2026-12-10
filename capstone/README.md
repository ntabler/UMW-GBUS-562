# Capstone: Parking Pass Assistant

## What It Does

A unique problem that I wanted to solve involved the distribution of parking passes. A
fictional company offers a limited number of parking passes to contractors for a given work
week. Contractors claim parking passes by asking their manager in a group Teams chat. Once the
message is received by the manager, a record of the claimed parking pass is added in an Excel
file. The manager will then post a read only version of the Excel file to show passes remaining
for the week. Contractors often found themselves buried in multiple Teams messages requesting
passes throughout the week, unrelated to their own. To solve this problem, I created a Parking
Pass Assistant using Claude Code to generate the tools and UI frontend. The assistant itself
also runs on Claude, which reads each request and decides which tools to use.

Contractors can use plain language to request or release passes, inquire about pass rules or
add themselves to a pass waitlist. If a contractor attempts to claim a pass in violation of
company policy, the tool will explain in plain language what the policy is. Additionally, the
tool provides managers elevated permissions to release other contractors' passes. The tool is
presented with a web page front end to make it easy for users to manage passes and the
waitlist.

## Demo

**Demo video:** [Parking Pass Assistant demo](https://youtu.be/BD3whpId4jg)

![How the Parking Pass Assistant works](how-it-works.svg)

A contractor or the manager types a request in plain language. `parking.py` sends it to
Claude with the full rules and the tools. Claude decides which tools to call, and the tools in
`passes.py` check every rule in code before anything changes. Every request is logged.

## How to Run

From the top of the repository, set up Python and install the one package:

```
python3 -m venv .venv
.venv/bin/pip install -r capstone/requirements.txt
```

Put your Anthropic API key in `API-Key.txt` in the folder above the repository, or set the
`ANTHROPIC_API_KEY` environment variable. The key is never written to a file.

**Web page:** start the server, then open http://localhost:8000 in your browser:

```
.venv/bin/python capstone/web.py
```

Choose who is signed in and today's date, type a request, and the reply appears with the
tool calls it made. The calendar shows the booking window and updates after each change.
The server runs on your computer and only accepts connections from it; the API key stays
in the server and is never sent to the page. Press Ctrl-C to stop it.

**Command line:** send one request:

```
.venv/bin/python capstone/parking.py --user Dana --today 2026-03-02 \
    --request "I would like a pass for Wednesday March 18th"
```

- `--user`: who is sending the request: Dana, Sam, or Lee (contractors) or Morgan (the
  manager), from `data/people.json`. The role always comes from this file, never from the
  request text.
- `--today`: the date to act as if it is today (default: the real date). The sample data
  is set in March 2026.
- `--data`: the data folder (default: `capstone/data`). Changes are saved back to it, so
  point tests at a copy.

The command line prints JSON: `reply` (the message for the user), `actions` (each tool call and its
result), `changed` (whether the data changed), and `usage` (tokens and seconds).

## Files

| File | Purpose |
|---|---|
| `parking.py` | Command line, system prompt (includes `rules.md`), the agent loop, and the run log |
| `web.py`, `static/index.html` | The web page and the small local server behind it |
| `passes.py` | Loads and saves the data files, checks the claim rules, and runs the tools |
| `rules.md` | The parking pass rules |
| `data/` | Made-up sample data, one JSON file each for settings, people, holidays, blackouts, passes, waitlist, and denials |
| `runs/log.jsonl` | One line per request from the web page or command line: timestamp, model, input, output, input_tokens, output_tokens, seconds |
| `runs/test-log.jsonl` | The same, for requests from the test programs in week-06 and week-07 |
| `proposal.md`, `writeup.md` | The project proposal and the final writeup |

The model is `claude-sonnet-5-5`, chosen in [Week 7](../week-07/): it passed the same tests
as Claude Opus 5.5 while costing less and answering faster.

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
- A way for managers to look up another person's passes, and for anyone to leave a waitlist.
- Moving the tools to an MCP server.
