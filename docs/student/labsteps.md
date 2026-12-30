---
title: Do a Lab in Steps
parent: Student Guide
nav_order: 6.1
has_children: false
---

# Do a Lab in Steps

Some labs are divided into small steps. You write one, run the lab up to there, see if it is right, and go on. You can tell such a lab by its file
`lab_build.py`.

Most of it works as in [Do a Lab](./lab.md), so read that page first. This page does the same example, density estimation, in steps. Again, we walk
through it with an agent, and **Manually** says how to do each step without one.

## Step 1. Open your work repo with an agent

As for [any lab](./lab.md#step-1-open-your-work-repo-with-an-agent): in VS Code, or in a Claude Code session.

## Step 2. Start the lab

> **You:** I want to start the density estimation lab. What do I do?
>
> **Claude:** I copied the lab into `labs/kde_steps` in your work repo. It has three parts, and each has its own file for you to fill in:
>
> 1. **Points,** in `points.py`: draw 1000 points from two clusters, and plot them.
> 2. **Density,** in `density.py`: estimate the density with three kernel widths, and plot each.
> 3. **Best width,** in `width.py`: find the width that fits new points best.
>
> We run it a step at a time. The first step is `draw`, and `points_check` then looks at your points. Shall I show you `draw`?

**Manually:** copy the lab as in [Do a Lab](./lab.md#step-2-start-the-lab). Then go to its folder, and list the steps:

```
$ llmgrader_work start ../mycourse/labs/kde_steps
$ cd labs/kde_steps
$ python lab_build.py --list
  draw           Draw the points, and split them into halves
  points_check   Look at the points
  plot_points    Plot the training points
  grade_points   Have the portal grade Points. Paid, and only with --grade grade_points
  fit            Fit a KDE with each width
  ...
```

Never change `lab_build.py` or `checks.py`. They are your instructor's.

## Step 3. Write a step

Each step is a method of a class. This is `draw`, in `points.py`:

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

**What a step makes goes in `self`,** such as `self.Xtr`, so that later steps can use it. Other variables, such as `cov`, are gone when the method ends.

As in any lab, write it in your editor, or describe to the agent what you want:

> **You:** Show me draw, and put in the covariances from the question.
>
> **Claude:** Done. Now you draw the points. How would you pick which cluster each one comes from?

## Step 4. Run up to the check

> **You:** I wrote the rest. Is it right?
>
> **Claude:** I ran it through `points_check`. You have the right number of points, but the left cluster should be tilted, and yours isn't: its
> correlation is 0.03, and about 0.7 is expected. Look at the first matrix in `cov` again.

**Manually:**

```
$ python lab_build.py --through plot_points
[ok]    draw: no error
[FIX]   points_check
    [ok]  n-points: 500 points in each half
    [ok]  cluster-sizes: 61% of the points are in the left cluster
    [FIX] cluster-shape: the left cluster should be tilted. Its x and y have a correlation of 0.03, and about 0.7 is expected
[wait]  plot_points: uses Xtr, so fix points_check first
```

| Mark | What it means |
|---|---|
| `[ok]` | It ran without an error. Only a check says that a result looks right |
| `[FIX]` | Something is wrong, and it says what |
| `[TODO]` | You have not written it yet |
| `[wait]` | It uses something from a step that you have to fix first |
| `[saved]` | A slow step that did not run again, because nothing changed. Add `--redo` and its name to run it anyway |
| `[skip]` | A paid grade, which you did not ask for |

**Fix the first `[FIX]` or `[TODO]`,** and run it again. Checks are free.

## Step 5. Look at what you made

> **You:** Fixed. Show me the first few points, and the plot.
>
> **Claude:** All three checks pass. *(shows three rows of `Xtr`, and `results/scatter.png`)* The left cluster now rises to the right.

A check doesn't look at your plot, so do that yourself, before you have it graded.

**Manually:** plots are in `results/`. To look at a variable, in Python or in a notebook in the lab's folder:

```python
from llmgrader_lab.steps import load
load("draw")["Xtr"][:3]
```

**In a debugger,** run `lab_build.py` with `--debug`. It then stops at an error in your code.

## Step 6. Have a part graded

> **You:** Grade part 1.
>
> **Claude:** 3 of 3 points.

Each grade is paid for with [your API key](./openai.md). You don't have to write part 2 first.

**Manually:** use the name of the part's grade step. This runs the lab's checks, keeps the run as the one to submit, asks before you pay, and prints the feedback:

```bash
python lab_build.py --grade grade_points
```

`llmgrader_work check`, `copy_results` and `grade` also work, as in any lab.

## Step 7. Go on, and hand it in

Do the next part in the same way: `fit`, `density_check`, `plot_density`, and then its grade. **Work on one part leaves the others as they are:** after
a change to `width.py`, the results and the grades of parts 1 and 2 still count. But part 2 uses the points of part 1, so after a change to
`points.py`, check part 2 again too.

`python lab_build.py` runs everything. When all parts are graded, [hand it in](./lab.md#step-6-hand-it-in) like any other lab:

> **You:** Keep these grades, and make the submission.

## If something goes wrong

| What you see | What to do |
|---|---|
| `No module named 'llmgrader_lab.steps'` | Your tool is too old. Run `python -m pip install --upgrade llmgrader-lab` |
| A `SyntaxError`, and no step runs | One of your files is not valid Python, maybe one for another part. Fix the line that it names |
| `[TODO]`, but you wrote the code | It sets another name than the one asked for. Look at the name after `set` |

For anything else, see [Do a Lab](./lab.md#if-something-goes-wrong).
