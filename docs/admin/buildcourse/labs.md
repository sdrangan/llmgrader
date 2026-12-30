---
title: Writing a Lab
parent: Developing Your Course
nav_order: 4.5
has_children: false
---

# Writing a Lab

## What a lab is

A **lab** is work that students do on their own computer, or on a lab machine, and not in
the portal's answer box. They write code, run it, and save plots and results in a folder of their
**work repo**, usually with an agent. Then the portal reads the files,
and a model grades them on your rubric, like any other question. The files come from the student's
computer, or from GitHub: you choose [which ways to allow](./labformat.md#where-the-files-come-from).

Use one when the answer is too big for a box:

| The work | Use |
|---|---|
| A derivation, a short answer, a sketch, a few lines of code | An ordinary question |
| A program with its plots, a simulation, a data analysis, a short report | A lab |
| A project with files you can name in advance: code, results and a write-up | A lab, with a part for each milestone |
| A project whose files you can't name in advance | A question with [`<tool>web_search</tool>`](./unitxml.md#-tool-element-optional), which cannot see plots |

A long lab, or one with a slow or a hardware step, can run in steps: see
[Build a Lab in Steps](./labsteps.md). This page comes first, since most of it is the same.

A lab adds three things to an ordinary question:

- **Starting files.** Students begin with your program, with the parts they write taken out.
- **Checks.** Small tests of yours run on the student's computer, as often as they like, and
  say at once that a number or a shape is wrong. They cost nothing.
- **Grading of real files.** The model reads the code, looks at the plots, and reads the
  README.

{: .note }
Labs are new. The example below has been graded with test submissions, and no class has
used one yet. Try your lab with [test submissions](#testing-the-lab) first.

## How it fits together

<img src="../../images/labs/lab_flow.svg" alt="On the student's computer: write code from the starting files, run llmgrader_work check, fix and repeat, then copy_results to keep a run. The files are handed in, as a folder or a link to GitHub. The portal reads them, grades them on the rubric and returns feedback, and the student improves the work and has it graded again" width="100%">

There are three repositories. Two are yours, and each student has one of their own.

**1. Your private solutions repository** has the whole lab. You and your agent write it:

```
mycourse-soln/                 private
  labs/kde/
    kde.xml                    the questions, the rubric, and the files to submit
    soln/lab.py                your working solution, with students' parts marked
    checks.py                  the checks
    plots/, results.md         what a right answer looks like, for the grader
    students/, tests/          practice submissions, to test the grading
```

**2. Your public [course repo](../students/classrepo.md)** has what students start from. One command,
[`llmgrader_publish_lab`](#publishing-the-lab), makes it from the first:

```
mycourse/                      public
  labs/kde/
    lab.py                     your solution, with those parts taken out
    checks.py                  the checks, as they are
    RUBRIC.md                  the questions and what earns points
    responses.xml              the questions, for the student's tool
```

**3. The student's work repo** is where they work, beside their other answers:

```
mycourse-work/                 private, one for each student
  labs/kde/
    lab.py, checks.py, ...     copied from the course repo
    README.md                  the student's
    results/                   every run writes here. Never graded
    results_final/             the run they chose to submit
```

**Allow `folder` first, as this lab does.** The files then go straight from the student's computer, so their work stays private, and nothing has to be pushed
before a grade. A lab that takes only a link to a **public** repository makes students keep a separate one, just for labs. See
[Where the files come from](./labformat.md#where-the-files-come-from).

## The KDE lab, step by step

LLM Grader comes with a small lab,
[`example_repo/labs/kde`](https://github.com/sdrangan/llmgrader/tree/main/example_repo/labs/kde).
Students draw points from two clusters, estimate their density with a Gaussian kernel, and
choose the best kernel width. It has three parts, and **each part is a question**, so a
student can finish part 1 and get feedback before starting part 2. A lab can also be
[one question with several parts](./labformat.md#one-question-with-several-parts).

### 1. The student reads the question

With an agent, they say "I want to start the density estimation lab. What do I do?" The agent copies the lab into their work repo, and tells them. By hand,
they run `llmgrader_work start`, and read the question in `questions.html`, or on the portal. Under the question, the portal lists the files to submit
and what the checks look at. (This picture is from when the lab took only a link to GitHub. It now takes a folder too.)

<img src="../../images/labs/question.png" alt="The Points question on the portal: draw 1000 points from two Gaussian clusters. Below it, the files to submit, lab.py and results_final/scatter.png, then the three checks" width="620" style="border: 1px solid #d0d7de;">

**Longer instructions can go on your class website.** Put the background, the setup steps and
the figures on a page there, and link to it from the question:

```html
<p>Do Part 1 of the <a href="https://you.github.io/mycourse/labs/kde.html">KDE lab</a>.
Draw 1000 points: 60% from a cluster with mean (-1.5, 0) and covariance
[[0.6, 0.4], [0.4, 0.5]], and the rest from ... Keep 500 of them in <code>Xtr</code>.</p>
```

The grader reads the question and the rubric, and **not your website**, unless you give it the
page. Either keep in the question whatever a student is graded on (what to do, the numbers to
use, the names of the variables that the checks look for), or make the page a
[reference document](./labformat.md#pages-of-the-course-website).

### 2. They fill in the starting file

`llmgrader_work start` copies the lab into the student's work repo. This is part of the
`lab.py` they get:

```python
# TODO:  Set the means and covariances of the two clusters.
#   mu[k] is the mean of cluster k, and cov[k] is its covariance
prob = np.array([0.6, 0.4])
mu = np.array([[-1.5, 0], [1.5, 1]])
# cov = ...

# TODO:  Draw n points. First pick a cluster for each point.
#   X[i,:] is point i
# cluster = ...
# X = ...
```

You don't write this file. It is made from your solution, where you
[marked](./labformat.md#marking-a-solution) what to take out:

```python
# BEGIN SOLUTION
cov = np.array([[[0.6, 0.4], [0.4, 0.5]],
                [[0.2, 0.0], [0.0, 0.2]]])
# BEGIN TODO
# cov = ...
# END SOLUTION
```

### 3. They check their code as they go

Say that a student forgets the 0.4 that tilts the left cluster. `llmgrader_work check` runs
their code and your checks:

```
> llmgrader_work check labs/kde points

1. Points
  [ok]  lab.py ran in 2.9 s
  [ok]  results/scatter.png
  [ok]  n-points: Xtr has 500 points
  [ok]  cluster-sizes: About 60% of the points are in the left cluster
  [FIX] cluster-shape: the left cluster should be tilted. Its x and y have a
        correlation of 0.02, and about 0.7 is expected
```

They know at once, and nothing was graded or paid for. The message comes from one line in
your `checks.py`:

```python
checks.that("cluster-shape", r > 0.5, f"the left cluster should be tilted. Its x and y "
            f"have a correlation of {r:.2f}, and about 0.7 is expected")
```

### 4. They choose a run to submit

Every run writes to `results/`, which Git ignores. When the student is happy with one,
`llmgrader_work copy_results labs/kde points` copies it to `results_final/`, with a record
of what the checks found. Then `llmgrader_work grade labs/kde points` has it
graded. Choosing the folder on the portal's page does the same.

### 5. The portal grades it

The portal gets the listed files. If one is missing, or the
results are older than the code, it says so before anything is paid for. Otherwise the model
grades the part on your rubric.

This is a real grade of part 2, by GPT-5.6 Terra, of one of our test submissions. The plots should go from spiky, to two
smooth clusters, to one wide blob:

<img src="../../images/labs/kde_expected.png" alt="The expected plots: many small spikes at width 0.1, two smooth clusters at 0.25, one wide blob at 1.5" width="560">

This submission's code computes all three densities correctly, but its last loop draws the
same one three times:

<img src="../../images/labs/kde_wrong.png" alt="The submission's plots: three panels labeled 0.1, 0.25 and 1.5, all showing the same two smooth clusters" width="560">

**Every check passed**, since the numbers are right. The grader found the mistake, and the
line that made it:

<img src="../../images/labs/feedback.png" alt="The portal's feedback: Partial, 2 of 4. The code computes the KDE correctly, 2 of 2. The plots get 0 of 2, because every panel plots density[1], the width-0.25 density. At the bottom: your own run of the lab's checks passed 3 of 3" width="100%" style="border: 1px solid #d0d7de;">

The student fixes one line, runs `check` and `copy_results` again, and has it graded again.

## What the checks do, and what the grader does

The two are good at different things. **Checks run the code and measure. The grader reads
and looks, and gives the points.**

| | The checks | The grader |
|---|---|---|
| Runs | on the student's computer, for free, as often as they like | on the portal, for about 2 cents a part here |
| Runs the code | yes | no: it reads the code |
| Good for | shapes, sizes, sums, ranges, the right number of points | the method, the plots, the explanation, partial credit |
| Gives points | never | always, from your rubric |

In the KDE lab, they divide the work like this:

| Question | Who answers it |
|---|---|
| Does `Xtr` have 500 points? Is the left cluster tilted? | A check |
| Does the density add up to 1? | A check |
| Is the *plot* labeled, and does it show what it should? | The grader. The checks see numbers, so an empty plot passes |
| Was the width scored on points that were not used in the fit? | The grader reads the code. A check only warns that the best width looks suspicious |
| Does the README explain what goes wrong at small and large widths? | The grader |

**So put a check on what a program can measure, and a rubric item on what takes judgment.**
The two may overlap. A student with a wrong cluster hears it from the check in seconds, and
loses the point from the grader only if they submit it anyway.

### How the grader uses the results

The grader sees which checks passed, as evidence. In the rubric, you say which file decides:

```xml
<condition>Judge <file ref="code"/>.
  - 2 points: it uses the probabilities 0.6 and 0.4, and both means and covariances.
  - 1 point: exactly one of these is wrong, such as a missing correlation.
  - 0 points: two or more are wrong.
  - <check ref="cluster-shape"/> is evidence, but the code decides.</condition>
```

- **Results are evidence, not proof.** They come from the student's computer, and a student
  could edit the file. The grader is told so, and believes the code when they disagree. In
  our test, a submission with results edited to say "all passed" still got only 1 of 3.
- **Old results are not used.** The results name the exact version of each file they came
  from. If the code has changed since, the portal asks the student to run the checks again.
  One who submits anyway is graded without them, and loses nothing for that alone.
- **Passing every check is not a full score,** and a failed check is not a lost point.

[Lab Format](./labformat.md#checks-that-run-the-students-code) shows how to write them.

## A longer lab: run it in steps

A lab can also run in steps, and [Build a Lab in Steps](./labsteps.md) makes one with an agent. You divide it into small steps, with an instruction for each thing that the student does, and checks between them. A
student runs `python lab_build.py --through points_check` to do the first ones. A failed check holds back only what uses its variables, and an
edit to part 3 leaves the results of part 1 as they are. It suits a lab of several parts, or one that captures data
from hardware. A short lab is simpler as one program.

Students read [Do a Lab in Steps](../../student/labsteps.md), which follows this lab [in steps](https://github.com/sdrangan/llmgrader/tree/main/example_repo/labs/kde_steps).

## Ask the agent

> Make a lab from labs/filter: students smooth a noisy step with a moving
> average of three lengths, plot the results, and choose the best length. My
> solution and its plots are in soln/ and plots/. Give students a starting file,
> with the parts they write left out.

> In the KDE lab, give credit for a contour plot as well as a color map.

> Split the KDE lab into three parts, and write checks that tell students early
> when their points or their kernel are wrong.

> Turn labs/filter into a lab in steps, with a check after each method that students
> write.

> Let students upload the KDE lab as a folder or a zip, as well as from GitHub.

> Write three example submissions for the KDE lab, each with one mistake, and
> say what each should score.

> Publish the KDE lab to the course's public repository.

Give the agent your own working solution and the plots it makes. It proposes the
parts, the files to submit, where they may come from and the rubric before it writes anything. It
never changes where the files of an existing question come from unless you ask.

## Where it stops for you

1. **Before writing any file.** It proposes the parts and points, the files that
   students submit and where they may come from, what they start from, what each check looks for, the reference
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
  [The solution's level](./labformat.md#the-solutions-level).
- **The plots.** Open the reference plots. A grader compares students' plots
  with them, so a wrong one marks right answers wrong.
- **What the rubric reads.** An item about a plot should name the plot's file,
  and an item about the method should name the code. See
  [Pointing to files](./labformat.md#pointing-to-files-in-the-rubric).
- **The checks.** Read each message as a student who is stuck. It should say what is
  wrong, and not give the answer.
- **The starting files.** Read each one as a student would. A comment outside
  the markers stays, and it may say too much.

## Doing it by hand

[Lab Format](./labformat.md) describes each piece: the files to submit, parts, checks,
reference documents, starting files, and how to write a rubric item that grades the same
way every time.

## Testing the lab

**Try it once yourself.** Before class, sign in to the portal as an admin, open the question, and
choose the folder of your own solution. You need no repository for this, even if the lab takes only
GitHub links. It costs one grade. See [Trying it yourself](./labformat.md#trying-it-yourself).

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

## Trying the students' commands

`llmgrader_work` asks the portal what the lab wants, so before you upload the course it still gets the old version. To try `check`, `copy_results` and
`grade --dry-run` first, run a portal on your own computer. In your solutions repository, build the package:

```bash
create_soln_pkg --config llmgrader_config.xml
```

Then, in your clone of LLM Grader, serve it. Leave this running:

```bash
python run.py --soln_pkg ../mycourse-soln/soln_package
```

Copy the published lab to a scratch folder, and in its `responses.xml` change `portal=` to `http://127.0.0.1:5000`. Put your solution's files there, and run
`llmgrader_work check` on it. Never commit that copy. Your agent can do all of this: "Try the students' commands for this lab on a local portal."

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
| `labs/kde/responses.xml` | The questions and the portal's address, for the student's tool |
| `labs/kde/RUBRIC.md` | How to submit, the question, the points and the rubric, for the student's own assistant. Without the rubric of a question that [hides it until grading](./rubrics.md#hiding-the-rubric-until-grading) |
| `labs/kde/lab.py`, ... | What `student` gives them |
| `labs/kde/checks.py` | For a lab with checks: your checks as they are |
| `docs/labs/kde/images/` | The `open` images, for the lab's page |

The lab's page on the course site is yours to write, and the question can
[link to it](#1-the-student-reads-the-question). Point students to
[Do a Lab](../../student/lab.md), or [Do a Lab in Steps](../../student/labsteps.md).

**Students can use a small tool,** `llmgrader-lab`. `llmgrader_work start` copies the
lab into their work repo, `check` says what is missing, `grade` has the portal grade the work, and
`submit` makes the zip for Gradescope: see [Do a Unit by Hand](../../student/local.md).
List `llmgrader-lab>=0.8` in your course's `requirements.txt` (`>=0.10` for a lab in steps), so that
nobody has to install it separately. `RUBRIC.md` and the course MCP give students
these commands with the lab's own folder in them.

The lab goes to the folder that it has in your private repository. `llmgrader_config.xml` has to list
the unit, and to have `<portal>` and `<course_id>`. The same command publishes
[a unit without labs](./local.md).

The public repository is the one that `<code repo="..." root="...">` names in
[`llmgrader_mcp_config.xml`](../mcp/sources.md). Without one, add
`--public ../mycourse`.

Publish again after you change the question, the rubric or the solution. **A file
that the lab no longer gives to students stays there,** and `llmgrader_work start` still copies it to them. Publishing
warns you about each one, and it is yours to delete.

The command stops, and writes nothing, if a check fails on your own solution or if a line of
the solution would be published. The whole list is in
[What publishing writes, and when it stops](./labformat.md#what-publishing-writes-and-when-it-stops).
