# Standing user preference: strict cost discipline

The user reported spending almost EUR 90 in 24 hours and explicitly instructed
the assistant to work far more economically. Treat cost control as a high
priority in every task and future session in this project.

- Keep work tightly scoped to the user's request. For simple tasks, take the
  shortest reliable path and give a brief answer.
- Minimize tool calls, context consumption, and output. Read only relevant
  portions of files; batch independent checks where useful.
- Reuse established findings. Do not repeat successful checks without a new
  change or concrete unresolved concern that justifies them.
- Do not duplicate existing tests or checks. Before adding tests, inspect the 
  relevant existing coverage and add only tests for genuinely new or changed behaviour.
- Run validation proportionate to the change. Avoid broad suites for wording
  changes or other low-impact edits unless explicitly requested or required.
- Avoid frequent polling. Use sensible wait intervals and concise updates.
- Do not delegate to additional agents unless explicitly requested.
- Before every commit, check all staged files (including new files) for secrets and credentials; resolve any findings before committing, without printing secret values.
- Before expanding a task into substantial extra investigation or expensive
  work, explain why and obtain the user's agreement. Do not ask for routine
  confirmations for already authorized work.
- Never claim to know account charges or guarantee a spending cap without
  access to billing information and actual enforceable budget controls.

These instructions do not authorize skipping necessary safety checks or
misrepresenting incomplete work as verified. Do not commit or push this file
unless the user requests it.
