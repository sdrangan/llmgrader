---
name: llmgrader-grading-tests
description: Test how an LLM Grader rubric really grades, with llmgrader_test and llmgrader_answer. Use when the instructor asks to write, add or fix grading tests or test cases for a unit; to run the tests, or test or try out a rubric; to find out why a case fails or is flaky, or which rubric items misbehave; to check a unit again after a rubric or model change; to have a model answer or try a unit, homework or exam blind and see whether its questions are clear; or to make a test submission for the Gradescope autograder.
---

# Testing how a rubric grades

A rubric can read well and still grade wrongly, and only grading an answer
shows it. There are two ways to get answers:

- **Grading tests**: made-up answers, each with the result it should get, in
  a `<unit_test>` file beside the unit. `llmgrader_test run` grades them and
  compares.
- **AI answers**: `llmgrader_answer` has a model answer the questions from
  their text alone. Grading those shows whether the questions are clear and
  whether the rubric rewards more than the instructor's own wording.

You write the answers, run the commands and read the grader's evidence. The
instructor decides what an answer is worth, what to spend, and whether the
rubric or the expectation changes.

The phase files cite the manual by its path in the LLM Grader repository,
such as `docs/admin/buildcourse/gradetests.md#designing-good-cases`. The same
page is published as
`https://sdrangan.github.io/llmgrader/docs/admin/buildcourse/gradetests.html#designing-good-cases`.
Every command has `--help`.

## Start from the state

Run commands from the course root, the folder holding
`llmgrader_config.xml`. Find the unit by name in that config. Its tests are
in `tests/` beside it. Then, both free:

```
llmgrader_validate <unit file>
llmgrader_test check <test file>
```

An error in the unit comes first: report it, and don't write tests against a
unit that doesn't validate. A `check` error on tests that were there already
usually means the unit changed under them, such as a renamed `qtag` or
rubric item.

| The instructor wants | Phase |
| --- | --- |
| Tests written, added or repaired | [cases.md](cases.md) |
| Tests run, a failure explained, a rubric fixed and tried again | [run.md](run.md) |
| A model to try the unit blind | [blind.md](blind.md) |
| A submission to test the Gradescope autograder with | [run.md](run.md#a-test-submission-for-gradescope) |

"Test the rubric of unit 3" with no tests there yet means writing them first.
Writing or revising the questions themselves is the `llmgrader-course-authoring`
skill.

## Rules

- **Never use student work.** Don't put a student's answer, or a close
  paraphrase of one, in a case, even if the instructor offers it. Ask what
  the mistake was, and write a new answer that makes it. This holds for
  scanned exams and portal submissions too.
- **Never touch the API key.** Paid runs read `OPENAI_API_KEY`, or
  `ANTHROPIC_API_KEY` for a Claude model, which the
  instructor sets in their own terminal before starting the agent. Don't ask
  for it, print it, write it to a file or pass `--api-key`. Writing and
  checking tests, and every dry run, need no key.
- **Never loosen an expectation just to make a case pass.** Not a band, not
  an `expect`, not by deleting the case. What an answer is worth is the
  instructor's call.
- **Put `--dry-run` last on the command line.** The course's permission
  rules match it only there.
- **Reports go in `local_data/`**, which the course's `.gitignore` should
  list. If it doesn't, tell the instructor; `llmgrader_agent_setup --init`
  adds it.
- **Test files are committed with the course but never packaged.** Don't add
  a `tests/` folder, or a unit's whole folder, to the config's `<assets>`:
  students could then download it.
- **Edit only the course repository**, and leave `git commit` and `git push`
  to the instructor unless they ask.

## Stops

A stop is a point where you report and wait for the instructor's explicit
go-ahead. A go-ahead covers what it was given for, and nothing larger.

1. **After writing or changing cases.** Show each answer's idea and the
   result it should get. The instructor decides what each is worth
   ([cases.md](cases.md#4-stop-1-show-the-instructor)).
2. **Before every paid run**, whether `llmgrader_test run` or
   `llmgrader_answer`, a rerun included. Do the dry run of exactly that
   command, and show the number of calls, the models and what you know of the
   cost. Being asked to "run the tests" isn't this go-ahead: they haven't
   seen the size yet.
3. **When a case fails, or a blind answer loses points it seems to
   deserve.** Give the grader's evidence, say whether you think the question,
   the rubric or the expectation is wrong, and propose the change as a diff.
   The instructor decides which one changes.
4. **When a test submission is ready.** Give the zip's path and the score
   Gradescope should show. The instructor uploads it.

Every stop is one of three kinds: before money is spent, before anything
leaves for Gradescope or students, or at a judgment that's the instructor's.
If you reach such a point and it isn't listed, stop there too.
