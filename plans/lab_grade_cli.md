# Plan: grade a lab from the terminal

**Status: proposed (2026-12-30). Nothing is built.** Sundeep asked for a command that grades on the
portal without copy and paste, with `--feedback feedback.html` and `--create_submission`. The three
decisions below are open. It extends `lab_documents.md`, `lab_checks.md` and `file_submissions.md`.

## The command

A new command of the student's tool, `llmgrader-lab`, beside `start`, `check` and `copy_results`:

```bash
llmgrader_lab grade labs/kde                        # score and feedback in the terminal
llmgrader_lab grade labs/kde --part 2               # one part
llmgrader_lab grade labs/kde --feedback feedback.html
llmgrader_lab grade labs/kde --create_submission    # and submission.zip, for Gradescope
```

| Option | Meaning |
|---|---|
| `--part` | As for `check`: one part, by number or name. Default: all |
| `--model` | A tier or a model id. Default: the question's own, as on the portal |
| `--timeout` | Seconds for one grade |
| `--feedback FILE` | Also write the feedback as an HTML page |
| `--create_submission [FILE]` | Also write the zip. Default: `submission.zip` |
| `--upload` | As for `check`: send the files, where the lab also takes a GitHub link |
| `--regrade` | Grade again even if nothing changed |
| `--yes` | Do not ask before a paid grade |

The key comes from `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`, whichever the model needs. There is no
option for it, since options stay in the shell's history.

## What one run does

1. The free checks of `check --submit`. If one fails, it stops before any paid call.
2. It shows the portal, the model and the number of paid grades, and asks.
3. For each question: `POST /grade/jobs`, then polls, as the page does. No request stays open.
4. It prints the scores and feedback, and saves them in the lab's folder.
5. It writes the HTML page and the zip, if asked.

**Nothing is paid for twice.** Each grade is saved in `<lab>/.llmgrader/grades.json` with the hashes
of the files it was given. A question whose files have not changed is not graded again, so
`--create_submission` after a last grade is free. The folder has its own `.gitignore`, and is never
submitted.

## No change to the portal or to courses

The routes needed are there already, none asks for a sign-in, and `lab.json` has `portal_url`, the
address of the lab's first question:

| Need | Route |
|---|---|
| The unit's name and the first question's | `/c/<id>/api/question/<unit>/<question>` |
| All questions, points, `required`, `digitalsign`, default model | `/c/<id>/unit/<name>` |
| Models and tiers | `/api/models` |
| Grade, and poll | `/c/<id>/grade/jobs[/<job>]` |
| Signature | `/c/<id>/api/sign/<unit>` |

A part's id is the slug of its question's qtag, which matches the two. A lab published without a
`portal_url` cannot be graded this way, and the command says so.

## `--feedback`

One HTML file, which opens without the portal: for each question the score, the feedback, the full
explanation, the model, the time, and the files with their hashes. The model's text is escaped first
and then formatted by a small converter, since it can quote anything in the student's files. The tool
keeps having no dependencies.

## `--create_submission`

The same zip as the portal's download: `results.json`, `results.txt`, `signature.txt` if the unit is
signed, and `files/<qtag>/` for an upload. The autograder does not change. Scores follow
`buildQuestionResult` in `dashboard.js`: the better of `all` and the sum of the parts. This is a third
writer of the format, so a test holds it to `gradetests.submission_results_json`.

**Two cases need care**, because Gradescope replaces an earlier submission whole:

- **The unit also has required questions that are not in the lab.** The tool has no grades for them,
  and they would count as 0. See decision 1.
- **A part of the lab was never graded.** It counts as 0, as on the portal, but the tool names it and
  asks first.

## The student's key

The key goes to the portal, as it does from the browser. But here a file, `lab.json`, says where the
portal is. So the tool sends it only over HTTPS (or to this computer), names the host, and asks the
first time it meets one. It is never printed or saved, follows no redirect, and each provider's key is
sent only for that provider's models.

## Decisions

| | Question | Recommended |
|---|---|---|
| 1 | A unit with required questions outside the lab: refuse to make the zip, or make it with zeros? | **Refuse**, and say to use the portal. A course that wants the zip gives a lab its own unit |
| 2 | Are grades in a plain file on the student's disk acceptable? | **Yes, for now.** They are already in the browser's storage, and `/api/sign` signs whatever it is sent, so a signature does not prove a score today either. This does make editing one easier. Closing the gap means the portal signs each grade as it gives it, a separate change that covers the page too |
| 3 | Private GitHub repositories? | **Later.** Such a student can use `--upload` if the lab takes one, or the portal |

## Known limits

- Grades made in the browser and in the terminal do not mix: a zip has one or the other.
- The tool is not signed in, so an instructor's trials count as students' in Analytics, and a source
  that only an admin may use is refused.

## Steps

| | What |
|---|---|
| 1 | `grade`, saved grades, `--feedback` |
| 2 | `--create_submission`, the student docs page, `RUBRIC.md` and `get_question` commands |

They ship as one version of `llmgrader-lab`: without the zip, a student would have to pay again on the
portal to hand in the work.

## Tests

All free, with a fake model behind a real local portal:

- The same files from the page's request and from the tool give the same prompt.
- The zip passes `autograde.py`, signed and unsigned, and its `results.json` agrees with `gradetests`.
- Unchanged files start no job; a changed file does; a failed free check starts none.
- `incomplete`, `timed_out`, `error` and a refused key are each explained, and never saved as a grade.
- A marked key is in no output, file or error, and is not sent over HTTP or after a redirect.
- HTML in the feedback is shown as text.
- A unit with other required questions gives no zip.
