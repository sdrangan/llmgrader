---
title: Submit on Gradescope
parent: Student Guide
nav_order: 8
has_children: false
---

# Submit on Gradescope

**A grade is not a submission.** If your course collects work on Gradescope, you make one zip file for each unit, and upload it there.
A required question without a grade counts as 0.

## Make the file

Make it in the place where you had the unit graded:

| You worked | Do this | The file |
|---|---|---|
| On the portal | **File → Switch View → Dashboard**, check your points, and press **Download Submission** | In your browser's downloads |
| In your work repo | `llmgrader_work submit units/one/problems` | `grades_final/submission.zip`, in the unit's folder |
| With an agent | Say "Make the submission" | The same |
| In a chat | A chat has no official grades. Answer in one of the other ways first | |

- **On the portal,** use the same browser that you had the work graded in.
- **In your work repo,** only the grades that you [copied to `grades_final/`](./local.md#keep-the-grades-that-count) go into the file.

## Upload the file

1. Open the assignment on [Gradescope](https://www.gradescope.com/).
2. Upload the zip as it is. Don't unpack or change it.
3. Wait for the autograder, and check that the score is the one that you expect.

If you improve your work later, make a new file and upload it again, for as long as the assignment is open.

## What happens next

An autograder reads your scores from the file. It calls no AI model, and **does not grade your work again**, so the score is the one that you
already saw.

**What is in the file:** your scores and feedback, your answers with their images, and the files that you handed in for labs. There is also a text version
that a person can read, if you have a question about a grade.

## If something goes wrong

| What you see | What to do |
|---|---|
| The portal says that a grade is not signed | Press **Grade** on that question again. Many courses have the portal sign each grade, so that it can't be changed |
| The portal says that uploaded files are missing | Your browser keeps them. Download from the one that you graded in, or have the question graded again |
| `have a grade that is not in grades_final` | Run `llmgrader_work copy_grades`, then `submit` again |
| Gradescope says that the file is for another course or unit | Check that you uploaded it to the right assignment |
| A question has 0 | It has no grade in that file. Have it graded where you did the others, and make the file again |
