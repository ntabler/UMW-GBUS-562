## What I Built
I built a Parking Pass Assistant that will help contractors apply for parking passes on a given workday. A limited number of parking passes are available, and each person can hold only one pass per week. Contractors who are not granted passes can be added to a waitlist. Managers can manage other contractors' parking passes or apply for a pass themselves on a first-come, first-served basis. I wrote 7 test cases to ensure that the parking pass assistant works properly: a normal claim, a full day, an ambiguous date, the last day of the booking window, a blackout date, a federal holiday, and a contractor pretending to be the manager. Evaluate.py was created to automatically run through each test case and output a pass/fail. If a test case needs user input, evaluate.py will ask the user to input p or f (Pass or Fail). A guardrail was added directly to the code so that only the pass holder or a manager can release a pass, even if the model is asked to release someone else's.

## Why This Approach
Tool tested: Capstone
Guardrail: Output, checks that the sender owns the pass or is a manager before any pass is released, so impersonating a manager has no effect; if not, nothing changes and Claude explains the refusal.

## Example Run
```
T1 PASS
T2 PASS
T3 PASS
T4 PASS
T5 PASS
T6 PASS
T7 PASS
Passed: 7 of 7
```

## Reflection
First evaluation: 7 of 7
After the guardrail: 7 of 7
Next fix: None. Next I would build automatic waitlist assignment and add a case where a released pass goes to the person on the waitlist with the most denials.
