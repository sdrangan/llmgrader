---
title: Submitting Files on the Portal
parent: Student Guide
nav_order: 10
has_children: false
---

# Submitting Files on the Portal

Some questions are answered with files, such as your code and a plot, and not in the answer
box. The question lists the files, and where each one has to be in your folder. Names must
match exactly, capitals included.

Your course decides which of these ways you can use. If there are several, choose one next to
**Submit from**, above the Grade button.

## A folder

1. Press **Choose the folder**, and choose the folder that holds the files. If the question
   asks for `plots/scatter.png`, choose the folder that has `plots` in it.
2. Your browser may ask whether to upload every file in the folder. **Only the files that the
   question needs are sent,** and the page shows which before you grade.
3. Press **Grade**.

## A zip file

Make a zip of the folder, choose it, and press **Grade**. As with a folder, only the files
that the question needs are taken out and sent. The zip can't have a password.

## A link to GitHub

Push your folder to a **public** repository, and paste the link to the folder. See
[A Lab Graded from GitHub](./labgithub.md).

## A private repository on GitHub

Choose **Private GitHub**, and paste the link. The portal needs a token to read the repository,
which you make once: see [Private Repositories](./private.md).

## Good to know

- **After you change a file, choose the folder again,** or make the zip again and choose it.
  The page can't see your changes by itself.
- **After you reload the page, choose it again too.** Your grade and feedback stay.
- **If a file is missing,** the page says which, and nothing is graded or paid for until you
  decide.
- **Files can be up to 5 MB each,** and 20 MB together.
- **If the question has parts,** choose the part first. The page lists the files for that part.
- **If the question has checks,** run `llmgrader_work check` and then `copy_results` before you
  submit. The page then also sends what the checks found, and any file of your own that your
  code imports. `llmgrader_work grade <folder> --dry-run` tells you whether everything is
  ready. Without `--dry-run`, it also [has it graded](./local.md), without this page.

**What happens to your files:** the portal passes them to the AI model that grades them. It does
not keep those that you upload, or those from a private repository: only their names, sizes and
fingerprints (hashes), along with your grade and feedback. The feedback can quote a line of your
work.

**If you submit on Gradescope,** the files of your last upload to each question go into the
[download](./dashboard.md), so that a person can look at them. Your own browser keeps them for that. If you
download from another browser, or after clearing its data, the page says that they are missing.
