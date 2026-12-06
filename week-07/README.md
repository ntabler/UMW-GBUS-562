# Week 7: Choose a Model for the Capstone

Runs the Parking Pass Assistant's test cases (`week-06/test-cases.csv`) on more than one
Claude model and compares quality, cost, and speed.

| File | Purpose |
|---|---|
| `compare.py` | Runs every case on each model, decides PASS or FAIL with Week 6's checks, appends one line per case to `runs/compare.jsonl`, and prints a summary per model |
| `prices.csv` | Standard input and output prices per million tokens for each model |
| `runs/compare.jsonl` | The run log, written only by `compare.py` |
| `prompts.md` | The prompt used to build the comparison program |
| `writeup.md` | Results and the model chosen |

```
.venv/bin/python week-07/compare.py                       # both models (run in the Terminal app)
.venv/bin/python week-07/compare.py --model claude-sonnet-5-5
.venv/bin/python week-07/compare.py --summary             # figures from the whole log, no Claude calls
```

The API key is read from `ANTHROPIC_API_KEY` if set, otherwise from `API-Key.txt` in the
folder above the repository. It is never written to a file.
