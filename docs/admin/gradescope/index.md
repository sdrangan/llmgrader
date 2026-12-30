---
title: Homework in Gradescope
parent: Administrator Guide
nav_order: 5
has_children: true
---

# Homework in Gradescope

Students get their homework graded with LLM Grader, and the scores end up in Gradescope, where your gradebook is. This needs a
[portal](../deploy/) with your course on it. For paper exams, see [Grading Scanned Exams](../gsexams/).

## How it works

1. Students answer a unit's questions, and improve them as often as they like. It doesn't matter whether they work on the
   [portal's page, in their own files or with an agent](../students/).
2. Each makes one file for the unit, a zip with their scores and feedback:
   - on the portal, with **Download Submission** on the dashboard
   - in their own files, with `llmgrader_work submit`, or by asking their agent
3. They upload it to the unit's assignment on Gradescope.
4. The autograder there reads the scores from the file, and shows them. It calls no model and grades nothing again.

A chat with the [course MCP](../mcp/overview.md) makes no such file, since it gives no official grades. The students' page is
[Submit on Gradescope](../../student/dashboard.md).

## What to do

- **Once for the course:** set up [signing keys](../setup/gskeys.md). Without them, a student could edit the scores in the file. Do it before the first
  assignment opens: an answer graded earlier has no signature, and has to be graded again.
- **For each unit:** [build the autograder and create the assignment](./gradescope.md).
- **Before it opens:** [test it with a submission](./submissiontest.md).
