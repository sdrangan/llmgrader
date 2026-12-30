# Plan: a lab in steps

**Status: agreed in discussion with Sundeep (2026-12-30), not built.** It extends `lab_checks.md` and
replaces its section "Left out: a build DAG". A lab without steps works as it does now.

## The need

A lab's `lab.py` is one script. Python stops at the first error, so a student halfway through one part
cannot run what comes after it, and `check` sees only what the whole script left. Students should be able to
finish and test one small step at a time. Later labs will also have slow steps, such as a radio capture.
Every lab should use the same method.

## In brief

- **Students write ordinary classes,** one for each part of the lab, each in its own file. A method is a step,
  and `self` holds the variables.
- **The author writes a build file,** which lists the steps in order. Students run it and don't edit it.
- **Nothing is declared about variables.** The tool watches each method run, and sees what it reads and sets.
- **A check is a method too.** It returns a `Checks` object.
- **A failed step or check holds back only what uses its variables.**
- **Everything runs again each time,** except the steps that the author marks as slow.
- **A grade step has the portal grade the work,** only when the student asks for it.

## What each person writes

The student, in `points.py`:

```python
class Points:
    def draw(self):
        """Draw the points, and split them into halves for training and test"""
        # TODO: set self.Xtr and self.Xts, 500 by 2

    def plot(self):
        """Scatter plot of the training points"""
        fig, ax = plt.subplots()
        # TODO
        return fig
```

The author, in `checks.py`:

```python
class KdeChecks:
    def __init__(self, points, density):
        self.points, self.density = points, density

    def points_check(self):
        c, X = Checks(), np.asarray(self.points.Xtr)
        c.that("n-points", X.shape == (500, 2), ok="500 points", note=f"Xtr has shape {X.shape}, not (500, 2)")
        return c
```

The author, in `lab_build.py`:

```python
from llmgrader_lab.steps import FunctionStep, GradeStep, Lab

from checks import KdeChecks
from density import Density
from points import Points

points = Points()
density = Density(points)                       # it uses points.Xtr
checks = KdeChecks(points, density)

lab = Lab()
lab.add(FunctionStep("draw", points.draw))
lab.add(FunctionStep("points_check", checks.points_check))
lab.add(FunctionStep("plot_points", points.plot, files=["scatter.png"]))
lab.add(GradeStep("grade_points", question="Points"))
lab.add(FunctionStep("fit", density.fit))
lab.add(FunctionStep("density_check", checks.density_check))

if __name__ == "__main__":
    lab.main()
```

The student's files import nothing from `llmgrader-lab`. In a notebook, `p = Points(); p.draw()` works, and
`p.Xtr` is there to look at.

**A constructor only stores what it is given.** The build file makes every object before any step runs, so an
error in a constructor would stop the whole lab.

## What a student runs

```bash
python lab_build.py --list                      # the steps, in order
python lab_build.py --through points_check      # up to this step
python lab_build.py                             # everything
python lab_build.py --keep-going                # also what uses a failed result
python lab_build.py --redo capture              # run a slow step again
python lab_build.py --grade grade_points        # have it graded. Paid
```

```
[ok]    draw: no error
[FIX]   points_check
    [ok]  n-points: 500 points
    [FIX] cluster-shape: the left cluster should be tilted. ...
[wait]  plot_points: uses Xtr, so fix points_check first
[skip]  grade_points: to have it graded, add --grade grade_points
[TODO]  fit: it has not set anything yet
```

| Mark | Meaning |
|---|---|
| `[ok]` | It ran without an error. This does not say that the result is right |
| `[FIX]` | It raised an error, a check failed, or a file it should make is not there |
| `[TODO]` | It set nothing, returned nothing and has no files |
| `[wait]` | It uses a variable that is not set, or that a failed step or check is about |
| `[saved]` | A slow step, reused |
| `[skip]` | A grade step that was not asked for |

An error in the student's code is shown with its file and line, as `check` does now.

## The classes

```
LabStep             name, files, slow, needs; run(config); completion_text(result)
├── FunctionStep    calls a function or a bound method, with no arguments
└── GradeStep       calls the portal, only when asked
```

`Lab.run(config)` gives the config to every step. The config holds the options above, and `params` for a
lab's own settings. `FunctionStep` does not pass it on, so a student's method takes no arguments. `Lab.main()`
reads the command line, and calls `run`.

### What a function returns

| It returns | Printed | Passed |
|---|---|---|
| nothing | "no error" | yes |
| a string | the string | yes |
| a figure, or anything with `savefig` | "no error" | yes. It is saved as the step's one file |
| a `Checks` object | a line for each check | if every check passed |

The text comes from `LabStep.completion_text(result)`, which a new kind of step can override. The text only
describes the result. Whether the step passed is kept apart, since later steps and the grader depend on it.

`Checks.that` gets an optional `ok=`, a message for when it passes. A measured value in it is rounded, so that
the same run gives the same text on every computer.

## How the tool knows what a step uses

When a step is added, the tool puts the method's object under watch: its class becomes a subclass that notes each
attribute that is read or set while a step runs. The objects it holds, such as `density.points`, are watched when
their own steps are added. An object with no step of its own, such as `checks`, is only read from.

A small trial (2026-12-30) worked with plain classes. When a check failed, the steps that used its variable waited,
and the other part still ran.

**What a failure holds back.** The variables that a failed step had set, and for a failed check, the variables that it
read *and that were set since the check before it*. Without that limit, a failed check in part 3 that also reads a
part 1 variable would hold back everything that uses part 1.

**Limits, each of which needs a test:**

- Changing an array in place, such as `self.x[3] = 0`, looks like a read. For `[TODO]`, and to save the variables,
  compare arrays before and after the step.
- The signal that stops a waiting step must not be caught by a student's `except Exception`.
- A debugger that shows `self` reads every attribute. That must not hold back the step being debugged.
- `vars(self)` and `self.__dict__` are not seen.

## Order, and slow steps

The steps are an ordered list. What each one needs is known only after it has run, so `--through X` runs every step
before X. Lab 1 of introwireless takes about 7 s in all.

**Nothing is cached unless the author says `slow=True`.** The first prototype cached every step, by the source code of
its function and what that uses. In a trial it gave old results after a change to a constant that was a list, and after a
change to a helper used as `helper.f()`. It also gave another answer when a step changed its input in place. A student
who fixes a mistake and sees the old answer stops trusting the tool.

A slow step is reused if nothing in its record has changed: its student files, the values of the variables that it read,
and its output files. `--redo` runs it again.

- `needs` is optional, and is only for a lab with a slow step. If a step has it, `--through` that step runs only the
  steps named and what comes before them, and so does not start a capture that it doesn't use.
- **What a step does besides setting variables is lost when it is reused,** such as registering an antenna with a
  library, or drawing from a shared random generator. The guide says to keep both out of slow steps.

## Saved results

Each run saves the variables that a step set in `results/steps/<step>/`: arrays as `.npz`, and anything else with
`pickle`. `load("draw")` returns them, for a notebook, a prompt or an agent. NumPy is used only if the lab's code has
already imported it, so `llmgrader-lab` still depends on nothing.

- A pickle can run code when it is opened. These files are only opened by the student who made them. They are in
  `results/`, which git ignores, and are never copied, sent or read by the portal.
- An object that cannot be saved is left out, with a note. It is an error only for a slow step.

`files` are paths in `results/`. The tool deletes them before the step runs, so that an old plot is never taken for a
new one.

## Checking and grading

### The unit XML

`steps` takes the place of `function`:

```xml
<checks src="checks.py" steps="lab_build.py">
  <check id="n-points">Xtr has 500 points</check>
</checks>
```

- **Parts stay in the XML,** where each file and check already has its part. The build file does not repeat them.
- Every question of the lab names the same build file. An id is used once in the lab, so one run can fill in the record
  of each question.
- A check that is in the XML and never reported is a failed check. One that is reported and not in the XML is the
  author's mistake.
- An older `llmgrader-lab` asks for `function`, does not find it, and says to upgrade.

### `llmgrader_work check`

It runs the build file with the engine that `python lab_build.py` uses, with three differences:

- It runs everything afresh, so a saved result cannot hide a mistake. **A slow step is the exception,** since a
  capture cannot always be repeated. If it is reused, the record says so, and the grader is told.
- It goes on past failed checks, as it does now. One mistake in part 1 must not leave part 3 without results.
- It writes the record, `results/<question>.json`. Only this command does.

It never grades: grade steps are skipped.

### Results that stay current

Today a record has one list of files, so an edit to part 2 puts part 1's results out of date. With steps, the
record also says which files each check and each plot came from:

```json
"uses": {"n-points": ["points.py"], "scatter.png": ["points.py"], "sums-to-one": ["density.py", "points.py"]}
```

These are the file of the step's method, the local modules that file imports, and the same for each step whose variables
it read. A check or plot is out of date only if one of its own files changed. The tool and the portal both use this,
for the question or part being graded.

`uses` is an optional field, so the format number stays the same. The version of the lab's checks becomes a hash of
`checks.py` and the build file together.

### Grade steps

`GradeStep(name, question=None, part=None)`. When asked for, it runs `llmgrader_work check`, `copy_results` and `grade`
for that question or part.

- **`--grade` names one step.** If it meant all of them, a student would pay for each part, and then for the whole lab.
- It asks before a payment, and does not grade unchanged work again, since `grade` does both.
- Asking for a grade is the choice that `copy_results` stands for, so it copies without another question.
- **It never commits or pushes.** If the lab is graded through a public link, it stops and says what to push.
- The points come from the rubric and the AI grader. Checks stay evidence, as in `lab_checks.md`.

## Publishing

`llmgrader_publish_lab` already takes marked solutions out of files and runs the checks on both versions. For a lab in
steps it also stops if:

- a skeleton file does not compile, such as a method left with no body. A docstring is enough of a body;
- the solution has a step that is not `[ok]`;
- the build file marks a step as slow and gives it no way to run on the author's computer. `--run-checks` may
  reuse a saved result there, and says so.

It publishes `lab_build.py` and `checks.py` as they are, and asks for the version of `llmgrader-lab` that has steps.

`llmgrader_validate` refuses `<checks>` with both `function` and `steps` or with neither, an id used twice in the lab, and
a notebook as the `alt` of a file in a lab with steps. A student can explore in a notebook, and submits the `.py` files.

## Order of work

1. **`steps.py` in `llmgrader-lab`:** the classes, watching, `Checks` with `ok=`, saved results, slow steps, the command
   line. Usable alone, with no change to the portal. Standard library only.
2. **`check` and `copy_results`:** the runner starts the build file, and the record gets `uses`.
3. **The portal, schema and validator:** `steps=`, `uses`, the hash of both files, the note on a reused step.
4. **`GradeStep`.**
5. **Publishing, an example, the guide and the skills.** The authoring skill says when to use steps and how to divide a
   lab. The students' skill covers `--through`, `load` and `--grade`.

Then release `llmgrader-lab` 0.9.0, and tell the introwireless course that this version has it. Its agent converts Lab 1.

**The example** is a second folder, `example_repo/labs/kde_steps`, with the KDE lab in steps. `labs/kde` stays as it is, to
show that a lab without steps still works. Nothing from a course's private repository goes in this one.

## Tests

- Both KDE labs give the same check results for the same code.
- A mistake, an exception and an unwritten method in part 1: part 2 still runs, and so does part 1 with `--keep-going`.
- Each limit under "How the tool knows what a step uses".
- A change to a constant, a helper module or an input shows at once in every step that is not slow.
- A slow step is reused, and runs again after a change to its file, its inputs or its output file.
- An old plot is gone if its step no longer makes one.
- Editing part 2 leaves part 1's results current, in the tool and on the portal. Editing part 1 does not.
- `check` and `python lab_build.py` without `--grade` never call the portal to grade.
- `lab_tool` imports no package outside the standard library.
- A lab without steps gives the same results file, byte for byte, as before.

## Left out

- **`BuildDag`.** It passes files between steps and compares their dates, which suits Vitis and other programs. These labs
  pass arrays inside Python.
- **Points from checks.** The score would come from the student's computer. If it is wanted later, single rubric items
  could be marked as scored by a check.
- **Steps written inside a notebook.**

## Still to settle

- Should `needs` be there at all? Instead, `--through X` could skip a slow step that has never run, and a later step that
  uses it would say to run it first. That is less to explain, but the student must run the slow step by name.
- Whether watching attributes works well with the VS Code debugger. Try it early in step 1, since it could change the design.
