## What I Built
I created a Parking Pass Assistant that is a self service tool for both contractors and managers to claim parking passes and sign up for pass waitlists. I created this tool through multiple Claude prompts, iterating through each test case. I was able to determine the best Claude model using a comparison tool that showed Sonnet passed the same tests as Opus while being cheaper and faster. I also added a guardrail in code so only the pass holder or a manager can release a pass. While testing it on real requests, I found it offered dates a contractor couldn't claim, so I changed the system prompt to check their passes first. I also added a web page where users choose who they are, type a request, and see the booking calendar update.

## Why This Approach
Techniques: Agent and Prompt engineering. The tool uses an agent since requests come in plain language and vary a lot, so Claude decides which tools to call and in what order; for example, "next available Thursday" needs several lookups before a claim. The tool also uses prompt engineering to hold the full set of rules (holidays, blackouts, the booking window, the 2-pass cap, and the waitlist) in the system prompt, so Claude can answer policy questions and explain refusals in plain words.
Human oversight: Automated: Human approval is not needed because the actions taken by the tool are cheap and mistakes are easy to undo. Contractors can only update their own pass or waitlist status, while managers have privileges that allow them to manage other contractors' passes.

## Business Case
Who uses it: Approximately 50 contractors and managers will use this application to claim parking passes and add themselves to pass waitlists. Managers can use this tool to manage other users' parking passes if necessary. Users of this tool make an average of 3 requests per week. This brings the monthly volume to about 650 requests.
Problem: The current process of manually editing an Excel sheet and generating a picture of the current pass status daily can be tedious and can take time away from managers who have other, higher-priority project activities. Additionally, since this is all conducted through Teams chat, contractors are flooded with messages that are not meaningful to them and can fill their inbox.
Model: claude-sonnet-5-5
Prices used: $2.00 per million input tokens, $10.00 per million output tokens
Cost per run: $0.0147
Monthly volume: 650
Monthly cost: $9.55

## Example Run
```
$ .venv/bin/python capstone/parking.py --user Lee --today 2026-03-02 --request "Can I get a pass for Wednesday March 4?"
{
  "reply": "You're set. You have a parking pass for Wednesday, March 4, 2026.",
  "actions": [
    {
      "tool": "claim_pass",
      "input": {
        "date": "2026-03-04"
      },
      "result": {
        "result": "granted",
        "date": "Wednesday, March 4, 2026",
        "holder": "Lee"
      }
    }
  ],
  "changed": true,
  "usage": {
    "input_tokens": 4255,
    "output_tokens": 82,
    "seconds": 2.79
  }
}
```

## Reflection
Failed run: 2026-12-06T15:18:02
What went wrong: The Parking Pass Assistant correctly didn't give Lee a pass, but when it asked which date Lee meant, it offered two dates Lee couldn't claim: March 4, which Lee already held, and March 5, which broke the one pass per week rule and the 2 pass cap. It happened because the tool never checked Lee's passes. The system prompt told it to ask about unclear dates but not to look up the person's passes first.
How I fixed it: Added one instruction to the system prompt in capstone/parking.py. Before clarifying a date, call my_passes, offer only dates that the user can actually claim, and name the rule that rules out the date. The same request then worked correctly.
Fixed run: 2026-12-06T15:20:08
Showcase permission: Yes
