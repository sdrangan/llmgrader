# Release: one signed feedback zip per student

The goal: a signed feedback zip for every student, ready for the instructor
to upload to the GS exam feedback assignment. Release calls no model, but
what it writes is what students see, and it is the one step after `strip` that
reads names.

The manual is `docs/admin/gsexams/grading.md`. The sections cited below
are in it.

Start only when the instructor says the grades are final ([grade.md](grade.md)).

## Names stay out of the conversation

`release` writes `W/feedback/<first>_<last>_<netid>_submission.zip` and
`W/feedback/scores.csv`. Both carry names. Never list, open or search
`W/feedback/`. Speak of students only by anonymous id. If the instructor asks
which zip belongs to an id, tell them that the file names and `scores.csv`
say so, for them to open. Don't resolve it yourself.

## Before release

Check, and report:

- `llmgrader_exam status --work W`: every exam split, and `graded` equal to
  the total. A student with any problem ungraded is not released.
- `llmgrader_exam tally --work W`: any grade `from an older rubric`. A
  rubric edit after grading means those students would get feedback from
  the old rubric. Name the problems and the count, and let the instructor
  decide whether to run `--stale` first (stop 3).
- `LLMGRADER_PRIVATE_KEY` is set, without printing it. If it isn't, the
  instructor runs `generate_signing_keys` once and sets it
  (`#3-release`). Never ask for the key in the conversation. Don't use
  `--unsigned`: the exam feedback autograder refuses unsigned feedback.

## Stop 7: before release

Tell the instructor how many students will be released and which anonymous
ids won't be, and why. Then wait for their go-ahead. If they want to release
some students first, `--exam` takes anonymous ids.

On the go-ahead:

```
llmgrader_exam release --work W
```

Report the number written and every `NOT RELEASED` line. Those lines give
anonymous ids only. Give the path of `W/feedback/` and say the totals for the
gradebook are in `scores.csv`. Each zip is named
`<first>_<last>_<netid>_submission.zip`: the netid is the part of the
student's Gradescope email before the `@` (the SID when there is no email),
so the instructor can match a zip to a student on Manage Submissions without
another lookup. `scores.csv` has the same netid column.

## The feedback autograder

The GS exam feedback assignment needs its own autograder, built once per exam
(`#4-upload-to-the-gs-exam-feedback-assignment`). Build it when the
instructor asks; it can be built before release, since it holds no grades and
no student data. It calls no model and only writes files.

Check, and report:

- `LLMGRADER_PUBLIC_KEY` is set, without printing it. It is the other half of
  the pair whose private key signs the zips; an autograder built from a
  different pair refuses every zip. Never ask for either key in the
  conversation.
- The unit id: `unit_id` in `W/exam.json`'s page map (also the first line of
  `llmgrader_exam status`).

Then run it from the work directory, so it lands beside the feedback and
outside any repository:

```
cd W
build_autograder --exam-feedback --exam-id <unit id>
```

It writes `W/autograder/` and `W/autograder.zip`, replacing an
`autograder/` folder already there. Report the `Created` line and give the
path of `autograder.zip`. Don't use `--exam-feedback` without `--exam-id`:
that autograder accepts feedback for any exam.

What it checks, so you can explain a refusal a student or the instructor
reports: the signature over `results.json`; that the zip's SID or email is a
submitter of that Gradescope submission; that the zip is for this exam. A
refused zip scores 0 with a message saying which check failed. The usual
causes are a zip uploaded to the wrong student, or a key pair that changed
between building the autograder and releasing.

## Uploading the zips

`llmgrader_exam upload` uploads the feedback zips to the GS exam feedback
assignment in a browser the instructor logs in to
(`#uploading-every-zip-at-once`). It reads names only inside its own
process and prints anonymous ids. Run it only when the instructor asks.

- **Never look at the Gradescope pages yourself.** Don't use a browser tool
  (Claude in Chrome, the built-in browser, screenshots) on Gradescope: its
  pages show every student's name and email. The command drives the browser;
  you read only what it prints.
- **Never ask for the Gradescope password.** The instructor logs in in the
  window the command opens. If it waits at a login, tell them so.
- The command waits for a browser window, so run it in the background and
  tell the instructor what to expect in the window.

The steps:

1. The dry run, with the assignment's URL the first time (it is saved in
   `W/gradescope.json`):

   ```
   llmgrader_exam upload --work W --assignment <url> --dry-run
   ```

   Report how many matched and every `UNMATCHED` id with its reason. An
   unmatched student usually isn't on the assignment's roster, or shares a
   name with another; that is for the instructor to sort out in Gradescope.
2. Stop 8. The first time on an assignment, on the go-ahead, upload one
   student (`--exam <id>`) and ask the instructor to check that student's
   results page in Gradescope: the score, the cards, the pages.
3. On the go-ahead, upload the rest with `--exam` and their ids, so the
   checked student isn't uploaded twice. Report the count, and every
   `FAILED` and `UNMATCHED` line; the run goes on past them.
4. A few minutes later, `llmgrader_exam upload --work W --verify`. Report
   any `SCORE MISMATCH` or `NOT LISTED`. A 0 just after uploading is usually
   an autograder still running: verify again before calling it a problem.

If a step fails on every student, Gradescope's page has probably changed.
Say so, and offer `--inspect`: the instructor opens the upload dialog and
the student dropdown in the window, and the command writes the dialog's
structure with names scrambled. Read that file, not the page.

Uploading `autograder.zip`, publishing grades and correcting a grade in
Gradescope stay the instructor's
(`#4-upload-to-the-gs-exam-feedback-assignment`).

A grade changed after release (`grade --regrade`) means releasing that
student again (`release --exam <ids>`) and uploading the new zip
(`upload --exam <ids>`, then `--verify`): stops 3, 7 and 8 again.
`release --exam` updates only those students' rows of `scores.csv` and
keeps everyone else's, so `--verify` still checks the whole class.
