# UMW-GBUS-562
Repository for GBUS 562 (AI Language Models)

## About
This repository holds materials created for GBUS 562 (AI Language Models) at the University of Mary Washington (UMW). Content is organized into weekly folders, so each week's assignments, notes, and code are grouped together.

## Weekly Work
1. [week-01](week-01/): [Connect 4](week-01/connect4.html), a browser game built as a single HTML page. Play against a computer opponent that looks several moves ahead (Easy, Medium, or Hard), or switch to two-player mode and take turns on one screen.
2. [week-02](week-02/): Week 2: a [Prompt Lab](week-02/prompt-lab.html) web app for testing prompts against Claude, built with Claude Code.
3. [week-03](week-03/): Week 3: a RAG tool that answers questions from Copperline Manufacturing's finance documents, built with Claude Code.
4. [week-04](week-04/): Week 4: an AI agent that prepares replies to HR emails using tools from an MCP server, for any organization folder (Hartwell Foods and Ridgeline Hotels included), built with Claude Code.
5. [week-05](week-05/): Week 5: a team of AI agents that prepares a company's response to supplier emails, for any company folder (Brookfield Bikes and Copperline Coffee included), built with Claude Code.
6. [week-06](week-06/): Week 6: testing and guarding my capstone, a [Parking Pass Assistant](capstone/) that lets contractors claim, release, and waitlist office parking passes in plain language. Includes the [capstone proposal](capstone/proposal.md), seven test cases, an evaluation program, an output guardrail so only a pass holder or manager can release a pass, and runs before and after the guardrail. The lecture's [Alder Creek](week-06/alder-creek/) service desk assistant and its evaluation are included too. Built with Claude Code.
7. [week-07](week-07/): Week 7: choosing a model for my capstone. A comparison program runs the Parking Pass Assistant's seven test cases on Claude Opus 5.5 and Claude Sonnet 5.5, logs tokens, seconds, and PASS or FAIL for every case, and prices each run from prices.csv. Both passed 7 of 7; Sonnet was cheaper and faster, so it's the model I chose. Built with Claude Code.
8. [capstone](capstone/): Capstone: a [Parking Pass Assistant](capstone/) for a (fictional) government contractor office. Contractors and the manager claim, release, and waitlist parking passes in plain language; Claude chooses the tools, code enforces every rule, and every request is logged. Built with Claude Code.
