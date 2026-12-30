---
title: Homework with Instant Feedback
parent: Overview
nav_order: 1
has_children: false
---

# Homework with Instant Feedback

Students answer your problems on the LLM Grader portal, typing their work or
attaching a photo of it. In seconds they get a score and feedback on every item
of your rubric: what they got right, what went wrong, and where. Then they fix
it and try again, as many times as they need.

This page follows one student through one problem. The problem is from the
demo course that ships with LLM Grader, so you can try it yourself.

They can also answer [in their own files, or with an agent](../student/), with the same grader and
feedback.

---

## The problem

From the demo course's unit on Python and machine learning:

> Consider a logistic regression model, p = σ(wx + b).
> (a) Find the w and b such that p = 0.5 when x = 0 and p = 0.8 when x = 1.
> (b) What is p when x = 0.5, using the parameters from part (a)?

Its rubric gives part (a) three points for setting up the two equations and two
for solving them, and part (b) five points for the probability, with partial
credit for a correct calculation built on a wrong w.

## First try: one slip

The student gets b = 0 right, then inverts the sigmoid incorrectly: from
σ(w) = 0.8 they write e^(−w) = 0.8, so w = 0.223, and carry that into part (b).

<img src="../images/overview/hw_attempt1.png" alt="The portal after the first attempt: Partial, 6.5 of 10. The feedback says the setup is good and b = 0 is correct, and that rearranging 1/(1 + e^-w) = 0.8 gives e^-w = 0.25 rather than 0.8. The rubric table gives 3 of 3 for the setup, 1 of 2 for the solution, and 2.5 of 5 for part (b)" width="100%" style="border: 1px solid #d0d7de;">

**6.5 out of 10.** The grader keeps the credit the student earned (the setup,
3 of 3), finds the exact step that went wrong (e^(−w) should be 0.25, not 0.8),
and gives part (b) half its points, because the calculation there was done
correctly with the wrong w. Every number is tied to a rubric item, with the
evidence for it.

## Second try: fixed

The student redoes the inversion, gets w = ln 4 ≈ 1.386, and p = 0.667.

<img src="../images/overview/hw_attempt2.png" alt="The portal after the second attempt: Correct, 10 of 10, with every rubric item awarded" width="85%" style="border: 1px solid #d0d7de;">

**10 out of 10**, about ten seconds after each click of Grade. The two attempts
together cost about 4 cents of grading.

---

## Why it works this way

- **Feedback while it still helps.** A student who sees the wrong step at
  11 pm fixes it at 11:05, rather than reading about it a week later.
- **Unlimited tries.** Homework becomes practice: the score that counts is the
  one a student reaches, not their first guess. See
  [Academic Integrity](./academicintegrity.md) for how to weigh homework
  graded this way.
- **Your rubric, not a generic one.** The grader holds each answer to the
  rubric you wrote, and its partial-credit rules, such as credit for a correct
  calculation built on an earlier error.
- **Photos of handwritten work.** A student can attach a photo of their work
  instead of typing it, which suits sketches and derivations.
- **No names in the record.** Each attempt is stored without the student's
  name, for [analytics](../analytics/). See [Data Privacy](./dataprivacy.md).

## Into the gradebook

When a student is done, the portal's Dashboard shows their score on each
problem, and **Download Submission** gives them a file, signed if you turn that on, to upload to a
Gradescope assignment, where it becomes their grade.

<img src="../images/overview/hw_dashboard.png" alt="The Dashboard: Logistic regression 10 of 10, the other two problems not yet done, and a Download Submission button" width="100%" style="border: 1px solid #d0d7de;">

[Gradescope Integration](./gsexams.md) shows that flow.

## Try it

The demo course is in the repository as
[`example_repo`](https://github.com/sdrangan/llmgrader/tree/main/example_repo).
The [example course](../admin/gettingstarted/buildcourse.md#1-start) runs it on your own
computer in a few minutes; grading uses your own OpenAI or Claude API key.
