# Grade: every exam graded on a rubric the instructor thinks is fair

The goal: every split exam graded on every problem, with a rubric the
instructor has checked on the cards of a growing sample. This is the phase
that costs money (about 2 cents an exam and problem) and the one the
instructor iterates on most.

The manual is `docs/admin/gsexams/grading.md`. The sections cited below
are in it.

Start only when the instructor has accepted the split ([parse.md](parse.md)).

## How the work goes

Grade **one problem at a time across exams**, not one exam at a time
(`#tuning-a-rubric-on-a-few-exams`). A round is:

1. grade a problem on a sample (stop 3);
2. the instructor reads the cards (stop 4);
3. if a grade is unfair: a rubric edit, then regrade what it changed (stop 5);
4. when the cards look fair: a bigger sample, or everyone (stop 6).

Suggest starting with `--sample 3` on one problem, but the size and the
order are the instructor's choice. `--sample` is nested: a bigger sample
holds every smaller one, so growing it grades only the new exams.

## Stop 3: before every grading run

Every paid run gets its own dry run with exactly the selection it will run
with, and its own go-ahead. That includes a regrade, a `--stale` run and a
bigger sample. `--dry-run` goes last:

```
llmgrader_exam grade --work W --sample 3 --question 2 --dry-run
```

Show the instructor:

- the selection (the sample's anonymous ids are printed);
- the call count, page images, models, and how many are already graded;
- any `older rubric` count;
- the scan warnings it lists;
- the estimated cost.

Then wait. On the go-ahead, run the same command without `--dry-run` and
with `--max-calls` set to the dry run's call count, so a run larger than
what was approved is refused rather than paid for.

Report the scores it prints and its `Spent:` line, which is the actual cost.
For an `ERROR` line, rerunning grades only what failed; that is a new paid
run, so go back to the dry run.

## Stop 4: after a sample is graded

```
llmgrader_exam tally --work W --sample 3 --question 2
llmgrader_exam card  --work W --sample 3 --question 2
```

`tally` is free. It prints, for each rubric item, how many exams lost it
and which ones, with no evidence. `card` writes `W/cards.html`, with the
pages embedded. Never open it. Give the instructor its path. A phone shows
about five exams' cards at most; for more, write several files with `--exam`
and `--out`.

Report:

- the scores, and the mean, from `tally`;
- the items that cost points, as counts: "2 of 3 lost (b) II stated";
- what you see in the evidence of `W/grades/<id>.json` for those items,
  described as a **kind** of answer ("both computed II from the loop's
  dependency distance, not from the pipeline depth"). Never quote a
  student's words, and don't tie a description to an id unless the
  instructor asks about that exam.

You may point out a grade that looks inconsistent with the rubric or with
the other exams, and recommend what to change. Whether a grade is fair is the
instructor's call: they decide after reading the cards.

A regrade with an unchanged rubric can move a borderline item by a point or
two. That is noise from the model. Say so rather than regrading until it
comes out right.

## Stop 5: a rubric edit

The rubric is in the unit file named in `W/exam.json`, in the course
repository. When the instructor wants a grade changed, propose the edit as a
diff of that file and wait. Apply it only when they say so. Don't commit it
unless they ask.

What has worked on real exams:

- **Put each rule in the item it changes.** The grader applies a rule in
  that item's notes reliably, and a general note in `grading_notes` much
  less so.
- **Charge one error once.** When a mistake carries into later parts, say in
  each later item that work consistent with the earlier answer earns the
  point.
- **The item's display text steers the grader.** If an item awards the
  wrong answer, the label is usually what's wrong, not a missing note.
- Credit what shows understanding, such as a correct calculation, even
  when a step the rubric expects is not written down.

After applying an edit, run the `--stale` dry run for the same selection:

```
llmgrader_exam grade --work W --sample 3 --question 2 --stale --dry-run
```

It also checks that the unit still parses; if not, fix the edit and say
what you changed. Report how many grades the edit made stale and the cost,
then stop. That is stop 3 for the regrade. After it, go back to stop 4.

## Stop 6: before growing the sample or grading everyone

When the instructor finds the cards fair, recommend the next size: a bigger
sample, such as 50%, or all exams. Wait for them to choose, then go to stop 3
for that selection. Problems with an unfinished rubric stay at their sample
size.

## When everything is graded

`llmgrader_exam status --work W` shows `graded: N of N`. Then:

```
llmgrader_exam review --work W
llmgrader_exam tally  --work W
```

Report the scores per problem from `tally`, any failed calls, and the
answers graded with a scan warning or blank. Give the path of
`W/review.html`, which lists the riskiest grades first
(`#2-review`). The instructor decides what to regrade. A regrade of one
exam's problem is `--regrade --exam <id> --question <n>`, and goes through
stop 3.

The next phase is [release.md](release.md), once the instructor says the
grades are final.
