---
title: Do a Lab in Steps
parent: Student Guide
nav_order: 6.1
has_children: false
---

# Do a Lab in Steps

Some labs are divided into small steps. You do one, run the lab up to there, see if it is right, and go on. You can tell such a lab by its file
`lab_build.py`.

Most of it works as in [Do a Lab](./lab.md), so read that page first. This page does the same example, density estimation, in steps. Again, we walk
through it with an agent, and **Manually** says how to do each step without one.

## Step 1. Open your work repo with an agent

As for [any lab](./lab.md#step-1-open-your-work-repo-with-an-agent): in VS Code with your agent, or in a Claude Code session.

## Step 2. Start the lab

> **You:** I want to start the density estimation lab. What do I do?
>
> **Claude:** I copied the lab into `labs/kde_steps` in your work repo. It has three parts, and each has its own file for you to fill in:
>
> 1. **Points,** in `points.py`: draw 1000 points from two clusters, and plot them.
> 2. **Density,** in `density.py`: estimate the density with three kernel widths, and plot each.
> 3. **Best width,** in `width.py`: find the width that fits new points best.
>
> We go a step at a time. First you complete `draw()`, in `points.py`. Then the lab runs it, and checks your points. Shall I show you `draw()`?

**Manually:** copy the lab as in [Do a Lab](./lab.md#step-2-start-the-lab). When a lab is written in steps, there is generally a **build program**, in this
case `lab_build.py`. It runs the lab one step at a time. Go to the lab's folder, and list the steps:

```
$ llmgrader_work start ../mycourse/labs/kde_steps
$ cd labs/kde_steps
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

| In the list | Who does it |
|---|---|
| `YOU` | You. It says what to write or do |
| `runs` | The lab, when you run `lab_build.py`. Many of these run the code that you wrote |
| `paid` | The portal grades a part, only when you ask |

Never change `lab_build.py` or `checks.py`. They are your instructor's.

## Step 3. Do the first step

A step can involve writing code, running a simulation, taking a measurement, or any other small piece of the lab. In this example, the first one is
to edit a method of a class, `draw` in `points.py`:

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

**You write `draw`, and the lab runs it,** in the next step of the list.

This lab uses a class to hold the variables between steps. What a later step needs goes in `self`, such as `self.Xtr`. Other variables, such as `cov`, are
gone when the method ends. Other labs can be set up differently.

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
$ python lab_build.py --through points_check
[ran]   draw: no error
[FIX]   points_check
    [ok]  n-points: 500 points in each half
    [ok]  cluster-sizes: 61% of the points are in the left cluster
    [FIX] cluster-shape: the left cluster should be tilted. Its x and y have a correlation of 0.03, and about 0.7 is expected

Next:   write_draw
        Complete the TODOs in draw(), in points.py
```

**`Next` is what you have to do now.** Here it is still `draw()`, since its check failed. When the check passes, it goes on to the plot. If you stop before the check, with
`--through draw`, it names the check.

| Mark | What it means |
|---|---|
| `[ran]` | Your step ran without an error. That doesn't say that it is right: look at what it made, and run the check after it |
| `[ok]` | A check passed |
| `[FIX]` | Something is wrong, and it says what |
| `[TODO]` | You have not written it yet |
| `[wait]` | It uses something from a step that you have to fix first |
| `[saved]` | A slow step that did not run again, because nothing changed. Add `--redo` and its name to run it anyway |
| `[skip]` | A paid grade, which you did not ask for |
| `[note]` | Something to do that the lab can't check for you, such as an explanation in the README |

Then run it again. Checks are free.

## Step 5. Look at what you made

> **You:** I fixed it, and wrote the plot. Run it, and show me the first few points and the plot.
>
> **Claude:** All three checks pass. *(shows three rows of `Xtr`, and `results/scatter.png`)* The left cluster now rises to the right.

A check doesn't look at your plot, so do that yourself, before you have it graded.

**Manually:** plots are in `results/`. To look at a variable, in Python or in a notebook in the lab's folder:

```python
from llmgrader_lab.steps import load
load("draw")["Xtr"][:3]
```

### Stop inside your code

To see what a line does, run the lab in VS Code's debugger. You need the extension **Python**, from Microsoft.

1. **Open the work repo's own folder,** and not a folder above it. `llmgrader_work start` has put the settings there, in `.vscode/launch.json`.
2. **Choose the Python that you use for the course:** press `Ctrl+Shift+P` (`Cmd+Shift+P` on a Mac), and run **Python: Select Interpreter**. If `../.venv` isn't in the list, choose
   **Enter interpreter path**, and give `../.venv/Scripts/python.exe` on Windows, or `../.venv/bin/python` on a Mac or Linux.
3. **Open your file,** such as `points.py`, and click left of a line number. A red dot appears: a breakpoint.
4. **Press F5,** choose **Lab: run up to a step** if you are asked, and type the step, such as `draw`.

It stops at your breakpoint, and shows the variables. `F10` runs one line. It also stops at an error in your code, but not at a check that fails: that is
printed, as always.

**The last line of a method:** a step past it leaves the method, and its variables are gone. To see what the last line did, add a `return` under it, and put the breakpoint there.

In another debugger, run `lab_build.py --through draw --debug`.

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

Do the next part in the same way: follow `Next`, and then have the part graded. **Work on one part leaves the others as they are:** after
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
