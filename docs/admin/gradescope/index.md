---
title: Homework in Gradescope
parent: Administrator Guide
nav_order: 4
has_children: true
---

# Homework in Gradescope

LLM Grader builds Gradescope autograders, so the scores students earn on the portal reach your gradebook.
This needs a [portal](../deploy/) with your course on it.  For paper exams, see
[Grading Scanned Exams](../gsexams/).

The general flow is:

- Students answer questions on LLM grader portal for a particular unit
- Students are allowed an infinite number of tries until they get all questions correct
- Students then go to the Dashboard and then select **Download Submission**.  This
selection downloads a file, `submission.zip`.
- Students go to Gradescope and upload the submission.
- The autograder app will verify that the questions are correct.

Importantly, the autograder app on Gradescope simply reads the results from the LLM grader.
It makes no calls to OpenAI or perform any processing.

The following instructions describe how to [build and upload the autograder](./gradescope.md)
