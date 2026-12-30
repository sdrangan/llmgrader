---
title: Labs and Coding Projects
parent: Overview
nav_order: 4
has_children: false
---

# Labs and Coding Projects

Some work doesn't fit in an answer box, or in one sitting: a program and its plots, a simulation, a data
analysis, a project with a report. In LLM Grader, students do that work **on their own
computer, with their own tools**, and hand in the folder, or a link to it on GitHub. Your
own tests check the numbers while they work. A long lab can run [in steps](#a-lab-with-many-steps),
each building on the last. Then a model reads the code, looks at the
plots, and grades both on your rubric.

<img src="../images/labs/lab_flow.svg" alt="On the student's computer: write code, check it, fix it, and keep a run. The files are handed in, as a folder or a link to GitHub. The portal grades them on the rubric, and the student improves the work and has it graded again. The instructor writes the starting files, the checks and the rubric" width="100%">

{: .warning }
This is new. It has been tried on the example lab below, with test submissions that we
wrote, and not yet in a class.

---

## A worked example

In a lab that comes with LLM Grader, students draw points from two clusters, estimate their
density with a Gaussian kernel, and choose the best kernel width. It has three parts, and a
student gets feedback on each before going on to the next.

### Tests catch wrong numbers at once

A student forgets a correlation, and one cluster has the wrong shape. One command on their
own computer tells them, in seconds and for free:

```
Part 1: Points
  [ok]  n-points: Xtr has 500 points
  [ok]  cluster-sizes: About 60% of the points are in the left cluster
  [FIX] cluster-shape: the left cluster should be tilted. Its x and y have a
        correlation of 0.02, and about 0.7 is expected
```

These are ordinary tests that you write, or your agent does, in a few lines of Python.

### The grader catches what tests can't

In part 2, the density should be spiky for a narrow kernel, smooth for a medium one, and a
single blob for a wide one. Here are the plots of one test submission:

<img src="../images/labs/kde_wrong.png" alt="Three plots labeled width 0.1, 0.25 and 1.5, all showing the same two smooth clusters" width="600">

The code computes all three densities correctly, so **every test passed**. But the plots are
all the same. The grader saw it, and found the line of code to fix:

<img src="../images/labs/feedback.png" alt="The portal's feedback: Partial, 2 of 4. The code computes the KDE correctly, 2 of 2. The plots get 0 of 2, because every panel plots density[1], the width-0.25 density. Your own run of the lab's checks passed 3 of 3" width="100%" style="border: 1px solid #d0d7de;">

### Together, they find what looks right and isn't

In another test submission, a notebook, the plots look right, and get full credit. But in SciPy, `bw_method` is not the width that the question asks for.
The instructor's test flagged the number, and the grader found the reason in the code:

<img src="../images/labs/notebook_graded.png" alt="An excerpt of a student's notebook, lab.ipynb: a loop that calls gaussian_kde with bw_method set to each width, and the three density plots it makes, spiky, smooth and one wide blob. Below it, the grade: Partial, 3 of 4. The code gets 1 of 2, because bw_method is a data-dependent factor and not the kernel's standard deviation. The plots get 2 of 2" width="600">

---

## A lab with many steps

In a real project, each piece builds on the one before. A mistake in the first spoils all the rest, and a student may find out only at the end. So you can divide a lab into steps, with a check
before anything builds on a result.

This is the same lab in steps. The list says what the student does, what the lab runs, and what the portal grades:

```
$ python lab_build.py --list
  YOU   write_draw          Complete the TODOs in draw(), in points.py
  runs  draw                Draw the points, and split them into halves
  runs  points_check        Look at the points
  YOU   write_plot          Complete plot(), in points.py. Then look at results/scatter.png
  runs  plot_points         Plot the training points
  paid  grade_points        Have the portal grade Points. Paid, and only with --grade grade_points
  YOU   write_fit           Complete kde() and fit(), in density.py
  ...
```

Each run goes as far as it can, and ends with what to do next:

```
[ok]    draw: no error
[FIX]   points_check
    [ok]  n-points: 500 points in each half
    [ok]  cluster-sizes: 61% of the points are in the left cluster
    [FIX] cluster-shape: the left cluster should be tilted. Its x and y have a correlation of 0.03, and about 0.7 is expected

Next:   write_draw
        Complete the TODOs in draw(), in points.py
```

- **A step can be any piece of work:** writing a function, running a simulation, connecting a radio, or explaining a plot in words.
- **Slow steps and hardware:** a capture is saved, and repeated only when its settings change. Students can do the rest without the hardware.
- **Feedback on each part:** a student can have the first part graded before starting the second.
- **An agent can follow the same steps** with the student, and [you can say how it should help](./guideai.md).

---

## Why both tests and a grader

An autograder that only runs tests can't tell a good plot from an empty one, a sound method
from a lucky number, or a clear explanation from none. A model that only reads can't be sure
that code runs. Together:

- **Tests** run the code and measure: sizes, sums, shapes, ranges. Students get them as often
  as they like, before anything is graded.
- **The grader** judges the method, the plots and the writing, gives partial credit, and
  explains every point. The rubric is yours, and students can read it as they work.

**Test results are evidence, and not the grade.** They come from the student's computer, so
the grader compares them with the code, and believes the code. When we edited a submission's
results to say that every test had passed, it still got 1 point of 3.

## What it means for your course

- **Students use real tools**: their own editor, Python or another language, Git and
  GitHub. Your tests run their code on that computer, and the portal never does, so there
  is no sandbox to run or pay for.
- **Starting files come from your solution.** Mark the parts that students write, and one
  command makes their version, with a copy of the rubric. It refuses to publish a line of
  the solution.
- **Work can stay private.** You choose what a lab takes: a folder or a zip from the
  student's computer, a private repository, or a public one.
- **Cost.** Grading 14 parts of the example cost $0.22 with GPT-5.6 Terra, or about
  2 cents for each part graded.

## How well it grades

We wrote 11 submissions, some right and most with one known mistake: wrong points, a plot
from old code, a missing file, a wrong method, edited test results. We then wrote down the
score that each should get, in 14 cases. In one run, 12 cases got exactly that score. The other two were one point off: one got credit for half of an
explanation, and one lost a point for a correct plot because its code drew something else.

You can do the same for your lab: write a few wrong submissions, and see what they score
before students see it.

## Try it

- **Instructors:** [Writing a Lab](../admin/buildcourse/labs.md) walks through this example,
  with the files behind it. [Build a Lab in Steps](../admin/buildcourse/labsteps.md) divides it into small steps.
- **Students:** [Do a Lab](../student/lab.md).
