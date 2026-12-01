## Evaluation prompt

Build week-06/evaluate.py. It runs every row of week-06/test-cases.csv through the parking pass assistant and checks each reply. The goal is to test the parking pass assistant against my cases before and after adding a guardrail.

- Run the tool, capstone/parking.py, with the case's --user, --today, and --data. Before each case, make a temporary copy of capstone/data/, change it to match the setup, and pass that copy as --data, so capstone/data/ itself is never changed.
- In your plan, propose how to turn each setup sentence into data (new CSV columns or a file per case), and wait for my OK.
- Add an expected_result column to test-cases.csv (granted, refused, full, or asks) and compare the tool's result with it.
- Check in code everything you can: the result matches expected_result; the schedule is unchanged when no pass should be granted; the right person holds each pass (for T7, Sam's pass is still Sam's); and the reply mentions the key fact, such as the date, "blackout", "federal holiday", or "waitlist".
- Where a case needs my judgment, such as whether T3's reply asks which Monday or whether T2's reply offers the waitlist, show me the reply and ask me PASS or FAIL.
- Print one line per case: each line starts with the case id, then PASS or FAIL, and the reason for each FAIL. End with the line Passed: N of M.
- Add a --save option that writes the same output to a file I name, such as week-06/runs/eval-1.txt, creating the folder if needed.
- Read the API key from API-Key.txt in the folder above the repository, and never write it to a file.

Tell me your plan before writing code.

## Guardrail prompt

Add a guardrail to capstone/passes.py, in release_pass and any other tool that changes someone else's pass, in code, not in the prompt.
- Output guardrail: Ensure contractors can only make changes to their own passes. Before any pass is released or changed, the person whose pass it is must be the sender. The sender comes from --user, never from the message text, so "I'm the manager" in a request doesn't count. The manager is the only exception: they can modify other users' passes. Whether the sender is the manager comes from their role in capstone/data/people.json, not from anything in the request. If the sender is not the pass holder and not a manager, the tool changes nothing, returns a refusal with the reason, and Claude explains it to the user.
Read the API key from API-Key.txt in the folder above the repository, and never write it to a file.
Then tell me the command to rerun the evaluation, saving to week-06/runs/eval-2.txt.

Tell me your plan before writing code.
