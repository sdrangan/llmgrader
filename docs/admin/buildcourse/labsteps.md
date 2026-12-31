---
title: Build a Lab in Steps
parent: Developing Your Course
nav_order: 4.6
has_children: false
---

# Build a Lab in Steps

In a lab in steps, students do a small piece at a time. They write a piece, run the lab up to there, see if it is right, and go on. This page builds one
from your own solution. Read [Writing a Lab](./labs.md) first: it says what a lab is and how it is graded.

**Use steps when**

- a lab has several parts, and a mistake in the first spoils the rest, or
- a step is slow, or uses hardware.

For a short lab, one program is simpler. The same is true if students are to design the program themselves, or work in a notebook.

The example estimates a density from 1000 points. The finished lab is
[`kde_steps`](https://github.com/sdrangan/llmgrader/tree/main/example_repo/labs/kde_steps). The files and outputs below are from it, and the prompts are examples.

## Step 1. Give the agent your solution

Start with code that works, even one long script, and the plots that it makes. Open your private solutions repository with the agent, and ask:

> **You:** Make a lab in steps from labs/kde_steps/soln/kde.py. Students draw points from two clusters, estimate their density with three kernel widths,
> and find the best width.
>
> **Claude:** I ran it, and looked at the three plots. I suggest three parts, with a question for each: Points, Density and Best width. Before I write
> anything, here are the steps.

## Step 2. Divide it into steps

This is the part that needs you. The agent proposes a table like this one, and writes nothing until you agree:

| The student | The lab runs | The check looks at |
|---|---|---|
| Completes `draw()` | `draw` | The number of points, and the size and shape of the clusters |
| Completes `plot()` | `plot_points` | Nothing: the student looks at the plot |
| Completes `kde()` and `fit()` | `fit` | Whether each density adds up to 1, and the kernel's width |
| Completes the plot of the density | `plot_density` | Nothing |
| Completes `score()` | `score` | Whether the best width is the one with the top score |
| Nothing: this plot is given | `plot_width` | Nothing |
| Explains that plot in the README | | Nothing |

- **One step is one thing that a student can finish and look at.** If they couldn't tell whether it is right, it is too small. If it could be wrong in
  three ways, it is too big.
- **Put a check before anything builds on a result.** Here, wrong points would make every later plot wrong.
- **Decide what is worth writing.** Leave students the ideas of the lab. Give them the rest, such as reading a file, or the axes of a plot.
- **A check waits for the whole method before it.** If a method has two `TODO`s and only the first is written, nothing is checked yet. That is fine for a few
  lines. If students should see that the first is right before they go on, make it two methods.
- **Name what is passed on.** The next step uses `Xtr`, so the question and the starting file have to use that name too.

> **You:** Give them the last plot. I want them to think about the width, and not about matplotlib.

**From here on, the agent writes the files.** Each step shows what to ask, and an example of what you get. You could write any of it yourself, and
**By hand** says where to read how.

## Step 3. Have it write the students' files

> **You:** The steps look good. Write the classes from my solution, and mark what students fill in. Give them the random seed and the last plot. In
> draw(), remind them to pick a cluster for each point first, but not how.

The agent splits your script into `points.py`, `density.py` and `width.py`, runs them, and compares the plots with yours. Then it shows you **what a
student will get**:

```python
    def draw(self):
        """Draw the points, and split them into halves"""
        rng = np.random.default_rng(self.seed)
        # TODO:  Set the covariances of the two clusters: cov[k] is the covariance of cluster k
        # cov = ...

        # TODO:  Draw self.n points. First pick a cluster for each point.
        #   Then set self.Xtr and self.Xts to the first and the second half. Each row is a point
        self.Xtr = ...
        self.Xts = ...
```

There is only one copy to maintain. Your solution has markers around the parts that students write, and [publishing](#step-8-have-it-test-the-grading-and-publish) takes
those parts out.

**What you check:** read each `TODO` as a student. Does it say what to compute and which names to use, and no more than you want about how?

> **You:** They won't know which way round the rows go. Say in the TODO that each row is a point.

**For a student in a debugger:** if the last line of a method is one that students write, end the method with a `return`. Then they have a line to stop at, after theirs has run.

**By hand:** [What students write](./labformat.md#what-students-write), and [Marking a solution](./labformat.md#marking-a-solution).

## Step 4. Have it write the checks

Tell it what goes wrong. You have seen students do this lab, and the agent hasn't:

> **You:** Write the checks. In part 1, students often forget the correlation of the left cluster. In part 2, they mix up the variance and the standard
> deviation of the kernel. Try the checks on my solution with many seeds, so that a right answer never fails.

It writes `checks.py`. This is the check for the first mistake:

```python
r = np.corrcoef(left.T)[0, 1]
c.that("cluster-shape", r > 0.5,
       f"the left cluster should be tilted. Its x and y have a correlation of {r:.2f}, and about 0.7 is expected",
       ok="the left cluster is tilted")
```

You don't have to read the code. Ask for the messages instead:

> **You:** Make those two mistakes in turn, and show me what a student sees.

| Check | What a student sees |
|---|---|
| `cluster-shape` | the left cluster should be tilted. Its x and y have a correlation of 0.03, and about 0.7 is expected |
| `width-is-std` | a kernel with a standard deviation of 0.25 adds 0.06 to the variance of x. Yours adds 0.24 |

**What you check:** would the message help a student who is stuck, without giving the answer? They can read `checks.py` too.

**By hand:** [The checks](./labformat.md#the-checks).

## Step 5. Have it put the steps in order

> **You:** Now write the build file, with an instruction before each thing that students do, and a grade after each part. Show me the list that they'll see.

```
$ python lab_build.py --list
  YOU   write_draw          Complete the TODOs in draw(), in points.py
  runs  draw                Draw the points, and split them into halves
  runs  points_check        Look at the points
  YOU   write_plot          Complete plot(), in points.py. Then look at results/scatter.png
  runs  plot_points         Plot the training points
  paid  grade_points        Have the portal grade Points. Paid, and only with --grade grade_points
  ...
```

The list comes from `lab_build.py`, which has a line for each step:

```python
lab.add(InstructionStep("write_draw", "Complete the TODOs in draw(), in points.py"))
lab.add(FunctionStep("draw", points.draw))
lab.add(FunctionStep("points_check", checks.points_check))
```

`draw` is there twice, because the student writes it and then the lab runs it. An instruction counts as done when the steps after it pass, up to the next
instruction. If a student stops before the check, `Next` names the check.

**What you check:** read only the `YOU` lines. Could a student do the lab from them and the question?

> **You:** They also have to explain the last plot in the README. Add that before the last grade.

**By hand:** [The build file](./labformat.md#the-build-file).

## Step 6. Have it write the questions and the rubric

> **You:** Write the three questions, worth 3, 4 and 3 points. In each, 2 points are for the method. Any library is fine. Show me the rubric before you write it.

It proposes the rubric in a table:

| Question | Points | Earned for | Judged from |
|---|---|---|---|
| Points | 2 | Drawing from the two clusters given | `points.py` |
| | 1 | A plot with a tilted and a round cluster | `scatter.png` |
| Density | 2 | A Gaussian kernel with the right width | `density.py` |
| | 2 | Three labeled plots, from spiky to one wide blob | `kde.png` |
| Best width | 2 | Scoring on points that were not used in the fit | `width.py` |
| | 1 | Saying what goes wrong at small and large widths | `README.md` |

After you agree, it writes the unit, `kde_steps.xml`, and validates it.

If one mark for the whole lab suits you better, ask for one question with three parts. The steps stay the same: see
[One question with several parts](./labformat.md#one-question-with-several-parts).

**What you check:** is each item judged from the right file? No item should give points just because a check passed. The results come from the student's
computer, so they are evidence and not proof.

**By hand:** [The files students submit](./labformat.md#the-files-students-submit), and
[Pointing to files in the rubric](./labformat.md#pointing-to-files-in-the-rubric).

## Step 7. Have it try the lab as a student

> **You:** Try the lab on my solution and on the starting files. Then forget the correlation in draw(), as a student would, and show me what they see.

```
[ran]   draw: no error
[FIX]   points_check
    [ok]  n-points: 500 points in each half
    [ok]  cluster-sizes: 61% of the points are in the left cluster
    [FIX] cluster-shape: the left cluster should be tilted. Its x and y have a correlation of 0.03, and about 0.7 is expected

Next:   write_draw
        Complete the TODOs in draw(), in points.py
```

**What you check:** do the first part yourself, from the starting files. It is the best way to find an unclear `TODO`. To have the agent try the students' own
commands too, see [Trying the students' commands](./labs.md#trying-the-students-commands).

**By hand:** `llmgrader_publish_lab labs/kde_steps --run-checks` tries the solution and the starting files, and writes nothing. For a mistake, copy `soln/*.py`, `checks.py` and
`lab_build.py` into an empty folder, change a line, and run `python lab_build.py`.

## Step 8. Have it test the grading, and publish

> **You:** Write three example submissions: a right one, one with wrong points, and one with only part 1 done. Say what each should score, and how many
> calls it takes to grade them.

**It asks before any grading that costs money.** When the scores are right:

> **You:** Publish the lab to the course repo.

It lists what will be public and what stays private, and waits for your yes. Committing and pushing are yours. Then
[upload the course](./upload.md), and send students to [Do a Lab in Steps](../../student/labsteps.md).

**By hand:** [Testing the lab](./labs.md#testing-the-lab), and [Publishing the lab](./labs.md#publishing-the-lab).

## Slow steps, and hardware

> **You:** The capture takes two minutes and needs the radio. Don't repeat it unless its settings change, and tell students clearly if the radio isn't
> connected.

```python
lab.add(InstructionStep("connect", "Connect the radio, and set its gain in radio.json"))
lab.add(FunctionStep("capture", radio.capture, needs=["radio.json"], files=["capture.npz"]))
lab.add(FunctionStep("read_capture", radio.read_capture))
```

The capture is kept in a file, so students can work on the rest without the radio. It runs again if `radio.json` or its own code changes. See
[The build file](./labformat.md#the-build-file).

## Converting a lab that you have

> **You:** Turn labs/filter into a lab in steps. Keep its numbers, names and rubric, and show me that the plots are the same before and after.

The code moves into methods, and the checks into steps between them. The rubric changes only where it names a file.
