# Plan: a lab in steps

**Status: step 1 is built (2026-12-30), the rest is not. See "State of the steps".** Agreed in discussion with Sundeep. It extends `lab_checks.md` and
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
- **Everything runs again each time,** except a step that says which files it `needs`. That one runs only when a file it
  makes is missing or out of date.
- **A grade step has the portal grade the work,** only when the student asks for it.

## What each person writes

The student, in `points.py`:

```python
class Points:
    def draw(self):
        """Draw the points, and split them into halves for training and test"""
        # TODO: 500 points in each, and 2 columns
        self.Xtr = ...
        self.Xts = ...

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
python lab_build.py --redo capture              # run it again, though its files are current
python lab_build.py --debug                     # stop at an error, for a debugger
python lab_build.py --grade grade_points        # have it graded. Paid
```

```
[ok]    draw: no error
[FIX]   points_check
    [ok]  n-points: 500 points
    [FIX] cluster-shape: the left cluster should be tilted. ...
[wait]  plot_points: uses Xtr, so fix points_check first
[skip]  grade_points: to have it graded, add --grade grade_points
[TODO]  fit: set self.density
```

| Mark | Meaning |
|---|---|
| `[ok]` | It ran without an error. This does not say that the result is right |
| `[FIX]` | It raised an error, a check failed, or a file it should make is not there |
| `[TODO]` | It is not written yet: it did nothing, or it left `self.x = ...` in place |
| `[wait]` | It uses a variable that is not set, or that a failed step or check is about |
| `[saved]` | A step with `needs`, whose files are current |
| `[skip]` | A grade step that was not asked for. It is no failure |

An error in the student's code is shown with its file and line, as `check` does now.

## The classes

```
LabStep             name, files, needs; run(config); completion_text(result)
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

## Order, and steps that are not repeated

The steps are an ordered list. What each one uses is known only after it has run, so `--through X` runs every step
before X. Lab 1 of introwireless takes about 7 s in all.

**A step without `needs` always runs.** A slow one names the files that it needs and the files that it makes:

```python
lab.add(FunctionStep("capture", radio.capture, needs=["radio.json"], files=["capture.npz"]))
lab.add(FunctionStep("read_capture", radio.read_capture))        # sets self.iq from capture.npz
```

It runs if a file in `files` is missing, or is older than a file in `needs`, as in waveflow's `BuildDag` (Sundeep,
2026-12-30). `--redo` runs it anyway.

- **The file with the step's own code is always one of its needs.** In `BuildDag` the author adds it as a `SourceStep`, and
  can forget it. So a slow method belongs in a file of its own, where an edit to another method does not repeat it.
- **It takes and passes on results in files only.** When it is skipped, its method does not run, so a variable that it sets
  would be missing, and a change to one that it reads would go unnoticed. The tool gives `[FIX]` for either. The next step reads the file, and is quick.
- `needs` without `files` is an error, since nothing could then be current.
- If the step fails, the tool deletes its files. Half a capture must not look current.
- A need is a file of the lab, or one that an earlier step makes in `results/`. If that step runs again, its file is newer,
  and so this one runs too.

**No variable is ever reused from an earlier run.** The first prototype did that for every step, by the source code of its
function and what that uses. In a trial it gave old results after a change to a constant that was a list, and after a
change to a helper used as `helper.f()`. It also gave another answer when a step changed its input in place. A student
who fixes a mistake and sees the old answer stops trusting the tool.

## Saved results

Each run saves the variables that a step set in `results/steps/<step>/`: arrays as `.npz`, and anything else with
`pickle`. `load("draw")` returns them, for a notebook, a prompt or an agent. NumPy is used only if the lab's code has
already imported it, so `llmgrader-lab` still depends on nothing.

- A pickle can run code when it is opened. These files are only opened by the student who made them. They are in
  `results/`, which git ignores, and are never copied, sent or read by the portal.
- They are only to look at. No step reads them.
- An object that cannot be saved is left out, with a note.

`files` are paths in `results/`. The tool deletes them before the step runs, so that an old plot is never taken for a
new one. When a step is skipped, they stay.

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
- An `llmgrader-lab` before 0.9.0 asks for `function`, does not find it, and stops with "The lab's list of files cannot be
  read (KeyError('function'))". It does not say to upgrade, and that can't be changed in a released version. So the lab's page
  should ask for 0.9.0.

### `llmgrader_work check`

It runs the build file with the engine that `python lab_build.py` uses, with these differences:

- If it skips a step whose files are current, the record says so, and the grader is told. A capture cannot always be
  repeated.
- It goes on past failed checks, as it does now. One mistake in part 1 must not leave part 3 without results.
- It writes the record, `results/<question>.json`. Only this command does.

It never grades: grade steps are skipped.

### Results that stay current

Today a record has one list of files, so an edit to part 2 puts part 1's results out of date. With steps, the
record also says which files each check and each plot came from:

```json
"uses": {"n-points": ["points.py"], "results_final/scatter.png": ["points.py"], "sums-to-one": ["density.py", "points.py"]}
```

These are the file of the step's method, the local modules that file imports, the files of the objects that it read, the
files in `needs`, and the same for each step whose variables it read. A check or plot is out of date only if one of its own files changed. The tool and the portal both use this,
for the question or part being graded.

`uses` is an optional field, so the format number stays the same. The version of the lab's checks becomes a hash of
`checks.py` and the build file together.

### Grade steps

`GradeStep(name, question=None, part=None)`. When asked for, it runs `llmgrader_work check`, `copy_results` and `grade`
for that question or part.

- **`--grade` names one step.** If it meant all of them, a student would pay for each part, and then for the whole lab.
- It asks before a payment, and does not grade unchanged work again, since `grade` does both.
- Asking for a grade is the choice that `copy_results` stands for, so it copies without another question.
- It runs all of the lab's checks first, afresh, since one run writes every record. The other steps do not run a second time.
- **It never commits or pushes.** If the lab is graded through a public link, it stops and says what to push.
- The points come from the rubric and the AI grader. Checks stay evidence, as in `lab_checks.md`.

## Publishing

`llmgrader_publish_lab` already takes marked solutions out of files and runs the checks on both versions. For a lab in
steps it also stops if:

- a skeleton file does not compile, such as a method left with no body. A docstring is enough of a body;
- the solution has a step that is not `[ok]`;
- a step with `needs` sets a variable.

It publishes `lab_build.py` and `checks.py` as they are, and asks for the version of `llmgrader-lab` that has steps.

`llmgrader_validate` refuses `<checks>` with both `function` and `steps` or with neither, an id used twice in the lab, and
a notebook as the `alt` of a file in a lab with steps. A student can explore in a notebook, and submits the `.py` files.

## Order of work

1. **`steps.py` in `llmgrader-lab`:** the classes, watching, `Checks` with `ok=`, saved results, `needs`, the command
   line. Usable alone, with no change to the portal. Standard library only.
2. **`check` and `copy_results`:** the runner starts the build file, and the record gets `uses`.
3. **The portal, schema and validator:** `steps=`, `uses`, the hash of both files, the note on a skipped step.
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
- A change to a constant, a helper module or an input shows at once in every step without `needs`.
- A step with `needs` is skipped, and runs again after a change to its code or a need, when an output is missing, and after
  a failed run.
- An old plot is gone if its step no longer makes one.
- Editing part 2 leaves part 1's results current, in the tool and on the portal. Editing part 1 does not.
- `check` and `python lab_build.py` without `--grade` never call the portal to grade.
- `lab_tool` imports no package outside the standard library.
- A lab without steps gives the same results file, byte for byte, as before.

## Left out

- **`BuildDag` itself.** Its rule for files is used here, for steps with `needs`. The rest suits Vitis and other programs,
  while most steps of these labs pass arrays inside Python.
- **Comparing contents and not dates.** It would save a run when a file is written again with the same bytes. It can be added
  if a slow step runs too often.
- **Points from checks.** The score would come from the student's computer. If it is wanted later, single rubric items
  could be marked as scored by a check.
- **Steps written inside a notebook.**

## State of the steps

**Step 1 is built:** `lab_tool/src/llmgrader_lab/steps.py`, with `Lab`, `LabStep`, `FunctionStep`, `Checks`, `Config` and
`load`. The version of the tool is not raised yet, so nothing is on PyPI. What it settled:

- **The debugger works.** Tried with the real `debugpy`, driven as VS Code does it: at a breakpoint `self` looks as usual and
  every variable can be opened. A read by a debugger is told apart by the files on the stack, so it holds nothing back.
- **`--debug` lets an error through.** The tool catches the errors of a step, so a debugger would otherwise not stop at one.
- **A skeleton can name what to set.** If it has `self.Xtr = ...`, with the three dots as they are, an unwritten step says
  `[TODO] draw: set self.Xtr`. Use this in place of a comment.
- **A step that prints something has done something,** and is not a `[TODO]`. Raising `NotImplementedError` is one.
- Objects are watched only while a step runs, and are ordinary again after it.
- A variable that no step has set gives `[wait]` if a step of the same object is not done, and `[FIX]` with the line if all
  are, since the name is then wrong.
- Not seen: a change inside an object that is neither an array, a list, a dict nor a set, such as `self.data.x = 1`.

**Step 2 is built:** `llmgrader_work check` and `copy_results` in the tool (`runner.run_steps`, `parts.run_steps`). What it settled:

- **The build file ends with `lab.main()`,** which is how the runner finds the lab and its `params`.
- **One run writes the record of every question** that is answered in the folder. Its time limit is the longest of theirs.
- **A check that was never reached is matched to its step** by its id in the method's code. So it can say why: "not reached.
  points_check: uses X, which is not set yet. See draw". An id put together at run time is not found, and gets "no step reported it".
- A step that failed puts its error in the record of each question that uses it, and in no other. If no question uses it, all
  records have it.
- `ok=` texts are in the record too, so the grader sees the measured value.
- The checks file and the build file are in no list of `uses`, since the version of the checks covers them. If the checks
  file imports a student's file, every check depends on that file: it is better if it imports none.
- **A student's file with a syntax error stops the whole lab,** as it does for `python lab_build.py`. The record has the file
  and the line, and then any edit makes it out of date.
- Not seen: a file that a method opens and no step names in `needs`, and the order of draws from one global random
  generator. Give each part its own seed.
- A record says when a step was skipped, so a second `check` can differ from the copy in `results_final/`. Both are current.

**Step 3 is built:** a unit can say `<checks src="checks.py" steps="lab_build.py">`, and the portal grades it. What it settled:

- The portal and the tool use the same `Results.out_of_date`, so they agree on what an edit puts out of date. A test takes a
  lab from its published folder to a grade, with the student's tool and the real portal.
- **The validator reads the build file and never runs it.** It asks for a call of `lab.main()`, since the tool finds the lab by it.
- The grader is told two more things for a lab in steps: "not reached" says nothing about that check, and one mistake must not
  count several times; and a step that did not run again is no fault.
- `llmgrader_publish_lab` already publishes the build file with `checks.py`. The rest of "Publishing" is step 5.
- A needed file that is not Python, such as `radio.json`, is compared by the tool and not by the portal, which reads only the
  listed files and `.py` modules. List it in `<submission>` if it matters.

**Step 4 is built:** `GradeStep`, with `python lab_build.py --grade <step>`. What it settled:

- **`--grade` runs that step alone.** The step runs the whole lab through `check`, so running the steps before it would do
  everything twice. `--through`, `--keep-going` and `--redo` do not go with it.
- `--yes` grades without the question, as for `llmgrader_work grade`. Without a terminal and without `--yes`, nothing is graded.
- A lab with no grade step has no `--grade` option.
- `question=None` means the lab questions that this folder answers, and not the unit's others. A question that is answered
  with another folder is refused, since the checks of this one would say nothing about it.
- **Work with a failed check can still be graded,** as with the three commands. Checks that could not run stop it before a payment.
- To choose a model, or to grade unchanged work again, use `llmgrader_work grade`.
- A step may raise `StepFailed("...")` to say why it did not work, without a file and line of code. A capture step can use it.

**Step 5 is built:** publishing, the example, the guide and the skills. `llmgrader-lab` has the version 0.9.0, which goes to PyPI when this is
on `main`. What it settled:

- **Publishing runs the whole lab once on the solution, and once on the starting files,** and not once for each question.
- **It names only the steps to fix,** and not those that wait for them. A step with `needs` that sets a variable is one of these.
- It also stops if the build file cannot start with the starting files, or if a grade step names a question or part that the lab does not have.
- **All steps run on the solution, a capture included.** So publishing a lab with hardware needs the hardware. If that is a burden, let the
  author's own capture stand in for the step.
- `RUBRIC.md` and `get_question` give the command for the steps, and ask for `llmgrader-lab>=0.9`.
- **The checks of the example passed the solution with 100 seeds.** Its test cases have not been graded by a model, and no blind run of the skills
  was made. Both cost money.

## Instructions

Added after step 5, in `llmgrader-lab` 0.10.0. The list of steps named only what the lab runs. So a student saw `draw`, and could not tell that they had to
write it first. Now `InstructionStep("write_draw", "Complete the TODOs in draw(), in points.py")` comes before it.

- **It runs nothing, and is not a result.** `--list` marks it `YOU`, the others `runs`, and a grade `paid`.
- **The steps after it, up to the next instruction, show whether it is done.** A run ends with the first that is not, under `Next`. Instructions in a row share
  the steps after them. One with no step after it, or only a grade, is a `[note]`: nothing can confirm it, and it holds up nothing.
- `FunctionStep` stays next to it. The student writes `draw`, and the lab runs it. If the check called it, an error in their code would look like a failed check.
- **Not chosen:** a `guidance` text on `FunctionStep`. It has no place for work without code, and the list would not say who does what.
- `FunctionStep(..., description=)` takes the place of the docstring in the list.
- No lab used 0.9.0, so nothing is kept for it.
