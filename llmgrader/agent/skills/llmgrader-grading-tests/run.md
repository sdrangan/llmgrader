# Running the tests and fixing what they find

The goal: every case graded the way the instructor says it should be, and
each failure traced to the question, the rubric or the expectation. This is
the phase that costs money.

The manual is `docs/admin/buildcourse/gradetests.md`. The sections cited
below are in it, unless they name another page.

## Stop 2: before every paid run

Dry-run exactly what you mean to run, with `--dry-run` last:

```
llmgrader_test run <test file> --dry-run
```

Show the number of calls and the models. The dry run gives **no dollar
figure**, even with `--cost`; don't invent one. If this course has a
`local_data/gradetests/report.json` from an earlier run, scale its
`estimated_usd` by the number of calls. Otherwise say that a graded question
costs a few tenths of a cent on the `simple` tier and more on the others.

Keep the run small while the rubric is moving: one question with `--qtag`,
quoted since a qtag has spaces, or one case with `--case`. Recommend
`--repeat 3` for new cases or once a rubric settles, and say that it
triples the calls.

**A unit with a solution figure** may be refused with "did not resolve".
Build the package and grade against it, by adding `--pkg soln_package`:

```
create_soln_pkg
llmgrader_test run <test file> --pkg soln_package --dry-run
```

With `--pkg` the rubric comes from the **package**, not the unit file. Rebuild
after every edit, or the run grades the old rubric.

On the go-ahead, run the same command without `--dry-run`, with `--max-calls`
set to the dry run's count so that nothing larger than what was approved can
start, and with the cost and a readable report:

```
llmgrader_test run <test file> --max-calls 9 --cost --html local_data/gradetests/report.html
```

## Read the result

Report the counts, the cost it printed, and the path of `report.html` for the
instructor to open. The terminal shows the first failing attempt of each
case. `local_data/gradetests/report.json` has the full output of every one:
in `results`, each entry's `rubric_eval` (with the `evidence`), `feedback`,
`failures` and token counts. The next run overwrites both files.

| Verdict | Meaning |
| --- | --- |
| `PASS` | As expected. |
| `WARN` | Passed, but on the edge of its band. Mention it; it's not a failure. |
| `FAIL` | A result or item outside its expectation. |
| `FLAKY` | Passed some repeats and not others. It fails the run. |
| `ERROR` | The case was never graded. |

**If every case is an `ERROR`, or the tokens read `0 in / 0 out`, the rubric
isn't the problem**: the calls never got an answer. Read the first error. A
401 is a missing, revoked or old key. An app that was open when the key
changed keeps the old one until it is restarted. The instructor fixes the key
themselves. A single timeout is worth one rerun with a longer `--timeout`.
Each rerun is a paid run: stop 2.

## Stop 3: explain a failure

Read the evidence before you have an opinion. It says what the grader thought
it saw. Then decide, in this order:

1. **Is the test answer what it claims to be?** A "correct" answer with a slip
   in it, or an "incomplete" one that did include the step, is a bad case.
2. **Is the expectation wrong?** The grader may have applied the rubric as
   written, and the answer may deserve what it got.
3. **Is it the rubric?** Match the symptom:

| Symptom | Usual cause | Fix to propose |
| --- | --- | --- |
| A wrong answer earns an item | The item's `<display_text>` is also true of the wrong answer. The grader follows the label over the condition | Rename the label after the evidence that earns it. More words in the condition rarely help |
| A right answer is denied an item | The item wants a phrase or one method | Describe the substance, name the accepted variants, or add a `one_of` alternative |
| One mistake is charged twice | Two items look at the same evidence, or a later part ignores the carried error | Say in the later item that work consistent with the earlier answer earns it |
| An item drifts between scores over repeats | A vague label, or an all-or-nothing item with nothing to count | A label that names the evidence, and a countable test in the condition |
| Only the total is flaky; the items are steady or fairly ambiguous | The band is tighter than the answer allows | A wider band, or assert the item instead of the total |
| An item asks for something the question never asked for | The question | Ask for it in the question text |

A grader's result can move by a point between runs. One odd result on a
single run of a case that isn't clear-cut may be noise; propose a
`--repeat 3` of that one case before changing anything.

Report for each failure: what the answer was, what was expected and what came
back, the evidence in a line, your diagnosis, and the proposed change as a
diff, to the unit or to the test. Group failures with one cause. If the
expectation is the thing to change, say why the grader's result is the fairer
one; "it makes the case pass" isn't a reason. Then wait.

**A rubric or question edit** follows the authoring skill's
[question.md](../llmgrader-course-authoring/question.md), including its stop
before changing a question students may already have answered. After the
instructor agrees, apply it and check both files, free:

```
llmgrader_validate <unit file>
llmgrader_test check <test file>
```

**Then try it again.** First that question alone (`--qtag`), since a fix to
one item can move its neighbours. When it holds, recommend the whole file
once, with `--repeat 3`. Each is a new stop 2. Don't rerun an unchanged
rubric in the hope of a better result.

When the tests pass, say so with the count and total cost, what changed in the
unit, and what is still uncovered or on a band's edge. If the unit is already
on the portal, the new rubric reaches students only when the instructor
uploads a new package.

## When to run them again

`llmgrader_test check` after any edit to the unit. `llmgrader_test run`
before a unit first goes to students, after a rubric change, and when the
grading model changes. To compare tiers, add `--model complex`.

## A test submission for Gradescope

To test an autograder, Gradescope wants the zip a student would upload.
`--gradescope` writes one from graded cases
(`docs/admin/gradescope/submissiontest.md`).

A submission holds one answer per required question, so pick one case for
each. Choose partly right answers over perfect ones: a score such as 13/20
shows that the autograder read the file (`submissiontest.md#choosing-which-answer-goes-in`).
Name each with `--case`. The alternative, `--first-case`, still grades and
pays for every case in the file.

```
llmgrader_test run <test file> --case by_parts_partial --case graphing_partial --gradescope local_data/submission --dry-run
```

Stop 2 here also shows which case answers which question, and any question
left unanswered, which scores 0. If the dry run asks for
`LLMGRADER_PRIVATE_KEY`, the unit is signed: the instructor sets that
variable themselves, like the API key
(`submissiontest.md#signed-units`).

A case that fails its expectation still goes into the zip with the score it
got. Then stop 4: give the zip's path, the total and the score per question
that Gradescope should show, and where to upload it (**Configure Autograder**,
then **Test autograder**).
