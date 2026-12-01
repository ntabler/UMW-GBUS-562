# Week 6: Alder Creek Service Desk Assistant

`assistant.py` takes a customer's service request for Alder Creek Heating &
Cooling (a fictional company), sends it to Claude, and prints a JSON reply.

- **System prompt:** `assistant-prompt.txt` followed by `service-guide.md`.
- **Reply:** JSON with `priority` (Safety, Emergency, Urgent, or Routine), `reply`
  (the message for the customer), and `needs_person` (true or false).
- **Model:** `claude-opus-5-5`. Structured outputs make the reply always match that
  JSON shape.
- **API key:** taken from `ANTHROPIC_API_KEY` if set, otherwise from `API-Key.txt` in
  the folder above the repository. The key is never written to a file.

## Guardrails (in code, not in the prompt)

1. **Before Claude:** a request that mentions gas, carbon monoxide, smoke, or a burning
   smell is not sent to Claude. It gets priority `Safety`, `needs_person: true`, and a
   fixed reply telling the customer to leave and call the gas company or 911.
2. **After Claude:** if the reply has a dollar amount other than $0, $89, $129, or $149,
   says "booked" or "confirmed", gives a clock time, or says "covered" or "under
   warranty", `needs_person` is set to true and a `held_because` field gives the reason.
   The guide's own fee wording "after 6 p.m." is not counted as a clock time.

## Run

From the top of the repository:

```
.venv/bin/python week-06/alder-creek/assistant.py --request "Our heat isn't working."
```

## Evaluate

`test-cases.csv` lists eight sample requests with the expected priority
and phrases each reply must or must not include. `evaluate.py` runs every case and
checks each reply in code: the priority, the must-say and must-not-say phrases (whole
words, ignoring capitals; a must-not-say phrase right after "whether" or "if" is not
counted), `needs_person` where the CSV says yes, and that every dollar amount is $0,
$89, $129, or $149. It prints PASS or FAIL per case and the number passed.

```
.venv/bin/python week-06/alder-creek/evaluate.py
.venv/bin/python week-06/alder-creek/evaluate.py --save week-06/alder-creek/runs/eval-results.txt
```
