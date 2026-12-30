---
title: A Lab Graded from GitHub
parent: Student Guide
nav_order: 12
has_children: false
---

# A Lab Graded from GitHub

Most labs are graded from the files on your computer. For some, the portal reads them from GitHub instead. The lab's `RUBRIC.md` says so: it asks for a link,
and does not take a folder or a zip. Do such a lab [as any other](./lab.md), with two differences.

## Where to work

| `RUBRIC.md` asks for a link to | Work in |
|---|---|
| A **private** folder | Your work repo. The portal needs [a token](./private.md) to read it |
| A **public** folder, and nothing else | A separate public repository, such as `mycourse-labs`, only for such labs |

{: .warning }
**Everything in a public repository can be seen by anyone.** Keep your answers to other questions, your grades and your API keys out of it, and follow your
course's rules on sharing work. In a public repository, don't commit `grades_final/`.

Make the public repository on GitHub, and clone it beside the other two:

```
courses/
  mycourse/            the course repo
  mycourse-work/       your work repo, private
  mycourse-labs/       public: only for labs that need it
```

## Push before each grade

The portal reads your latest commit. So after `copy_results`, commit and push, and then have it graded:

> **You:** Commit and push the lab, and grade part 1.

**Manually:**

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

Then run it without `--dry-run`. You can also paste that link into the answer box on the portal, and press **Grade**. The link stays the same after each push.

## If something goes wrong

| What you see | What to do |
|---|---|
| `is private, or does not exist` | If the lab takes private repositories, choose **Private GitHub** and [save a token](./private.md). Otherwise, on GitHub, open your repository's **Settings**, and make it public under **Danger Zone** |
| `GitHub tells capitals apart` | Run the `git mv` command that it shows, then commit and push |
| `skipped by .gitignore` | Add the file with `git add -f` |
| `GitHub has commits that you do not` | Run `git pull`, then `git push` |
| `changed since the last run`, or `out of date` | Run `check` and `copy_results` again, then commit and push |
