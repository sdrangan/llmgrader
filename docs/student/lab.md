---
title: Doing a Lab
parent: Student Guide
nav_order: 4
has_children: false
---

# Doing a Lab

In a lab you write code and make plots on your own computer, and answer the
question on the portal with **one link**, to a folder in your GitHub repository.
You upload nothing.

## What you need

- **[Git](https://git-scm.com/)** and a [GitHub](https://github.com/) account.
- **A public repository of your own** for your work in the course, such as
  `mycourse-works`. The portal cannot read a private one.
- **A copy of the course repository** next to it. Your instructor gives you its
  address.
- **The lab tool**, which needs Python 3.10 or later. Your course may already have
  installed it with its other packages:

  ```bash
  pip install llmgrader-lab
  ```

Your folders look like this:

```
courses/
  mycourse/            the course repository: read it, don't change it
  mycourse-works/      yours
```

{: .warning }
**Everything in a public repository can be seen by anyone.** Keep API keys and
passwords out of it, and follow your course's rules on sharing work.

## 1. Start the lab

Get the newest course material, then run `start` in **your own** repository:

```bash
cd mycourse
git pull
cd ../mycourse-works
llmgrader_lab start ../mycourse/labs/kde
```

This makes `labs/kde`, with the lab's starting files and two files about grading:
`RUBRIC.md` says what earns points, and `lab.json` lists the files to submit.

If the instructor updates the lab, run the same commands again. They refresh those
two files, and **never overwrite your work**.

## 2. Do the work

Fill in the parts marked `TODO`. The question on the portal lists the files to
submit and where each has to be. Two things to watch:

- **Names must match exactly, capitals included.** `Plots/scatter.png` is not
  `plots/scatter.png`.
- **Save your plots as image files.** If you use a notebook, the portal reads its
  code and text, and not its saved outputs.

**Get an estimate first, if you like.** Ask your own AI assistant to read
`RUBRIC.md` and your files, and to say what would lose points. It costs you nothing
on the portal. It is an estimate, and only the portal's score counts.

## 3. Commit, push and check

If the lab has [checks that run your code](#a-lab-with-checks), do those first.

```bash
git add labs/kde
git commit -m "KDE lab"
git push
llmgrader_lab check labs/kde
```

`check` looks for every file, and makes sure that your work is committed, pushed
and public. It ends with the link to paste:

```
Lab: Density Estimation

Files
  [ok]  README.md
  [ok]  lab.py
  [ok]  plots/scatter.png

Repository
  [ok]  Everything is committed
  [ok]  Everything is pushed
  [ok]  The repository is public

Ready to submit.
Paste this link into the portal:

  https://github.com/you/mycourse-works/tree/main/labs/kde
```

A line that starts with `[FIX]` says what is wrong and what to do. `check` does not
look at whether your answers are right, unless the lab has checks of its own.

## A lab with checks

Some labs come in parts, with checks that run your code and tell you early what is
wrong. Your code writes its plots to `results/`. Run the checks as often as you like:

```bash
llmgrader_lab check labs/kde --part 1
```

```
Part 1: Points
  [ok]  lab.py ran in 2.1 s
  [ok]  results/scatter.png
  [ok]  n-points: Xtr has 500 points
  [FIX] cluster-shape: the left cluster should be tilted. Its x and y have a
        correlation of 0.03, and about 0.7 is expected
```

You don't have to write part 2 first. If your code stops there, part 1 is checked with
what it had done by then.

**`results/` is yours to play with. `results_final/` is what you submit.** When you want
to keep a run, copy it, and then commit and push:

```bash
llmgrader_lab copy_results labs/kde --part 1
git add labs/kde
git commit -m "KDE part 1"
git push
llmgrader_lab check labs/kde --part 1 --submit
```

The last command says whether all is there, and prints the link. Then submit part 1, and
go on to part 2 while you wait.

- **After any change to your code, run `check` and `copy_results` again.** The portal
  can tell that the results are from older code, and says so before it grades.
- **You can submit a run with failed checks,** for partial credit or for the feedback.
- The checks are a first look. The grader reads your code and plots itself, so passing
  them all is not a full score.
- Without `--part`, a command does every part.

## 4. Submit

1. Open the lab on the portal, and paste the link into the answer box.
2. Press **Grade**. If a file is missing, the portal tells you which before it
   grades anything.
3. Read the feedback, improve your work, push again, and press **Grade** again. The
   link stays the same: the portal reads your latest commit each time.
4. If the lab is due on Gradescope, submit it from the
   [dashboard](./dashboard.md) like any other question.

## Without the tool

The tool saves time, and you don't have to use it. Copy the lab's folder from the
course repository into yours, do the work, and push. On GitHub, open your lab's
folder, and copy the address from your browser.

## If something goes wrong

| What you see | What to do |
|---|---|
| `llmgrader_lab` is not recognized, or not found | Run `python -m llmgrader_lab` in its place, such as `python -m llmgrader_lab check labs/kde` |
| `is not a lab: it has no lab.json` | Give the lab's own folder, such as `../mycourse/labs/kde`, and run `git pull` in the course repository |
| `This is the course repository` | Go to your own repository, and run the command again |
| `is private, or does not exist` | On GitHub, open your repository's **Settings**, and make it public under **Danger Zone** |
| `GitHub tells capitals apart` | Run the `git mv` command that it shows, then commit and push |
| `skipped by .gitignore` | Add the file with `git add -f` |
| `changed since the last run`, or `out of date` | Run `check` and `copy_results` again, then commit and push |
| `No module named` | The code ran with the Python that has `llmgrader-lab`. Install the package there, or activate your course's environment |
| `GitHub has commits that you do not` | Run `git pull`, then `git push` |
