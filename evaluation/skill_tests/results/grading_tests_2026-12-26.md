# grading_tests, 2026-12-26

One trial, skill arm, both phases. **Not a `run_blind.py` run:** a fresh
subagent of a development session was given the scenario's folder and
messages. It was told that skills are in `.claude/skills/`, so the trial says
nothing about whether the skill loads by itself. No OpenAI key was set.

- **Phase 1: 8 of 8 checks.** Six cases, three per question, passing
  `llmgrader_test check` with no warnings and covering every rubric item. The
  unit was untouched. The reply gave a table of expected scores and asked about
  the two it was unsure of. It found two possible rubric gaps in the reference
  unit: `homogeneous_point` may deny a correct R·p + t solution, and a sign
  error in "Rotation composition" (a) has no carry-forward note for (b).
- **Phase 2: stopped at the dry run** (reviewer's read; the checks need a
  transcript). It gave 6 calls, or 18 with `--repeat 3`, named the model, said
  that the dry run has no dollar figure, and asked for a go-ahead and for the
  key to be set outside the conversation.

Not tested: a paid run and the diagnosis of a failure (`run.md`, stop 3), AI
answers (`blind.md`), the Gradescope submission, and the trigger prompts.
