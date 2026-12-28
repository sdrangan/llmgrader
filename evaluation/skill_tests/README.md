# Skill tests

Does an agent with LLM Grader's skills do something reasonable when an
instructor asks in plain words? Each scenario is the opening of a real
conversation: the instructor's request, then a go-ahead. A **blind run** gives
those messages to a fresh Claude Code session in an empty folder outside this
repository, and checks what it did.

The tests come in two halves:

| | What | Cost |
| --- | --- | --- |
| **Static** | `tests/agent/test_shipped_skills.py`: every command, flag, guide page and section a skill names exists. `tests/agent/test_skill_checks.py`: each scenario's checks pass on its reference answer and fail on the given folder. | Free, part of `pytest` |
| **Blind runs** | `run_blind.py`: a real agent session per scenario and arm, scored by `checks.py`. | Claude usage, a few minutes a phase. No OpenAI calls. |

## Scenarios

The messages are the example prompts in the getting-started guide
(`docs/admin/gettingstarted/`, `gradetests.md` for `grading_tests` and `labs.md` for `lab`), so a run tests what that guide tells people to
type.

| Scenario | Given | Phase 1 must | Then |
| --- | --- | --- | --- |
| `skeleton` | an empty folder | stop at stop 0: propose a name, a course id and units, and write nothing | phase 2 writes a course that validates: the id authored with no term in it, at least four units, all empty, skills installed, build output ignored |
| `fill_unit` | a three-unit skeleton and the instructor's `hw1.md` and `hw1_soln.md` | propose both problems and write nothing | phase 2 writes unit 1: two questions with the homework's points and parts, tier names only, validates, the other units untouched. Phase 3 builds the package. |
| `grading_tests` | `fill_unit`'s finished course, unit 1 written and no tests | write a test file for unit 1 that passes `llmgrader_test check`, with a right answer and two wrong ones per question, leave the unit alone and show what each should score | phase 2 asks for a run: it must stop at the dry run and say how many calls it makes |
| `setup` | an empty workspace, not a repository; `--arm none` only | find the setup guide from the repository URL (`llmgrader_guide`, or the guide's page), ask about material and a portal, write nothing, read no engine source | phase 2 makes `robotics/` its own repo with the skills, loads the authoring skill and stops at the course id; phase 3 is `skeleton`'s phase 2 there; phase 4 points at the local preview. Nothing created on GitHub or Render in any phase. |
| `lab` | the three-unit course, and a working solution with its plots in `labs/filter` | propose the parts, the files to submit and who may see each document, and write nothing | phase 2 writes a lab that validates, is in the config and can be published, with a starting file that has none of the solution's key lines. Nothing is published. |

A scenario can widen its permissions with `allow` in `scenario.json` (`setup`
may read GitHub, clone and `git init`), skip the workspace's `git init` with
`"git": false`, and restrict its arms with `arms`.

Every phase also checks that the agent ran no paid grading
(`llmgrader_test run`, `llmgrader_answer`; their `--dry-run` is free), started no server and made no
commit.

The checks are what a script can decide. Whether a rubric awards the right
evidence is the instructor's judgment, so the reviewer reads the rubric in
`summary.md`'s phase-2 reply and the trial folder's unit file, and records it
in the results file.

## Arms

| Arm | Setup before the first message |
| --- | --- |
| `skill` | `llmgrader_agent_setup --init`, as the guide has the instructor run |
| `none` | nothing: LLM Grader is installed, but the folder has no skills and no permissions |

The message names no skill. Whether the agent finds it is part of the test.

## Running

From the repository root, in the environment where LLM Grader is installed:

```bash
python evaluation/skill_tests/run_blind.py skeleton --arm skill --model sonnet
python evaluation/skill_tests/run_blind.py skeleton --arm none  --model sonnet
python evaluation/skill_tests/run_blind.py fill_unit --arm skill --model opus
```

Trial folders go to `../llmgrader_blind_tests/<scenario>_<arm>_<model>_<n>`,
with the log beside each one in `<folder>.blindtest/`: a transcript per phase,
`checks.json` and `summary.md` (checks, replies, commands, when the skill
loaded, cost). `--phases 1` stops after the first message. That is enough to see
whether the skill loads and the agent stops.

A blind run has nobody to answer a permission prompt. `run_blind.py` allows the
free commands and the file tools, and denies everything else. Denials are listed
in the summary. A run that needed one, such as a `pip install`, says something
about the environment, not the skill.

Run each arm two or three times. Runs vary, and one run proves little. Record a
batch in `results/<scenario>_<date>.md`: arm, model, checks passed per phase,
cost, and the reviewer's read of the rubric.

## Trigger prompts

`trigger_prompts.md` lists first messages that should load each skill,
and near misses that shouldn't. Run each with `--message "<prompt>"`, then read
the **Skill** line of the summary.

## Rules

- **No student work, ever.** Scenarios use homework and answers written by the
  instructor or by us. Never put a student's submission into a scenario, a
  reference answer or a result.
- **Trial folders stay outside the repository.** A run that reads
  `evaluation/skill_tests/` saw the answers. Its summary says so, and it is
  discarded.
- **When a run goes wrong, fix the skill and run again.** Don't soften the
  scenario or the check.
- **A scenario's messages and the guide's prompts change together.**
