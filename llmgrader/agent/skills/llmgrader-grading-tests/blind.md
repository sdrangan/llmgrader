# Having a model answer the unit blind

The goal: find out whether each question can be answered from its text, and
whether the rubric rewards a right answer that the instructor didn't write.
It isn't a measure of how hard the unit is for students, so don't present a
high score as "too easy". A strong model getting nearly everything is the
expected, good result.

The manual is `docs/admin/buildcourse/aitest.md`. The sections cited below
are in it.

There are two paid runs, each with its own stop 2: the model answers, and
then the grader grades the answers.

**Don't answer the questions yourself instead.** You can read the solution
and the rubric. `llmgrader_answer` sends the question text, part labels,
points and figures, and nothing else, which is the whole point.

## 1. The answers

```
llmgrader_answer <unit file> --out <unit folder>/tests/ai_answers.xml --cost --dry-run
```

Show the calls, the models and the estimated cost, then wait. On the
go-ahead, run it without `--dry-run`. One answer per question is enough
unless the instructor asks for more. `--qtag` picks one question. The
default is the model that would grade the question.

- **"question image(s) did not resolve"**: the model would answer without the
  figure, and the score would mean nothing. Build the package with
  `create_soln_pkg`, add `--pkg soln_package`, and dry-run again.
- **The output file exists**: it may hold answers the instructor has edited.
  Write to a new name. `--force` only if they say so.
- **An empty or refused answer** is kept in the file on purpose. If the
  grader then gives it points, that's a serious finding about the rubric.

## 2. The grades

The cases assert nothing by default, so check them without the coverage
report, then do the dry run and stop 2 as in
[run.md](run.md#stop-2-before-every-paid-run):

```
llmgrader_test check <unit folder>/tests/ai_answers.xml --no-coverage
llmgrader_test run <unit folder>/tests/ai_answers.xml --dry-run
```

Since nothing is asserted, `PASS` here says nothing about the score. Read the
scores and the evidence in `local_data/gradetests/report.json`.

## 3. Stop 3: what it says about the unit

Read every answer against the solution yourself, including the ones with full
marks, since the grader can also be too generous. For each point lost, look
for the cause in this order (`#reading-a-low-score`):

1. the question doesn't ask for what the rubric rewards;
2. a rubric item keys on wording or one method;
3. the model couldn't see a figure: the score means nothing;
4. the model really was wrong. Conclude this last.

Report, question by question:

- whether the model read the question as intended, and which words it took
  another way if not;
- rubric items that a correct answer was denied, or a wrong one given, with
  the evidence;
- any change you propose, to the question or the rubric, as a diff.

Then wait. Changes and reruns go as in [run.md](run.md#stop-3-explain-a-failure).
The stored answers are frozen, so after a **rubric** change grade the same
file again: the rubric is then the only thing that moved. After a change to
the **question**, the old answers answer the old question. Get new ones, which
is a new paid run.

## 4. Keep the useful ones

A near miss is a good grading test that nobody had to invent. Offer to turn it
into one: a description in plain words, and the result the instructor says it
deserves ([cases.md](cases.md#4-stop-1-show-the-instructor)). Don't put a
full-credit expectation on an answer you know is wrong.
