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
gradebook are in `scores.csv`.

## Upload is the instructor's

Uploading the zips, publishing grades and correcting a grade in Gradescope
are the instructor's (`#4-upload-to-the-gs-exam-feedback-assignment`). Point
them to that section. If they ask, you may build the autograder they upload
once per exam:

```
build_autograder --exam-feedback --exam-id <unit id>
```

The unit id is `unit_id` in `W/exam.json`'s page map. It needs
`LLMGRADER_PUBLIC_KEY`, the other half of the signing key pair, and it
only writes a file. Uploading it is theirs.

A grade changed after release (`grade --regrade`) means releasing that
student again and uploading the new zip: stops 3 and 7 again.
