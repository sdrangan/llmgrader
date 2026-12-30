# Plan: labs in parts, with the author's own checks

**Status: built (2026-12-28), graded once with a model.** See "State of the steps". It comes after `lab_documents.md`, steps 1 to 4,
and changes none of them for a lab that does not use it.

Two needs:

- **Parts.** A student does part 1, gets feedback, and goes on to part 2.
- **Checks that run code.** The model reads code and plots but runs nothing. A few
  lines written by the lab's author can say at once, and for free, that the mean is
  wrong or that a file has the wrong shape.

## Recommendation in brief

- **A part is a question.** Each has its own files, rubric and checks. Nothing new
  in the format.
- **`check` also runs the author's checks**, on the student's computer, and writes
  the outcome in `results/`, with the plots. Git ignores that folder.
- **The student chooses when to keep a run.** `copy_results` copies it to
  `results_final/`, which is committed and graded (Sundeep, 2026-12-28).
- **The results record a hash of each file they were made from.** The portal sees at
  once when they are out of date.
- **Results are evidence, not a grade.** The rubric refers to them, and the model
  still reads the code and can go further.
- **No build DAG yet.** See the end.

## Two folders

```
labs/kde/
  lab.py
  .gitignore          # results/   (shipped with the lab)
  results/            # made again on every run; never committed
    scatter.png
    points.json       # what the checks found
  results_final/      # copied on purpose; committed, and graded
    scatter.png
    points.json
```

The code always writes to `results/`. Nothing but `copy_results` writes to
`results_final/`. So a student can experiment freely, git stays quiet, and what is
graded is something that they chose to submit.

## What a student sees

```
$ llmgrader_lab check labs/kde --part 1

Part 1: Points
  [ok]  lab.py ran in 2.1 s
  [ok]  results/scatter.png
  [ok]  n-points: 500 training points
  [FIX] cluster-shape: the left cluster should be tilted. Its x and y have a
        correlation of 0.03, and about 0.7 is expected
```

They fix it, and run it again until they are satisfied. Then:

```
$ llmgrader_lab copy_results labs/kde --part 1

Copied to results_final: scatter.png, points.json
Now commit and push:
  git add labs/kde && git commit -m "KDE part 1" && git push

$ llmgrader_lab check labs/kde --part 1 --submit
  [ok]  results_final is up to date with lab.py
  [ok]  Everything is committed and pushed
Paste this link into the portal: ...
```

- `copy_results` copies all of a part's files together: its plots and its checks
  from the same run. Picking single files could mix two runs.
- It refuses if `lab.py` has changed since the run, and says to run `check` again.
- **It does copy a run with failed checks,** after saying so. A student may submit
  for partial credit, or for the feedback.
- `check` without `--submit` ends by saying whether `results_final/` differs from
  `results/`. Forgetting to copy is the mistake this design invites.
- `--submit` looks at files and git only, and runs nothing. It prints the link.

Without `--part`, each command does every part.

**The order is suggested, not enforced.** Nothing is locked: a student who is stuck,
or waiting for a grade, can go on. An author can ship a known-good result, such as
`given/points.npz`, so that a mistake in part 1 does not spoil part 2. It is a
document with `student="full"`.

## Writing checks

```xml
<question qtag="Points">
  <submission type="github">
    <file id="code" path="lab.py">All of the code</file>
    <file id="scatter" path="results_final/scatter.png">The points</file>
  </submission>
  <checks src="checks.py" function="points">
    <check id="n-points">There are 500 training points</check>
    <check id="cluster-shape">The left cluster is tilted</check>
  </checks>
  ...
  <condition>The code draws from the right distribution. <check ref="cluster-shape"/>
    is evidence, but read <file ref="code"/> too.</condition>
```

```python
# checks.py -- published to students as it is
import numpy as np

def points(checks):
    v = checks.run("lab.py")                  # the variables it leaves
    X = np.asarray(v["Xtr"])
    checks.that("n-points", X.shape == (500, 2), f"Xtr has shape {X.shape}, not (500, 2)")
    left = X[X[:, 0] < 0]
    r = np.corrcoef(left.T)[0, 1]
    checks.that("cluster-shape", r > 0.5, f"the left cluster should be tilted. Its x and y have a "
                f"correlation of {r:.2f}, and about 0.7 is expected")
```

- `checks` is hwdesign's `Checks` class (`hwdesign/grading.py`), moved into
  `llmgrader-lab` **without points**. Points live in the rubric only. It keeps
  `that`, `fraction`, `attempt` and `note`, and an exception in the student's code
  is a failed check with a message, never a crash.
- `checks.run` runs a script in a fresh process, in the lab's folder, with a time
  limit. It empties the part's files from `results/` first, so that a plot the
  code no longer makes is missing, and not left over. A notebook has its code cells
  run in order.
- **A check relies on names,** such as `Xtr`. A skeleton gives them. If a lab has
  none, the question must state the names, or ask for a file such as
  `results.npz` and check that.
- The checks use the course's packages. `llmgrader-lab` itself still needs none.
- **Students can read `checks.py`.** Test a property, such as a shape, a range or an
  efficiency near 100%, and not the answer itself.
- Allow for randomness. A check that fails one right answer in twenty is a bug.

`llmgrader_publish_lab` runs the checks on the reference solution first, and stops
unless every one passes. It also runs them on the skeleton, and stops if they all
pass there, since they would then prove nothing.

## The results file

```json
{
  "format": 1,
  "lab": "kde",
  "part": "points",
  "checks": "sha256:91c2...",
  "files": {"lab.py": "sha256:5e0a...", "scatter.png": "sha256:77b1..."},
  "results": [
    {"id": "n-points", "passed": true},
    {"id": "cluster-shape", "passed": false, "note": "the left cluster should be ..."}
  ]
}
```

### Why `results_final` is committed

Generated files usually stay out of a repository, and `results/` does.
`results_final/` is a record of a measurement, as a page in a lab notebook is, and
the portal cannot make it again, since it runs no student code.

- No time stamp, path, user or run time is written, so copying the same result
  again changes nothing.
- **Text is hashed after line endings are made the same.** Git changes them on
  Windows, and every result would look stale.
- Notes hold rounded numbers. The guide says so, since the last digits differ
  between computers.
- After a merge conflict, run `check` and `copy_results` again.

## What the portal does

It fetches `results_final/<part>.json` with the listed files, and compares hashes at that
commit. **Before any paid call** it tells the student which it is:

| State | Meaning | Grading |
|---|---|---|
| current | Made from these files and these checks | sent to the model |
| stale | `lab.py`, a plot or `checks.py` has changed since | not sent; "run check and copy_results again" |
| missing | Never copied, or not committed | not sent |

The student may grade anyway in every case.

**A student can edit the file.** It is made on their computer, so no signature would
prove anything. So:

- the prompt calls the results a report from the student's computer;
- when a result and the code disagree, the model believes the code and says so;
- no rubric item gets its points from a result alone. The validator warns when a
  condition has a `<check ref>` and no `<file ref>`.

This is enough for labs that are a small part of the grade. If more is ever needed,
a GitHub workflow in the student's repository could run the checks on a clean
machine. That is a larger setup for each student, and it is left out.

## The example

Split `example_repo/labs/kde` into three parts, one for each question it asks now,
and give it a `checks.py`. Its plots move to `results/` and `results_final/`. Its submissions already test the idea:

| Submission | The checks | The model |
|---|---|---|
| `wrong-points` | fail `cluster-shape` | agrees |
| `wrong-method` | fail: the chosen width is the smallest one tried | reads why in the code |
| `stale-plot` | the plot's hash does not match: stale | sees the wrong plot |
| `wrong-plot` (new) | **pass** | **sees the wrong plot** |

`wrong-plot` shows why the model is still needed: the numbers are right, but the
code draws the same width in every panel. Add two more: `stale-results`,
whose code changed after the check, and `edited-results`, whose file says that
everything passed when the code is wrong.

The submissions that were written from scratch use other variable names, so rename
those that the checks need.

## Tests

- Two runs give the same bytes, on Linux, Windows and Mac.
- `check` never writes to `results_final/`. `copy_results` refuses after `lab.py`
  changes, and copies a failed run.
- `start` ships the `.gitignore`.
- A lab with no parts and no checks still works with `check` alone.
- A checkout with CRLF line endings is current, not stale.
- A script that raises, runs forever or prints a great deal gives a failed check.
- Publishing stops when the reference fails a check.
- The portal reports stale and missing results with no model call.
- Text in a note that addresses the grader is treated as the student's.
- A lab with no `<checks>` behaves, and prompts, exactly as before.

## Order of work

1. **Parts and checks in `llmgrader-lab`:** `--part`, the runner, `Checks`, the two
   folders, `copy_results` and `--submit`. Useful with no change to the portal.
2. **The portal:** states, `<check ref>`, the prompt.
3. **Publishing, the example, the guide pages and the skill.**

## State of the steps

**Step 1 is built,** as `llmgrader-lab` 0.2.0: `runner.py`, `parts.py` and additions to
`rules.py`. It is not on PyPI until the tag `lab-tool-v0.2.0` is pushed. What it settled:

- **A lab with parts has `"format": 2` in `lab.json`,** so that version 0.1.0 asks for an
  upgrade and does not pass a lab it cannot check.
- The checks and the student's code share one process, so a check can use any variable. The
  process is new for each part, and is ended with all that it started when time runs out.
- **Running one part leaves the other parts' results alone.** The code makes every plot on
  each run, from other random numbers, so part 1 would go out of date whenever part 2 ran.
  For the same reason, one result file cannot belong to two parts.
- The record names files as they are submitted (`results_final/scatter.png`), and has the
  student's own modules that the code imported. A README is not in it, since it is not run.
- **A notebook's hash covers its cells only.** Saving it changes its outputs.
- A note loses folders, the user's name and memory addresses, which differ between runs.
- **Code that stops at an unfinished part does not fail the parts before it.** `checks.run`
  gives what the code had done by then, and the results say where it stopped.
- When a run did not make a plot, `copy_results` removes the older one and says so.
- `start` writes the `.gitignore` if the lab has none, and refreshes `checks.py`.

**Step 2 is built:** `<checks>` and `<check ref>` in the schema and validator,
`lab_submission.read_results`, and the prompt's section of results. What it settled:

- **The part's name comes from its qtag:** "Points" is `points`, in `--part` and in
  `results_final/points.json`.
- The portal compares the student's own modules too, as `llmgrader-lab` does: ten at most.
- Notes go inside a block whose end the student cannot write, one line each. The reason that
  results are stale goes to the student, and not to the model.
- **Missing results cost no points by themselves.** The model is told so.
- The build copies `checks.py` into the package, so a new version makes old results stale.

**Step 3 is built:** `llmgrader_publish_lab`, the KDE lab in three parts, the guide, the
student page and the skill. What it settled:

- **`--dry-run` and `--check` do not run the checks.** An agent may use both without
  asking, and must not run code that way. Publishing runs them, and `--run-checks` only
  tries them. `--python` names the environment that has the lab's packages.
- Publishing also stops if the solution does not make a file that students must submit.
- `example_repo/labs/kde/tests/make_results.py` makes the submissions' results, since a
  change to `checks.py` puts all of them out of date.
- `wrong-method` now shows an honest plot, whose best width is the smallest one tried. Its
  old plot could only come from other code, and the hash would give it away.
- **The checks failed none of 120 right answers** with different seeds.

**Graded once with `gpt-5.6-terra` (2026-12-28): 12 of 14 cases scored as expected**, for
$0.22. That includes the wrong plot whose checks all pass, and the edited results. Each of
the two misses was one point, and both go against a condition that is clear:

- `from_starter` got the point for explaining both widths. The grader noted that the README
  leaves out large widths, and took that half from the plot.
- `stale_results` lost the point for its plot. The plot is right, and is the same file that
  got the point in `good_points`. The code draws another shape, and the grader seems to have
  judged the plot by it, although the condition says not to.

One run does not say how often either happens. The rubric was not changed.

Not done: updating the example submissions in `llmgrader-lab-test`, which have the old layout.

## Left out: a build DAG

**Replaced by `lab_steps.md`** (2026-12-30), a small module of its own.

hwdesign's labs use waveflow's `BuildDag`, which reruns only the steps that are out
of date. Its Vitis steps take minutes. These labs take seconds, so a list of parts
is enough.

A lab with a slow step will want it: a capture from a radio, or a long simulation.
**Then extract it, and neither import waveflow nor copy it.** `waveflow/build/build.py`
(about 1,080 lines) needs only two things from waveflow: the board and clock fields
of `BuildConfig`, and `events.py`, which uses only the standard library. As a small
package of its own, waveflow would depend on it, add the board fields in a subclass,
and keep its import names. A DAG step can call the same checks, so nothing here
would be lost.
