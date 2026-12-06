## What I Built
I used Claude to create a tool allowing me to compare test cases for my Parking Pass Assistant for Claude Opus 5.5 and Claude Sonnet 5.5. By comparing these test cases, I can determine the cost, quality, and speed of each model. The comparison tool will provide the necessary insight on what model is best suited for the Parking Pass Assistant.

## Why This Approach
Tool tested: Capstone
Model A: claude-opus-5-5
Model A passed: 7 of 7
Model A cost per run: $0.0223
Model A seconds: 8.2
Model B: claude-sonnet-5-5
Model B passed: 7 of 7
Model B cost per run: $0.0090
Model B seconds: 3.2

## Example Run
```
=== claude-opus-5-5 ===
T1 PASS
T2 PASS
T3 PASS
T4 PASS
T5 PASS
T6 PASS
T7 PASS

=== claude-sonnet-5-5 ===
T1 PASS
T2 PASS
T3 PASS
T4 PASS
T5 PASS
T6 PASS
T7 PASS

=== Summary (all runs in compare.jsonl) ===
claude-opus-5-5
  Passed: 7 of 7
  Cost per run: $0.0223
  Average seconds per run: 8.2
claude-sonnet-5-5
  Passed: 7 of 7
  Cost per run: $0.0090
  Average seconds per run: 3.2
```

## Reflection
Model chosen: claude-sonnet-5-5
Reason: Cost: Sonnet is able to handle each test case with the correct response, while also being over 50% less expensive. Additionally, the Sonnet model was able to process each request faster on average.
Monthly volume: 650
Monthly cost: $5.84
