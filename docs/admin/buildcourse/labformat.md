---
title: Lab Format
parent: Reference
nav_order: 2.5
has_children: false
---

# Lab Format

A lab is a [unit file](./unitxml.md) whose questions have a `<submission>`. This page
describes what a lab adds to one. For what a lab is, and one worked through from start to
finish, read [Writing a Lab](./labs.md) first. The examples are from
[`example_repo/labs/kde`](https://github.com/sdrangan/llmgrader/tree/main/example_repo/labs/kde).

## The files students submit

`<submission>` goes in the question, after its text:

```xml
<submission sources="folder, zip, github, private-github">
  <file id="readme" path="README.md">How to run it, and what goes wrong at small and large widths</file>
  <file id="code" path="lab.py" alt="lab.ipynb">All of the code</file>
  <file id="width" path="results_final/width.png">Score against width</file>
</submission>
```

### Where the files come from

`sources` lists the ways that students may submit. The page shows them in your order and
selects the first, so **put the one that you recommend first**.

| Source | What students do |
|---|---|
| `folder` | Choose a folder on their computer. Only the listed files are sent |
| `zip` | Choose a zip of that folder |
| `github` | Paste a link to a folder in a **public** repository |
| `private-github` | The same for a **private** one, which the portal reads with [a token that the student makes](../../student/private.md) |

- **Without `sources`, only `github` is allowed.** So a question that you wrote before stays as
  it was. `type="github"`, the older form, means the same.
- **All are graded alike:** the same files, limits, prompt and rubric.
- **Files that aren't public are not kept.** For a folder, a zip or a private repository, the
  portal records the names, sizes and hashes. The feedback can still quote a line.
- **On Gradescope,** the student's download has the files of an upload, for a person to look at.
  For a repository it has the link, and you can't open a private one.
- The questions of one lab must all have the same `sources`.
- Students can have a lab graded [from their own folder](../../student/local.md), whichever you allow. With
  `folder` or `zip` they need no Git.
- Change the question's text too, if it tells students to push.

### Trying it yourself

As an admin you can use any source on any question, so you can grade an example solution from a
folder on your computer before students get the question. Nothing has to be published. Sign in, open
the question, and choose **Folder**. Each press of Grade is one paid call. Those grades are marked as
tests, and the ready-made Analytics queries leave them out.

### The files

| Attribute of a `<file>` | Meaning |
|---|---|
| `id` | A name for the rubric to use: lower case, digits and hyphens |
| `path` | Where the file must be in the student's folder, capitals included |
| `alt` | Optional: one other path that is also accepted |
| `part` | Optional: the parts of the question that use the file. See [One question with several parts](#one-question-with-several-parts) |

The text describes the file, and the question page shows students the list.

When a student presses **Grade**, the portal reads the listed files: those that the
browser sent, or those at the repository's latest commit. If one is missing, empty or
unreadable, it says which, and nothing is graded or paid for. The student can fix it and try
again, or choose to be graded without it. The feedback names the files that were graded, with the
commit, or with short hashes for an upload.

- **Files can be** images (PNG, JPEG, GIF, WebP), Markdown, text, code and
  notebooks. Each can be up to 5 MB, and all together up to 20 MB. A text file,
  or a notebook without its outputs, can have up to 100,000 characters.
- **A notebook is read without its saved outputs.** Ask for its plots as files.
- **The portal has no GitHub account.** It reads public repositories, and private ones with the
  student's own token.
- For a project too open for a fixed list, use an
  [open project](./unitxml.md#how-students-answer) instead. A question can't be both:
  `llmgrader_validate` reports `<submission>` with `repository` or `web_search` as an error.

## A lab in parts

There are two ways to write one. In both, students give the same link every time, and can get
feedback on part 1 before they start part 2.

| | A question for each part | One question with several parts |
|---|---|---|
| Good for | Parts that stand alone | One program and one run that every part uses |
| Checks | A function for each part, each with its own run | One function, one run and one results file |
| Final grade | One for each question | One, with Part = All |

### A question for each part

Write a `<question>` for each, with its own files, rubric and points. All of them go in the
lab's unit. A part's name is its `qtag`, in lower case with hyphens. "Best width" is
`best-width`, and `llmgrader_work check labs/kde best-width` checks it.

### One question with several parts

Give the question its [`<parts>`](./unitxml.md), as in any other. Then name the part that each
file and check is for, by its label:

```xml
<submission type="github">
  <file id="code" path="lab.py">All of the code</file>
  <file id="scatter" path="results_final/scatter.png" part="1">The points</file>
  <file id="width" path="results_final/width.png" part="2, 3">Score against width</file>
</submission>
<checks src="checks.py" function="kde">
  <check id="n-points" part="1">Xtr has 500 points</check>
  <check id="best-width" part="2">The best width is sensible</check>
</checks>
```

- **No `part` means every part needs it,** as `lab.py` here. A file can name several parts, and
  a check only one.
- **Grading one part asks only for its own files,** and sends only those, with its own checks.
  A missing or changed plot of part 2 does not hold up part 1. Part = All needs everything.
- **`llmgrader_work check labs/kde --part 1` shows only part 1's checks.** The program still runs once,
  with every check, and one results file covers the whole lab. Without `--part`, the output
  is grouped by part.
- **The grader is told** which part each check belongs to.
- **A rubric item can point only to files and checks that its part has.** `llmgrader_validate`
  says so if one does not, and if a part has no file at all.

### Two folders for results

A lab whose files are in `results_final/` uses two folders:

| Folder | What it holds |
|---|---|
| `results/` | What the code writes, on every run. Git ignores it |
| `results_final/` | The run that the student chose to submit, which is graded |

So the code writes `results/width.png`, and `<submission>` asks for
`results_final/width.png`. `llmgrader_work copy_results` copies one to the other.
Students can experiment freely, and nothing is submitted until they copy it.

Nothing is locked: a student who is stuck on part 1 can go on. If part 2 needs what
part 1 makes, give students a known-good copy as a
[document](#what-students-start-from) with `student="full"`.

## Checks that run the student's code

The model reads code and plots, but it runs nothing. A few lines of yours can tell a
student at once, and for free, that a cluster has the wrong shape. They run on the
**student's** computer, when the student types `llmgrader_work check`.

```xml
<checks src="checks.py" function="points">
  <check id="n-points">Xtr has 500 points</check>
  <check id="cluster-shape">The left cluster is tilted</check>
</checks>
```

`<checks>` goes after `<submission>`. `src` is a Python file in the lab's folder, and
`function` is the function in it for this part:

```python
import numpy as np

def points(checks):
    v = checks.run("lab.py")                # the variables that it leaves
    X = np.asarray(v["Xtr"])
    if not checks.that("n-points", X.shape == (500, 2), f"Xtr has shape {X.shape}, not (500, 2)"):
        return
    left = X[X[:, 0] < 0.3]
    r = np.corrcoef(left.T)[0, 1]
    checks.that("cluster-shape", r > 0.5, "the left cluster should be tilted. Its x and y have a "
                f"correlation of {r:.2f}, and about 0.7 is expected")
```

| Call | What it does |
|---|---|
| `checks.run("lab.py")` | Runs the program, or the notebook given instead, and returns its variables |
| `checks.that(id, ok, note)` | Passes if `ok`. The student sees the note if not |
| `checks.fraction(id, frac, note)` | Passes if `frac` is 1, and says how much passed if not |
| `with checks.attempt(id):` | Passes if the block raises nothing |
| `checks.note(text)` | Says something that is neither |

- **An error in the student's code is a failed check, not a crash.** If the program
  stops at a later part, the checks use what it had done by then.
- **Checks give no points.** Those are in the rubric only.
- **Students can read `checks.py`.** Test a property, such as a shape, a sum or a range,
  and not the answer itself.
- **Checks rely on names,** such as `Xtr`. The starting file gives them. State them in the
  question too, for students who write their own program.
- **Allow for randomness.** Run your solution with a hundred seeds or so. A check that
  fails one right answer in twenty is a bug.
- **Round the numbers in a note.** The last digits differ from one computer to another.
- `time_limit="600"` on `<checks>` gives the code more than the usual 120 seconds.

### What the portal does with the results

`copy_results` also saves what the checks found, in `results_final/points.json`, with a
hash of each file they were made from. Before anything is paid for, the portal compares:

| Results | What happens |
|---|---|
| Up to date | They are sent to the grader |
| Out of date: the code, a plot or `checks.py` has changed | The student is told to run `check` and `copy_results` again |
| Missing | The same |

A student can choose to be graded anyway. The results are then not sent, and that by
itself costs no points.

**A student can edit the results file,** so it is evidence and not proof. The grader is
told so, and believes the code when the two disagree. Point to a check with
`<check ref="..."/>`, and name a file to read as well:

```xml
<condition>Judge <file ref="code"/>.
  ...
  - <check ref="cluster-shape"/> is evidence, but the code decides.</condition>
```

`llmgrader_validate` warns about a condition that points to a check and to no file.

## A lab in steps

A long lab is easier to do **one small step at a time**: make the points, check them, plot them, go on.
You divide the lab into steps, and put checks between them. The student runs up to any step:

```
> python lab_build.py --through plot_points

[ran]   draw: no error
[FIX]   points_check
    [ok]  n-points: 500 points in each half
    [ok]  cluster-sizes: 58% of the points are in the left cluster
    [FIX] cluster-shape: the left cluster should be tilted. Its x and y have a correlation of -0.03, and about 0.7 is expected
[wait]  plot_points: uses Xtr, so fix points_check first

Next:   write_draw
        Complete the TODOs in draw(), in points.py
```

[`example_repo/labs/kde_steps`](https://github.com/sdrangan/llmgrader/tree/main/example_repo/labs/kde_steps) is the KDE lab
in steps, to compare with `labs/kde`. To make one with an agent, start from [Build a Lab in Steps](./labsteps.md). Students read [Do a Lab in Steps](../../student/labsteps.md), and need `llmgrader-lab` 0.10 or later, and your portal has to be newer than release 0.9.0.

| | One program | Steps |
|---|---|---|
| Good for | A short lab, a notebook, a program that students design themselves | A lab of several parts, a slow or a hardware step, students who need help early |
| Students write | A script | Methods of classes, in `.py` files that you name |
| An edit to part 3 | puts the results of every question out of date | leaves those of parts 1 and 2 current |

### What students write

An ordinary class for each part. Its variables are in `self`, and a method takes no arguments:

```python
class Points:
    def __init__(self, seed=1):
        self.seed = seed

    def draw(self):
        """Draw the points, and split them into halves"""
        # TODO:  Set self.Xtr and self.Xts
        self.Xtr = ...
        self.Xts = ...

    def plot(self):
        """Plot the training points"""
        # TODO:  Create a scatter plot of self.Xtr, and return the figure
```

- **The first line of the docstring is what `--list` shows** for the step, unless you give it a `description`. The docstring is also the body that Python needs when the rest is taken out.
- **`self.Xtr = ...`, with the three dots as they are,** names what the student has to set. Until then the step says `[TODO] draw: set
  self.Xtr`. Write it as a [stub](#marking-a-solution).
- A constructor only stores what it is given. All of the objects are made before the first step, so an error in one stops the whole lab.
- Their files import nothing from `llmgrader-lab`, so they also work in a notebook.

### The build file

`lab_build.py` is yours. It makes the objects, lists in order what the student does and what the lab runs, and ends with `lab.main()`:

```python
from llmgrader_lab.steps import FunctionStep, GradeStep, InstructionStep, Lab

from checks import KdeChecks
from density import Density
from points import Points

points = Points()
density = Density(points)       # it uses points.Xtr
checks = KdeChecks(points, density)

lab = Lab()
lab.add(InstructionStep("write_draw", "Complete the TODOs in draw(), in points.py"))
lab.add(FunctionStep("draw", points.draw))
lab.add(FunctionStep("points_check", checks.points_check))
lab.add(InstructionStep("write_plot", "Complete plot(), in points.py"))
lab.add(FunctionStep("plot_points", points.plot, files=["scatter.png"]))
lab.add(GradeStep("grade_points", question="Points"))
lab.add(InstructionStep("write_fit", "Complete kde() and fit(), in density.py"))
lab.add(FunctionStep("fit", density.fit))
lab.add(FunctionStep("density_check", checks.density_check))

if __name__ == "__main__":
    lab.main()
```

| Step | Who does it |
|---|---|
| `InstructionStep(name, text)` | **The student:** write a method, connect a radio, explain a plot. Nothing runs |
| `FunctionStep(name, function)` | **The lab** calls the function: the student's code, a check of yours, a simulation |
| `GradeStep(name, question=...)` | The portal, when the student asks |

- **An instruction is done when the steps after it pass,** up to the next instruction. A run ends with the first one that is not, under `Next`. So
  put a check soon after each. If nothing follows that can tell, such as for "Explain the plot in README.md", it is shown as a `[note]`. Instructions never
  change a result or a grade. The text can have several lines, and `--list` shows the first.
- **You don't say what a step uses or sets.** The tool watches the variables while a step runs. So it knows what a failed check
  holds back, and which results an edit puts out of date.
- `files` are what the step makes in `results/`. A figure that a method returns is saved as its one file.
- **It sees only variables in `self`.** If a step registers something with a library, sets a global, or changes a setting, the tool can't tell that a later step needs it. Put
  that in a method of its own, and call it in each step that needs it.
- **`GradeStep` has the portal grade** one question, one part (`part="1"`) or, without `question`, the whole lab. It runs only with
  `python lab_build.py --grade grade_points`, and asks before the paid grade.
- **A slow step can be skipped when nothing changed.** Say which files it needs and makes:

  ```python
  lab.add(FunctionStep("capture", radio.capture, needs=["radio.json"], files=["capture.npz"]))
  lab.add(FunctionStep("read_capture", radio.read_capture))
  ```

  It runs again only if a file that it needs, or its own code, is newer than what it made. It gets and gives results in files only, so
  the next step reads the file into `self`. Put it in a file of its own, or an edit to another method runs it again.
- A step can raise `StepFailed("the radio is not plugged in")`, from `llmgrader_lab.steps`, to say what is wrong without a line of code.

### The checks

They are methods too, in `checks.py`, and each returns a `Checks`:

```python
from llmgrader_lab.steps import Checks

class KdeChecks:
    def __init__(self, points, density):
        self.points, self.density = points, density

    def points_check(self):
        c = Checks()
        X = np.asarray(self.points.Xtr)
        if not c.that("n-points", X.shape == (500, 2), f"Xtr has shape {X.shape}, not (500, 2)", ok="500 points"):
            return c
        ...
        return c
```

`that`, `fraction`, `attempt` and `note` are those of the table above. `ok=` is an optional text for when it passes. Import none of the
student's files in `checks.py`.

In the XML, `steps` takes the place of `function`, and every question of the lab names the same two files:

```xml
<checks src="checks.py" steps="lab_build.py">
  <check id="n-points">Xtr has 500 points</check>
</checks>
```

- **One question with several parts** works too. Give `part=` to the [files and checks](#one-question-with-several-parts), as in any lab, and grade a part with
  `GradeStep("grade_1", question="Density Estimation", part="1")`. An edit to the file of part 4 leaves the results of part 1 current.
- **An id is used once in the whole lab.** One run fills in the results of every question.
- Ask for `.py` files. A notebook can't be the `alt` of one.
- `check`, `copy_results` and the portal work as in any other lab. `check` goes on after a failed check, and never grades.

## Reference documents

`<documents>` goes at the top of the unit, before its questions. It lists the
files that the grader compares with:

```xml
<documents>
  <document id="ref-kde" src="plots/kde.png" mcp="open">
    The KDE at widths 0.1, 0.25 and 1.5, and the true density.
  </document>
  <document id="ref-results" src="results.md" mcp="tutor">
    Expected numbers with typical ranges, and common mistakes.
  </document>
  <document id="ref-code" src="soln/lab.py">
    The reference program.
  </document>
</documents>
```

- `src` is relative to the unit file, and must be inside your repository.
- The description is required. It tells the grader what the file is, and stands
  in for the file where it cannot be shown.
- `mcp` says what a student's own AI assistant may do with it:

| Level | A student's assistant |
|---|---|
| `open` | may read it |
| `tutor` | may read it, and is asked to use it for hints |
| `private` (default) | is told that it exists, and what it is |

In the [course MCP](../mcp/overview.md), `get_question` gives a student's
assistant the `open` documents, and `get_solution` the `tutor` ones.

An assistant can be talked into showing whatever it can read, so make anything
that must not reach a student `private`. The portal's grader always sees the
document.

### Pages of the course website

If the lab's instructions are on your class website, the grader can read them too. Name the
files in your **public course repository** with `repo="course"`:

```xml
<document id="instructions" repo="course"
          src="docs/labs/kde/points.md, docs/labs/kde/width.md">
  The instructions that students followed.
</document>
```

- **They are read each time you build the package,** so there is no copy to keep up to date.
  Pull the course repository first, and build again after you change a page.
- `src` is relative to the root of the course repository. Several files, with commas between
  them, are joined into one text, and each starts with its path. The settings at the top of a
  page, between two lines of `---`, are taken out.
- **Images need a document each.** The figures in a page are not sent with it.
- The repository is your clone, which `<code repo="..." root="...">` names in
  [`llmgrader_mcp_config.xml`](../mcp/sources.md). Building the package fails if it is not there.
- **The package records the commit** of the course repository, beside your own, in
  `package_info.json`. It says so if the pages had changes that were not committed.
- `mcp` is `open` unless you say otherwise, since the pages are public. `student` is not used.

Refer to it with `<doc ref="instructions"/>`, usually in the grading notes. Like any document,
it is sent and paid for each time a question that refers to it is graded.

**Never list a document under `<assets>`** in `llmgrader_config.xml`. Anyone can
open those. `create_soln_pkg` copies documents into a folder of the package that
the portal never serves.

### The solution's level

`<solution>` takes the same attribute. **Its default is `tutor`**, as for every
question: a student's assistant can read it. If the solution shows what students
must work out, write:

```xml
<solution mcp="private">...</solution>
```

The assistant is then told that the solution is private. It can still read the
rubric and the grading notes, so don't put the answer in those, or
[hide them until grading](./rubrics.md#hiding-the-rubric-until-grading). A practice
estimate from the student's own assistant is made without anything `private`, and
says so.

## What students start from

You choose, file by file, with `student` on the `<document>`:

| `student` | Students get |
|---|---|
| `none` (default) | nothing |
| `skeleton` | the file, with the parts you marked taken out |
| `full` | the whole file, such as a helper or data |

```xml
<document id="ref-code" src="soln/lab.py" mcp="private" student="skeleton" to="lab.py">
  The reference program.
</document>
<document id="points" src="points.npz" mcp="open" student="full">
  The points to use.
</document>
```

`to` is where students find it in the lab's folder. Without it, the path is the
one in `src`.

`student` is about the published folder, and `mcp` is about a student's
assistant, so a `private` document can still give a skeleton. Two pairs make no
sense, and `llmgrader_validate` refuses them: `full` with `private` or `tutor`,
and `skeleton` with `open`.

A document that only students need, such as data, can be of any type. No
question has to refer to it.

**The grader sees what students were given,** for each file that they submit, and
is told to award nothing for it.

### Marking a solution

Put the code that students write between two comments:

```python
# TODO:  Split the points into halves for training and test
# BEGIN SOLUTION
Xtr, Xts = train_test_split(X, test_size=0.5, random_state=seed)
# BEGIN TODO
# Xtr, Xts = train_test_split(...)
# END SOLUTION
```

Students get:

```python
# TODO:  Split the points into halves for training and test
# Xtr, Xts = train_test_split(...)
```

**The marked file is your working solution.** Run it as it is. Only the students'
version is generated, so never edit that one.

| Marker | What it does |
|---|---|
| `BEGIN SOLUTION` | takes out every line up to the next marker |
| `BEGIN TODO` | optional: lines for students, as they are |
| `BEGIN STUB` | optional: lines for students, with the comment mark taken off |
| `END SOLUTION` | ends the block |

- A marker is a comment line of its own, in the language's comment style: `#` for
  Python, `//` for C++ and SystemVerilog, `%` for MATLAB, `<!-- -->` for Markdown.
- Blocks do not nest, and `BEGIN TODO` comes before `BEGIN STUB`.
- A marker that is misspelled or out of place is an error, never a guess.

**Use a stub where Python needs a line.** A function whose whole body is taken out
does not parse. `llmgrader_validate` checks this, and names the block:

```python
def split(X):
    # TODO: Return two halves
    # BEGIN SOLUTION
    return X[::2], X[1::2]
    # BEGIN STUB
    # return None, None
    # END SOLUTION
```

### Notebooks

Markers work inside a cell, but not across cells. To take out a whole cell, give
it the tag `solution`. **All saved outputs are removed**, since they show the
answer's plots.

## Pointing to files in the rubric

Point to your document with `<doc ref="..."/>`, and to a student's file with
`<file ref="..."/>`:

```xml
<item id="kde_plot" point_adjustment="+2">
  <display_text>The three plots are labeled, and go from spiky, to two smooth
    clusters, to one wide blob</display_text>
  <condition>Judge <file ref="kde"/>, and not what the code should draw.
    Compare it with <doc ref="ref-kde"/>.
    - 2 points: each plot is labeled with its width. Width 0.1 has many small
      spikes, 0.25 has two smooth clusters, and 1.5 has one wide blob.
    - 1 point: one plot does not look like this, or the widths are not labeled.
    - 0 points: two or more plots do not look like this, or the file is missing.
    - Not judged: the height of the peaks, the outline of the wide blob, and
      whether contours, colors or 3D surfaces are used. A width used wrongly in
      the code loses its point for the code, and not here again.</condition>
</item>
```

They work in `<condition>`, `<notes>`, `<grading_notes>` and `<solution>`, and
not in text that students read.

**A question sends only the documents that it refers to.** One that no question
refers to is never sent, and `llmgrader_validate` warns you. Every grading call
pays for the documents, so it also warns when a question's add up to a lot.

### A clear item

Students and the grader read the same text, so each has to be able to tell from it
which score a submission gets. Every item in the KDE lab has the same shape:

1. **The label names what earns the points.** The grader leans on it more than on
   the rest.
2. **Which file settles it.** Students commit old plots, and write READMEs that
   claim more than the code does. For a plot, say to judge the plot, and not what
   the code should draw. For a method, name the code, and say that a right-looking
   plot is not enough.
3. **What earns each score,** from full marks down to 0, in things that can be seen
   or counted. "One is wrong" is clear, and "mostly right" is not.
4. **What is not judged:** seeds, colors, axis limits, another library.
5. **Where a mistake counts,** if it shows in two files. Above, a wrong width loses
   a point for the code, and the plot made with it does not lose another.

**An item whose score changes from run to run is usually not clear.** This one once
said only that width 1.5 is "a single wide blob with a peak near 0.04". A notebook
whose blob had a higher peak got 1 point in some runs and 2 in others, because
nothing said whether the height mattered. With the wording above it got 2 every time.
Grade each example a few times to find
such items.

## What publishing writes, and when it stops

`llmgrader_publish_lab` makes the students' files. [Publishing the lab](./labs.md#publishing-the-lab)
shows how to run it.

**What is public:** the question, and each rubric item's text, condition and
points. Also the description of every document that a condition refers to, and the
contents of the `open` ones. **What is not:** the solution, the grading notes, an
item's `<notes>`, and the contents of `tutor` and `private` documents.

What you push stays in the repository's history, so the command would rather stop
than guess. It stops when:

- **a file in the lab's folder is not in the lab's XML.** Make it a `<document>`,
  or say that it stays private:

  ```xml
  <documents>
    ...
    <ignore>README.md</ignore>
    <ignore>students/</ignore>
    <ignore>*.zip</ignore>
  </documents>
  ```

- **a check fails on your own solution**, or your solution does not make a file that
  students must submit. The checks run before anything is written, in a copy of the
  students' folder with your solution in it;
- **a step does not work on your own solution,** in a [lab in steps](#a-lab-in-steps), or the build file cannot start with the
  students' files, or a grade step names a question or part that the lab doesn't have. All of your steps run, so connect the
  hardware that one needs;
- **every check of a part passes on the students' starting files.** Such checks prove
  nothing. This holds for each part of a question that has several;
- a marker is left in a file that would be published;
- a line from inside a solution block is in any published file. If it gives
  nothing away, such as `plt.close(fig)`, allow it with
  `<allow_shared>plt.close(fig)</allow_shared>` after the `<ignore>` lines.

Running the checks needs the student's tool, `llmgrader-lab` 0.7 or later (0.10 for a lab in steps), and the
lab's own packages. If those are in another environment, name its Python with
`--python`. `--dry-run` and `--check` run none of your code, and so skip the checks.
