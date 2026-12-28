---
title: Writing a Lab
parent: Developing Your Course
nav_order: 2.5
has_children: false
---

# Writing a Lab

In a lab, students write code, save plots, and submit **one link**: to a folder
in their own public GitHub repository. The portal reads the files you list from
that folder and a model grades them on your rubric. The portal runs nothing. Your
own [checks](#checks-that-run-the-students-code) can run on the student's computer.

This page follows a small lab that ships with LLM Grader,
[`example_repo/labs/kde`](https://github.com/sdrangan/llmgrader/tree/main/example_repo/labs/kde):
students draw points from two clusters, estimate their density, and choose the
best kernel width. Those are its three [parts](#a-lab-in-parts).

## Ask the agent

> Make a lab from labs/filter: students smooth a noisy step with a moving
> average of three lengths, plot the results, and choose the best length. My
> solution and its plots are in soln/ and plots/. Give students a starting file,
> with the parts they write left out.

> In the KDE lab, give credit for a contour plot as well as a color map.

> Split the KDE lab into three parts, and write checks that tell students early
> when their points or their kernel are wrong.

> Write three example submissions for the KDE lab, each with one mistake, and
> say what each should score.

> Publish the KDE lab to the course's public repository.

Give the agent your own working solution and the plots it makes. It proposes the
parts, the files to submit and the rubric before it writes anything.

## Where it stops for you

1. **Before writing any file.** It proposes the parts and points, the files that
   students submit, what they start from, what each check looks for, the reference
   documents and who may see each, and the rubric.
2. **After writing the lab.** It shows the lab, its rubric and the students'
   starting files, and what `llmgrader_validate` reports.
3. **Before anything that costs money.** Grading the example submissions makes
   real calls. See [Testing Your Grading](./gradetests.md).
4. **Before publishing.** It shows the list of files that publishing will write
   to the public repository, and what stays private. Committing and pushing are
   yours.

## What to check yourself

- **Who may see each document, and the solution.** `private` is the default for
  a document, but **not for the solution**: see
  [The solution's level](#the-solutions-level).
- **The plots.** Open the reference plots. A grader compares students' plots
  with them, so a wrong one marks right answers wrong.
- **What the rubric reads.** An item about a plot should name the plot's file,
  and an item about the method should name the code. See
  [Pointing to files](#pointing-to-files-in-the-rubric).
- **The checks.** Read each message as a student who is stuck. It should say what is
  wrong, and not give the answer.
- **The starting files.** Read each one as a student would. A comment outside
  the markers stays, and it may say too much.

## The files students submit

A lab is a [unit file](./unitxml.md) with a `<submission>` in its question:

```xml
<submission type="github">
  <file id="readme" path="README.md">How to run it, and what goes wrong at small and large widths</file>
  <file id="code" path="lab.py" alt="lab.ipynb">All of the code</file>
  <file id="width" path="results_final/width.png">Score against width</file>
</submission>
```

| Attribute | Meaning |
|---|---|
| `id` | A name for the rubric to use: lower case, digits and hyphens |
| `path` | Where the file must be in the student's folder, capitals included |
| `alt` | Optional: one other path that is also accepted |

The text describes the file. The question page shows students the list, and the
answer box becomes a field for the link.

When a student presses **Grade**, the portal finds the latest commit, and reads
the listed files at that commit. If one is missing, empty or unreadable, it says
which, and nothing is graded or paid for. The student can push it and try again,
or choose to be graded without it. The feedback names the commit and the files
that were graded.

- **Files can be** images (PNG, JPEG, GIF, WebP), Markdown, text, code and
  notebooks. Each can be up to 5 MB, and all together up to 20 MB. A text file,
  or a notebook without its outputs, can have up to 100,000 characters.
- **A notebook is read without its saved outputs.** Ask for its plots as files.
- **The repository must be public.** The portal has no GitHub account.
- For a project too open for a fixed list, use
  [`<tool>web_search</tool>`](./unitxml.md#-tool-element-optional) instead. It
  cannot see plots.

## A lab in parts

**A part is a question.** Write a `<question>` for each, with its own files, rubric and
points. All of them go in the lab's unit, and students give the same link in each. They
can finish part 1 and get feedback before they start part 2.

A part's name is its `qtag`, in lower case with hyphens. "Best width" is `best-width`.

A lab whose files are in `results_final/` uses two folders:

| Folder | What it holds |
|---|---|
| `results/` | What the code writes, on every run. Git ignores it |
| `results_final/` | The run that the student chose to submit, which is graded |

So the code writes `results/width.png`, and `<submission>` asks for
`results_final/width.png`. `llmgrader_lab copy_results` copies one to the other.
Students can experiment freely, and nothing is submitted until they copy it.

Nothing is locked: a student who is stuck on part 1 can go on. If part 2 needs what
part 1 makes, give students a known-good copy as a
[document](#what-students-start-from) with `student="full"`.

## Checks that run the student's code

The model reads code and plots, but it runs nothing. A few lines of yours can tell a
student at once, and for free, that a cluster has the wrong shape. They run on the
**student's** computer, when the student types `llmgrader_lab check`.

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
rubric and the grading notes, so don't put the answer in those. A practice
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

## Testing the lab

Make a few example submissions, each a folder laid out as a student's would be,
with one mistake in each. A test case names the folder:

```xml
<case id="stale_plot" qtag="Density">
  <description>The code is right, but results_final/kde.png is an old one.</description>
  <submission_dir>../students/stale-plot</submission_dir>
  <expected_points>
    <part label="all" min="2" max="2"/>
  </expected_points>
</case>
```

Two mistakes are worth a case in every lab: **a plot that does not match the
code**, which a grader that reads only code misses, and **a wrong method with a
right-looking plot**, which a grader that looks only at plots misses. Add a right
answer written differently from yours, and one with a file missing.

With checks, add **a wrong plot whose checks all pass**, and **results that a student
edited**. A folder's results have to come from its files, so make them with a script, as
[`make_results.py`](https://github.com/sdrangan/llmgrader/blob/main/example_repo/labs/kde/tests/make_results.py)
does in the KDE lab, and run it again when `checks.py` changes.

```bash
llmgrader_validate labs/kde/kde.xml
llmgrader_test check labs/kde/tests/kde_tests.xml
llmgrader_test run labs/kde/tests/kde_tests.xml --dry-run
```

These three are free. Without `--dry-run`, the last one makes real calls. See
[Testing Your Grading](./gradetests.md).

`llmgrader_answer` skips labs, since a blind answer cannot be a folder of files.

## Publishing the lab

Students get a lab from the course's **public** repository. Run this in your
private solutions repository:

```bash
llmgrader_publish_lab labs/kde --dry-run   # list what would be written
llmgrader_publish_lab labs/kde
llmgrader_publish_lab labs/kde --check     # fails if the public copy is out of date
llmgrader_publish_lab labs/kde --run-checks   # only try the lab's own checks
```

It writes into your clone of the public repository, and commits nothing:

| File | What it is |
|---|---|
| `labs/kde/lab.json` | The files to submit, for a program to read |
| `labs/kde/RUBRIC.md` | How to submit, the question, the points and the rubric, for the student's own assistant |
| `labs/kde/lab.py`, ... | What `student` gives them |
| `labs/kde/checks.py`, `.gitignore` | For a lab with checks: your checks as they are, and `results/` |
| `docs/labs/kde/images/` | The `open` images, for the lab's page |

The lab's page on the course site is yours to write. Point students to
[Doing a Lab](../../student/lab.md), which explains the two repositories and the
submission.

**Students can use a small tool,** `llmgrader-lab`. `llmgrader_lab start` copies the
lab into their repository, and `llmgrader_lab check` says what is missing and prints
the link to paste. List `llmgrader-lab>=0.2` in your course's `requirements.txt`, so that
nobody has to install it separately. `RUBRIC.md` and the course MCP give students
these commands with the lab's own folder in them.

The public repository is the one that `<code repo="..." root="...">` names in
[`llmgrader_mcp_config.xml`](../mcp/sources.md). Without one, add
`--public ../mycourse`.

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
- **every check of a part passes on the students' starting files.** Such checks prove
  nothing;
- a marker is left in a file that would be published;
- a line from inside a solution block is in any published file. If it gives
  nothing away, such as `plt.close(fig)`, allow it with
  `<allow_shared>plt.close(fig)</allow_shared>` after the `<ignore>` lines.

Running the checks needs the student's tool, `llmgrader-lab` 0.2 or later, and the
lab's own packages. If those are in another environment, name its Python with
`--python`. `--dry-run` and `--check` run none of your code, and so skip the checks.

Publish again after you change the question, the rubric or the solution. A file
that the lab no longer gives to students is listed, and is yours to delete.
