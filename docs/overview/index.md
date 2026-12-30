---
title: Overview
parent: LLM Grader
nav_order: 1
has_children: true
---

# Overview

LLM Grader grades open-ended technical work, such as derivations, sketches,
designs and code, against a rubric you write. This section walks through one
term with it, a page per stage, and then covers what to weigh before adopting it.

---

## A term with LLM Grader

### Before the term: build and test the course

You describe the problems you want, and a coding agent writes the questions,
worked solutions, figures and rubrics in LLM Grader's format, checks them and
builds the course. Before students see a problem, an AI can answer it blind,
from the question alone, and be graded, which finds the wording that misleads
and the rubric items that grade the wrong way.
**[Build Your Course with AI](./buildwithai.md)**

### Each week: homework with instant feedback

Students answer on the portal, typed or as a photo of their work, and get
rubric-based feedback in seconds: which items they met, and what is missing.
They try again as often as they like. They can also work in files of their own, or
with an agent such as Claude Code: see the [four ways to work](../student/). When they are done, one file uploaded to
Gradescope records the score.
**[Homework with Instant Feedback](./homework.md)** ·
**[Gradescope Integration](./gsexams.md)**

### Bigger assignments: labs and coding projects

For work that doesn't fit in an answer box, students write code and make plots on
their own computer, and hand in the folder, or a link to it on GitHub. Tests that
you write tell them early when a number is wrong. Then the grader reads the code
and looks at the plots, against your rubric.
**[Labs and Coding Projects](./labs.md)** (new)

### Between classes: students study with their own AI

The course's problems, rubrics, solutions, slides and code are published to
the AI assistant each student already uses, such as Claude or ChatGPT, through
an MCP connector. The assistant coaches from the course's own material, and
the course pays nothing for the chat.
**[The Course MCP](./mcp.md)**

### The exam: handwritten, graded against the same rubrics

Students sit a paper exam. You scan it into Gradescope as usual. LLM Grader
removes the names, sorts every page by question, and grades each answer
against your rubric on your computer, while you review a sample and adjust the
rubric. Feedback cards go back to each student in Gradescope.
**[Grading Handwritten Paper Exams](./paperexams.md)** ·
**[Gradescope Integration](./gsexams.md)**

### During the term and beyond: learn from every attempt

Every homework attempt is kept, without names: the answer, the feedback, the
score for each rubric item, and the version of the rubric that graded it.
The course MCP logs which questions and materials students' assistants open,
without their words. Ready-made queries show activity by day and unit, how
often students open a solution compared with its rubric, and which searches
found nothing. A SQL box answers the rest, such as which problems take the most
tries or which rubric items students miss most, and any result exports as CSV.
Each term's rubrics come out sharper than the last.
**[Analytics](../analytics/index.md)**

---

## Evaluating it

- **[Under the Hood](./architecture.md)**: what runs where, the course format,
  and what is stored.
- **[Data Privacy](./dataprivacy.md)**: what is sent to the grading model and
  what is kept.
- **[Academic Integrity](./academicintegrity.md)**: why homework feedback is
  formative, and how signed submissions keep scores honest.

**Cost.** Grading runs on OpenAI or Claude models, on an API key you supply or each
student supplies. A homework answer costs from a fraction of a cent to a few
cents to grade, depending on the model. A handwritten exam costs about 2 cents
per problem per student, plus under a cent to sort its pages. Writing and
checking course content costs nothing. The portal is a small Python app; one
modest cloud server runs a course.

**What is established, and what is new.** LLM Grader has been used
for two semesters in
[Introduction to Hardware Design](https://sdrangan.github.io/hwdesign/docs/),
an MS course at NYU, and has graded more than 10,000 answers. The table is for Fall 2026.

| Feature | Status |
| --- | --- |
| Homework on the portal, with Gradescope autograders | Used for every homework, all term |
| Building courses with an agent, and blind AI tests | In use for writing the course's units |
| Analytics | In use; the MCP usage log and the ready-made queries are new |
| The course MCP | Live, and new this term |
| Labs and coding projects from GitHub | New; tried on an example lab with test submissions, and not yet in a class |
| Grading scanned paper exams | Run once, on a final of 26 exams |
| Returning exam feedback through Gradescope | Run once, on that final; the upload is newly automated |

The code is on [GitHub](https://github.com/sdrangan/llmgrader), free for
[non-commercial teaching and research](https://github.com/sdrangan/llmgrader/blob/main/LICENSE).
