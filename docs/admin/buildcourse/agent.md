---
title: Adding and Revising Units
parent: Developing Your Course
nav_order: 1
has_children: false
---

# Adding and Revising Units

An agent with LLM Grader's course-authoring skill can write and revise
questions, solutions, rubrics and grading notes, keep the course config in
step, check everything after each edit, and build the package. You decide
what each question asks and what earns credit.

This page assumes the course already exists. To create one, see
[Start Your Course](../gettingstarted/buildcourse.md), which also shows what
the agent comes back with at each step.

## Ask the agent

Write what you want the way you'd describe it to a TA. For example:

> Write unit 3 from homework/hw3.pdf and homework/hw3_soln.pdf.

> Add a partial-credit question to unit 2 on the setup time of a two-stage
> pipeline: 10 points, parts (a) and (b).

> In fsm.xml, the rubric for 3(b) gives credit for a single-cycle answer.
> Fix it.

> Add the figure in units/unit04/figs/timing.png to question 2's solution.

> Check the whole course and build the package.

For a lab, with code and plots in a GitHub repository, see
[Writing a Lab](./labs.md).

The agent starts by checking the course as it stands (`llmgrader_validate`
and `git status`). It models a new question on a similar one in your course
and validates after every edit. It doesn't commit or push unless you ask.

## Where it stops for you

0. **Before creating a course.** This one is covered in
   [Start Your Course](../gettingstarted/buildcourse.md#2-create-the-skeleton).
1. **Before writing a new question.** For a whole unit from your homework,
   it proposes every problem at once, in a table. It proposes what the question asks,
   the parts and points, binary or partial credit, the model tier, and
   which existing question it's modeling it on. You correct it before any
   XML is written.
2. **After drafting or editing.** It shows the question, the solution and
   the rubric (in full, or as a diff), confirms they validate, and points
   out what it wasn't sure of. You read the rubric.
3. **Before changing a question students may have answered.** That means
   renaming a question, changing its points or parts, or changing what earns
   credit in a unit that's already uploaded. It says what changes for
   students who already submitted.
4. **Before anything that costs money.** Testing a rubric against answers
   means real grading calls. It stops here, and a second skill takes over,
   which shows you the size of each run before making it: see
   [Testing Your Grading](./gradetests.md) and
   [Testing with AI Answers](./aitest.md).
5. **When the package is built.** It gives you the path of
   `soln_package.zip`, lists the units that changed, and gives you a way to
   preview them. You upload it, or ask for a release if you have set up
   [releasing from GitHub](./release.md).

## What to check yourself

- **The rubric awards the evidence you mean.** The grader anchors on each
  item's short label (`display_text`). A label that describes something the
  right answer happens to have also gets awarded to wrong answers that have
  it. Read the labels as a grader would.
- **The question can be answered from its text alone**, and the solution
  shows every step the rubric checks.
- **The preview looks right:** math, figures, part labels. The agent can't
  see a rendered page.
- **Nothing else rides along in the package.** `create_soln_pkg` packages
  every unit as it is on disk, so half-finished work in another unit ships
  too. The agent checks `git status` and asks, but it's your call.

## Doing it by hand

The commands the agent runs are all available to you:

| Task | Command | Page |
| --- | --- | --- |
| Check a unit, or the whole course | `llmgrader_validate [unit.xml]` | [Checking a Course](../reference/validate.md) |
| List what publishing a lab would write | `llmgrader_publish_lab <lab> --dry-run` | [Writing a Lab](./labs.md#publishing-the-lab) |
| Try a lab's own checks on your solution | `llmgrader_publish_lab <lab> --run-checks` | [Lab Format](./labformat.md#checks-that-run-the-students-code) |
| List what the students' starter would have | `llmgrader_publish_starter <folder> --dry-run` | [A Starter Repository](./starter.md) |
| Preview a unit as HTML | `create_qfile --input unit.xml --soln` | [Creating HTML and PDF Files](./htmlnotes.md) |
| Check grading tests against their unit | `llmgrader_test check tests/*.xml` | [Testing Your Grading](./gradetests.md) |
| Build the package | `create_soln_pkg --config llmgrader_config.xml` | [Uploading the Package](./upload.md) |
