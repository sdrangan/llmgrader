---
title: Under the Hood
parent: Overview
nav_order: 6
has_children: false
---

# Under the Hood

You do not need this page to use LLM Grader: a coding agent with LLM Grader's
skills does the file work for you (see
[Build Your Course with AI](./buildwithai.md)). This page is for anyone who
wants to know what the agent is editing, what runs where, and what is kept.

<img src="architecture.svg" alt="Architecture: on your computer, the course repository, a coding agent with LLM Grader's skills, grading tests and the exam pipeline; in the cloud, the LLM Grader portal with the course package, the web portal and AI grader, analytics and the course MCP; elsewhere, OpenAI, students in a browser, and students' own AI; Gradescope along the bottom receives signed homework and exam feedback" width="100%">

The short version: **your course is a folder of XML files in a git repository
you own.** Everything else, the portal, the grader, the MCP, the exam pipeline
and the Gradescope autograders, reads those files.

---

## The course repository

Each course is a repository, usually private, with one XML file per **unit**.
A unit holds its questions, and each question holds:

- the question text, with figures;
- a reference solution, which students can see after they try;
- **grading notes** for the grading model, such as "any valid method gets full
  setup credit";
- a **rubric**: items with points, each one a thing the grader marks as met or
  not, with evidence.

The files are checked against an XML schema, so a typo is an error with a line
number, not a silent change in grading. Because they are plain text in git,
every rubric change is a diff you can review, and each grade records which
version of the rubric made it.

A config file, `llmgrader_config.xml`, names the course and lists its units.
The format is documented in the administrator guide:
[Unit XML](../admin/buildcourse/unitxml.md),
[Rubrics](../admin/buildcourse/rubrics.md) and
[Package configuration](../admin/buildcourse/pkgconfig.md).

## The coding agent and its skills

LLM Grader ships **agent skills**: instructions a coding agent such as Claude
Code follows for each job. One command copies them into your course repository,
so every TA and every machine that clones it gets them too.

- **Course authoring**: draft and revise questions, solutions and rubrics, check
  them, and build the package.
- **Scanned exams**: run the exam pipeline below, stopping for you at every
  judgment.

The skills stop before anything that costs money, before anything that reaches
students, and wherever the decision is the instructor's. See
[Agent skills](../admin/gettingstarted/agent.md#llm-graders-skills).

## Testing grading before students see it

Two tools run on your computer, with your OpenAI or Claude key:

- **Grading tests** are known answers with the score each should get, like unit
  tests for a rubric. Rerun them after any rubric change. See
  [Grading tests](../admin/buildcourse/gradetests.md).
- **Blind AI answers** have a model answer a unit from the question text alone,
  never seeing the solution or rubric, and then grade those answers. A model
  that misreads a question usually means students will too. See
  [Testing with AI answers](../admin/buildcourse/aitest.md).

## The portal

The course repository is built into a **course package**, a zip, which you
upload on the portal's admin page. The portal is a small Python web app. One
copy can serve several courses, each under its own address. You can run it on
a cloud host such as Render, or on your own machine
([Deploying](../admin/deploy/index.md)).

It has four parts.

**Web portal and AI grader.** Students sign in with Google, pick a question,
and type an answer or attach a photo. The grader sends the grading model the
question, your solution, grading notes and rubric along with the answer, and
gets back a score for each rubric item with the evidence for it. Students see
feedback in seconds and can try again as often as they like. Grading uses
OpenAI or Claude models; each question can ask for a cheaper or stronger model.

**Course MCP.** The same questions, rubrics and solutions, plus slides, PDFs,
docs pages and code you choose to publish, served to students' own AI
assistants through the Model Context Protocol. Each kind of material has a
policy: open, tutor-only (the AI is told to coach rather than hand over the
answer) or private. See [Study with Your Own AI](./mcp.md) and the
[MCP setup guide](../admin/mcp/overview.md).

**Analytics.** Two databases, both on the portal:

- the **grading database** keeps every homework attempt: the answer, the
  feedback, the score for each rubric item, the model, the cost in tokens and
  the version of the rubric. Students appear only as a random browser id,
  never by name or email;
- the **MCP usage database** records which tools students' assistants called,
  on which questions and materials, without the students' words.

Instructors query both in the browser, with ready-made queries (activity by
day and unit, solution views against rubric views, searches that found
nothing) or their own read-only SQL, and can export any result as CSV. See
[Analytics](../analytics/index.md).

**Admin pages.** Upload a new package, manage courses and admins, and set
defaults such as the grading model.

## The exam pipeline

Paper exams are graded on **your computer**, not on the portal, because the
scans carry student names. The pipeline takes a Gradescope export, removes the
cover pages before anything else reads the scans, matches each scanned page to
the page it was printed from, grades each question with the same grader the
portal uses, and writes one signed feedback file per student. Names come back
only at the end, from Gradescope's own roster file. See
[Grading Handwritten Paper Exams](./paperexams.md).

## Gradescope

LLM Grader does not keep a gradebook. Scores reach Gradescope two ways:

- **Homework.** A student downloads a signed submission file from the portal's
  dashboard and uploads it to a Gradescope programming assignment. Its
  autograder checks the signature, if the unit turns signing on, and posts the
  score. No model runs in Gradescope.
- **Exams.** The exam pipeline uploads each student's feedback file to a second
  Gradescope assignment, whose autograder shows the feedback cards.

Both autograders are built by LLM Grader from your unit files. See
[Gradescope Integration](./gsexams.md).

## What goes where

| Data | Where it lives |
| --- | --- |
| Questions, solutions, rubrics | Your course repository; a built copy on the portal |
| Homework answers and grades | The portal's grading database, without names |
| Students' AI chats | With the student's own AI provider; the portal sees only which tools were called |
| Exam scans and grades | Your computer |
| Final scores | Gradescope |
| Text sent for grading | OpenAI or Anthropic, depending on the model, through the API |

More in [Data Privacy](./dataprivacy.md).

## Code and license

The code is on [GitHub](https://github.com/sdrangan/llmgrader), free for
[non-commercial teaching and research](https://github.com/sdrangan/llmgrader/blob/main/LICENSE). The
[developer guide](../developer/index.md) covers the code.
