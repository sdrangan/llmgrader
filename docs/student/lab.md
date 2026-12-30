---
title: Do a Lab
parent: Student Guide
nav_order: 6
has_children: false
---

# Do a Lab

A **lab** is work that you do on your own computer, and not in the portal's answer box. You
write code, run it, and save plots and results in a folder. Then the grader reads that folder.

**The lab's `RUBRIC.md` says where the files are read from:**

| It says | Where to work |
|---|---|
| Choose the folder, or a zip | In [your own private repo](./repo.md), as for the questions. The grader gets the files from your computer, so leave out the steps that push |
| Paste the link to a **private** folder on GitHub | In your own private repo. The portal needs [a token](./private.md) |
| Paste the link to the folder on GitHub, and nothing else | In a separate **public** repo, only for such labs. Keep your answers and grades out of it |

This page follows a lab of the last kind, since it has the most steps.

**With an agent,** say "start lab 1", "check it" and "grade it". It runs the commands on this page. See
[Do a Unit with an Agent](./claude.md).

<img src="../images/labs/lab_flow.svg" alt="Write code from the starting files, run llmgrader_work check, fix and repeat, then copy_results to keep a run. Push it to your public GitHub repository, paste the link into the portal and press Grade. Read the feedback, improve your work and push again" width="100%">

This page follows part 1 of a small lab on density estimation. Yours will have other files,
and the steps are the same.

## What you need

Do [Set Up Your Repository](./repo.md) first. For the lab on this page, also make a **public** repository, such as `mycourse-labs`, and clone it
beside the others.

Your folders look like this:

```
courses/
  mycourse/            the class repo: read it, don't change it
  mycourse-work/       yours, private: answers and grades
  mycourse-labs/       yours, public: only for labs that need it
```

{: .warning }
**Everything in a public repository can be seen by anyone.** Keep API keys and
passwords out of it, and follow your course's rules on sharing work.

## 1. Start the lab

Get the newest course material, then run `start` in **your own** repository:

```bash
cd mycourse
git pull
cd ../mycourse-labs
llmgrader_work start ../mycourse/labs/kde
```

This makes `labs/kde`, with the lab's starting files, `RUBRIC.md`, which says what earns points,
and `questions.html`, which has the questions.

It also adds a skill for AI agents to your repository, in `.claude/skills/`. With it, you can
[ask yours for help, or to have the lab graded](./local.md#ask-your-ai-agent).

If the instructor updates the lab, run the same commands again. They refresh the rubric and
the checks, and **never overwrite your work**.

## 2. Do the work

Open the lab on the portal. The question says what to do, which files to submit, and where
each has to be:

<img src="../images/labs/question.png" alt="The Points question: draw 1000 points from two Gaussian clusters. Below it, the files to submit, lab.py and results_final/scatter.png, and the checks" width="620" style="border: 1px solid #d0d7de;">

Then fill in the parts marked `TODO` in the starting file:

```python
# TODO:  Set the means and covariances of the two clusters.
#   mu[k] is the mean of cluster k, and cov[k] is its covariance
prob = np.array([0.6, 0.4])
mu = np.array([[-1.5, 0], [1.5, 1]])
# cov = ...
```

- **Names must match exactly, capitals included.** `Plots/scatter.png` is not
  `plots/scatter.png`.
- **Keep the names of the variables** that the question gives. The checks look for them.
- **Save your plots as image files.** If you use a notebook, the portal reads its
  code and text, and not its saved outputs.

**Get an estimate first, if you like.** Ask your own AI assistant to read
`RUBRIC.md` and your files, and to say what would lose points. It costs you nothing
on the portal. It is an estimate, and only the portal's score counts. In some labs, `RUBRIC.md` has only
the points, because the instructor shows the rubric with a grade.

## 3. Check your code

Many labs have checks that run your code and tell you early what is wrong. If the question
lists none, go on to step 4. Run them as often as you like:

```bash
llmgrader_work check labs/kde points
```

```
1. Points
  [ok]  lab.py ran in 2.9 s
  [ok]  results/scatter.png
  [ok]  n-points: Xtr has 500 points
  [ok]  cluster-sizes: About 60% of the points are in the left cluster
  [FIX] cluster-shape: the left cluster should be tilted. Its x and y have a
        correlation of 0.02, and about 0.7 is expected
```

A line that starts with `[FIX]` says what is wrong. Here the student left the 0.4 out of a
covariance. Fix it, and run the command again.

- **You don't have to write part 2 first.** If your code stops there, part 1 is checked with
  what it had done by then.
- Name a question by its name or number. Without one, the command checks all of them.

### What the checks can't tell you

**The checks measure your numbers. The grader reads your code, looks at your plots, and
gives the points.** So:

- **Passing every check is not a full score.** Most checks don't look at your plots, so a
  wrong or an empty one can pass them all. Open each plot yourself before you submit it.
- **They don't read your explanations,** or how you got a result.
- **A failed check takes no points by itself.** You can submit a run with failed checks, for
  partial credit or for the feedback.

### A lab in steps

Some labs have a `lab_build.py`. It runs your code one step at a time, and you don't change it. You write the methods that
the starting files list. In the lab's folder:

```bash
python lab_build.py --list
python lab_build.py --through points_check
```

The first lists the steps. The second runs them in order and stops after `points_check`, so you can do a lab bit by bit:

```
[ok]    draw: no error
[FIX]   points_check
    [ok]  n-points: 500 points in each half
    [FIX] cluster-shape: the left cluster should be tilted. ...
```

| Mark | What it means |
|---|---|
| `[ok]` | It ran without an error. Only a check says more than that |
| `[FIX]` | Something is wrong, and it says what |
| `[TODO]` | You have not written it yet |
| `[wait]` | It uses something from a step that you have to fix first |
| `[saved]` | A slow step that did not run again, because nothing changed. `--redo` with its name runs it anyway |
| `[skip]` | A paid grade, which you did not ask for |

- **`python lab_build.py` runs everything,** and `--keep-going` also runs what uses a failed result.
- **To look at what a step made,** in a notebook or in Python: `from llmgrader_lab.steps import load`, and then
  `load("draw")["Xtr"]`.
- **In a debugger,** run `lab_build.py` with `--debug`. It then stops at an error in your code.
- **To have a part graded,** use the name of its grade step, such as `python lab_build.py --grade grade_points`. It runs
  `check`, `copy_results` and `grade` for you, and asks before you pay. If the lab is graded from GitHub, commit and push first, as in step 4.

It needs `llmgrader-lab` 0.9 or later. `llmgrader_work check` works here as in any other lab.

## 4. Keep a run, and push it

Your code writes to `results/`, which is yours to play with. **`results_final/` is what you
submit.** When you want to keep a run, copy it, and then commit and push:

```bash
llmgrader_work copy_results labs/kde points
git add labs/kde
git commit -m "KDE part 1"
git push
llmgrader_work grade labs/kde points --dry-run
```

The last command is free. It makes sure that everything is there, committed, pushed and public:

```
Points
  [ok]  lab.py
  [ok]  results_final/scatter.png
  [ok]  results_final is up to date, with 3 of 3 checks passed
  [ok]  Everything is committed
  [ok]  Everything is pushed
  [ok]  The repository is public
  [ok]  The link that is sent: https://github.com/you/mycourse-labs/tree/main/labs/kde
```

**After any change to your code, run `check` and `copy_results` again.** The portal can tell
that the results are from older code, and says so before it grades.

In a lab without checks, skip `copy_results`.

## 5. Have it graded

```bash
llmgrader_work grade labs/kde points
```

This asks first, since each grade is paid with your API key. Then it prints the feedback. When all of the
questions are graded, `llmgrader_work copy_grades labs/kde` keeps the grades, and `llmgrader_work submit labs/kde` makes the zip for Gradescope. In a public repo, don't
commit `grades_final/`: it has your grades and feedback. See
[Do a Unit by Hand](./local.md#have-it-graded) for the key and the options.

**You can use the portal's page instead:**

1. Open the lab on the portal, and paste the link into the answer box.
2. Press **Grade**. If a file is missing, the portal tells you which before it
   grades anything.
3. Read the feedback. In this example, part 2 passed every check, and the grader saw
   that the three plots are the same:

   <img src="../images/labs/feedback.png" alt="Partial, 2 of 4. The code is right, 2 of 2. The plots get 0 of 2, because every panel plots density[1]. Your own run of the lab's checks passed 3 of 3" width="100%" style="border: 1px solid #d0d7de;">

4. Improve your work, run steps 3 and 4 again, and press **Grade** again. The link stays the
   same: the portal reads your latest commit each time.
5. **Go on to the next part,** with the same link. See [A lab in parts](#a-lab-in-parts).
6. If the lab is due on Gradescope, submit it from the
   [dashboard](./dashboard.md) like any other question.

## A lab in parts

There are two kinds. In both, you give the same link every time, and you can get feedback on
part 1 before you start part 2.

| On the portal | How to submit |
|---|---|
| **Each part is a question of its own,** as in the lab above | Open each question, paste the link, and press Grade |
| **The lab is one question,** and its **Part** menu lists the parts | Paste the link once. Choose one part for early feedback, and **All** for the final grade |

In a lab that is one question:

- **Grade with Part = All when you finish.** That is the score for the whole lab. A grade of
  one part is only for that part.
- **Files that only later parts need can wait.** If you grade part 1, the portal doesn't ask
  for part 2's plots. With All, it asks for every file.
- **`check labs/kde --part 1` shows part 1's checks only.** Your code still runs once from start to finish, and
  `copy_results` still copies the whole run, since one results file covers every part. Without
  `--part`, `check` shows all of the checks, part by part.

## Without the tool

The tool saves time, and you don't have to use it. Copy the lab's folder from the
course repository into yours, do the work, and push. On GitHub, open your lab's
folder, and copy the address from your browser.

## If something goes wrong

| What you see | What to do |
|---|---|
| `llmgrader_work` is not recognized, or not found | Run `python -m llmgrader_lab` in its place, such as `python -m llmgrader_lab check labs/kde` |
| `has no responses.xml` | Give the lab's own folder, such as `../mycourse/labs/kde`, and run `git pull` in the course repository |
| `This is the course repository` | Go to your own repository, and run the command again |
| `is private, or does not exist` | If the lab takes private repositories, choose **Private GitHub** and [save a token](./private.md). Otherwise, on GitHub, open your repository's **Settings**, and make it public under **Danger Zone** |
| `GitHub tells capitals apart` | Run the `git mv` command that it shows, then commit and push |
| `skipped by .gitignore` | Add the file with `git add -f` |
| `changed since the last run`, or `out of date` | Run `check` and `copy_results` again, then commit and push |
| `cannot be read (KeyError('function'))` | Your tool is too old for a lab in steps. Run `python -m pip install --upgrade llmgrader-lab` |
| `No module named 'llmgrader_lab.steps'` | The same |
| `No module named` something else | The code ran with the Python that has `llmgrader-lab`. Install the package there, or activate your course's environment |
| `GitHub has commits that you do not` | Run `git pull`, then `git push` |
