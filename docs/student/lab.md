---
title: Do a Lab
parent: Student Guide
nav_order: 6
has_children: false
---

# Do a Lab

A **lab** is work that you do in files: you write code, run it, and save plots. You do it in your **work repo**, the private repository
with your answers. The lab itself comes from the **course repo**, which you only read.

We first walk through how to do a lab with an agent. The agent is there mainly to handle the mechanics: getting the files, running the
checks, having your work graded, and making the file to hand in. It can also give technical guidance. Under each step, **Manually** says how
to do the same without one.

The example is a small lab on density estimation, with three questions: *Points*, *Density* and *Best width*. Your labs will have other
files, and the steps are the same. What the agent says is shortened here, and yours will say it differently.

{: .note }
**If your lab has a file `lab_build.py`,** it runs in steps. Read [Do a Lab in Steps](./labsteps.md) instead.

## Step 1. Open your work repo with an agent

If you don't have a work repo yet, [set up your repositories](./repo.md) first. Then open it in one of these:

- **VS Code,** with the folder of your work repo open, and an agent in it: Claude Code, GitHub Copilot or Codex. See [Which agent?](./claude.md#which-agent)
- **A Claude Code session** with your work repo: on your computer in the Claude desktop app, or in the cloud at
  [claude.ai/code](https://claude.ai/code). See [Do a Unit with an Agent](./claude.md#before-you-start).

**Manually:** you can use any editor and a terminal. We still suggest VS Code, which has both.

## Step 2. Start the lab

Most labs involve writing or editing files. What exactly depends on the lab: you may write something from scratch, or fill in an outline. To
find out what you need to do, start by asking the agent. In VS Code, ask in the agent's chat window:

> **You:** I want to start the density estimation lab. What do I do?
>
> **Claude:** I copied the lab into `labs/kde` in your work repo. You'll estimate the density of a set of points, in three parts:
>
> 1. **Points:** draw 1000 points from two clusters, and plot them.
> 2. **Density:** estimate the density with three kernel widths, and plot each.
> 3. **Best width:** find the width that fits new points best.
>
> All of your code goes in `lab.py`. It has an outline, with a `TODO` at each place that you fill in. Shall we begin with the points?

**Manually:** get the newest version of the course repo. Then go to the top of your work repo, and copy the lab into it:

```bash
cd mycourse
git pull
cd ../mycourse-work
llmgrader_work start ../mycourse/labs/kde
```

Without an agent, you also have to find out from somewhere else what to do. Generally, your instructor provides instructions to follow, such as a page on the
course website. In `labs/kde`, `questions.html` has the questions, and `RUBRIC.md` says what earns points.

If the instructor changes the lab, do this step again. It adds what is new, and **never overwrites your work**.

## Step 3. Write a part

**In an editor,** such as VS Code, open `labs/kde/lab.py`, and start at the first `TODO`:

```python
# TODO:  Set the means and covariances of the two clusters.
#   mu[k] is the mean of cluster k, and cov[k] is its covariance
prob = np.array([0.6, 0.4])
mu = np.array([[-1.5, 0], [1.5, 1]])
# cov = ...
```

**In a Claude Code session,** ask the agent to show you the part, and describe how you would like to change it. It makes the changes for you:

> **You:** Show me the first TODO.
>
> **Claude:** *(shows the lines above)* You need one covariance matrix for each cluster. The question gives both.
>
> **You:** Make cov an array with the two matrices from the question, the left cluster first.
>
> **Claude:** Done. Next, you draw the points. How would you pick which cluster each one comes from?

- **Keep the names of the variables and files** that the question gives. The checks look for them, capitals included.
- **Save your plots as image files.** If you use a notebook, the grader reads its code and text, and not its saved outputs.

{: .note }
**How the agent helps depends on the lab.** Along with the lab, your instructor can give the agent guidelines, such as what to let you try
first. So it may help differently from one lab to another. If you are stuck, say so, and it will help you. Follow your course's rules on using AI.

## Step 4. Check it

Many labs have checks, which run your code and tell you early what is wrong:

> **You:** Check part 1.
>
> **Claude:** It runs, and two checks pass. One doesn't: the left cluster should be tilted, and yours isn't. Look at the first matrix in `cov` again.

**Manually:**

```
$ llmgrader_work check labs/kde points

1. Points
  [ok]  lab.py ran in 2.9 s
  [ok]  results/scatter.png
  [ok]  n-points: Xtr has 500 points
  [ok]  cluster-sizes: About 60% of the points are in the left cluster
  [FIX] cluster-shape: the left cluster should be tilted. Its x and y have a
        correlation of 0.02, and about 0.7 is expected
```

- **Checks are free,** so run them often. You don't have to write part 2 first.
- **Look at your plots yourself,** in `labs/kde/results/`. Most checks don't, so a wrong or an empty plot can pass them all.
- **A check gives and takes no points.** You can hand in work that fails one, for partial credit.

## Step 5. Have it graded

> **You:** I fixed it. Grade part 1.
>
> **Claude:** The checks pass now. I kept this run as the one to submit, and had it graded: 3 of 3 points.

The course portal does the grading, and each grade is paid for with [your API key](./openai.md). The agent grades only when you ask.

Go on to the other parts in the same way. Passing the checks is not a full score, since the grader reads your code, looks at your plots, and reads
what you wrote:

> **Claude:** Density got 2 of 4 points. The code is right, but the grader says that all three plots show the same density. Look at the line in your
> loop that draws the plot.

Fix it, check it, and have it graded again.

**Manually:** your code writes to `results/`, which is yours to play with. `copy_results` puts your last run in `results_final/`, which is what the
grader reads. Then `grade` asks before you pay, and prints the feedback:

```bash
llmgrader_work copy_results labs/kde points
llmgrader_work grade labs/kde points
```

After any change to your code, run `check` and `copy_results` again. The grader can tell that results are from older code. In a lab without checks,
skip `copy_results`.

## Step 6. Hand it in

> **You:** Keep these grades, and make the submission.
>
> **Claude:** The file is `labs/kde/grades_final/submission.zip`. Nothing is handed in until you upload it to Gradescope.

Then [upload the file](./dashboard.md#upload-the-file) yourself.

**Manually:**

```bash
llmgrader_work copy_grades labs/kde
llmgrader_work submit labs/kde
```

## Other kinds of labs

| If | Then |
|---|---|
| The lab has a file `lab_build.py` | See [Do a Lab in Steps](./labsteps.md) |
| `RUBRIC.md` asks for a link to GitHub, and does not take a folder | See [A Lab Graded from GitHub](./labgithub.md) |
| You want to submit on the portal's page | Do steps 1 to 4 and `copy_results`, and then [choose the folder there](./files.md) |
| The lab is one question with several parts | Add `--part 1` to `check` and `grade` to look at one part early. Grade it without `--part` at the end: only that is the score of the whole lab |

## If something goes wrong

With an agent, tell it what you see. Otherwise:

| What you see | What to do |
|---|---|
| `llmgrader_work` is not recognized, or not found | [Activate your environment](./repo.md#3-set-up-python). Or run `python -m llmgrader_lab` in its place, such as `python -m llmgrader_lab check labs/kde` |
| `has no responses.xml` | Give the lab's own folder, such as `../mycourse/labs/kde`, and run `git pull` in the course repo |
| `This is the course repository` | Go to your work repo, and run the command again |
| `changed since the last run`, or `out of date` | Run `check` and `copy_results` again |
| `No module named` something | The code ran with the Python that has `llmgrader-lab`. [Activate your environment](./repo.md#3-set-up-python), and install the package there |
| `cannot be read (KeyError('function'))` | Your tool is too old for a lab in steps. Run `python -m pip install --upgrade llmgrader-lab` |
