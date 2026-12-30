---
title: Overview
parent: LLM Grader
nav_order: 1
has_children: true
---

# Overview

LLM Grader grades open-ended technical work, such as derivations, sketches, designs and code, on a rubric that you write. The idea behind it is
simple: **students practice openly, with any AI they like, and then show what they know in an exam.**

What you design is more than the questions. It is also **how students, and their AI, work through them**: the steps, the checks along the way, and how the AI should help.

This section has a page for each part, and then what to weigh before you adopt it.

---

## Practice

**[Feedback in seconds, on your rubric](./homework.md).** Students type their work or attach a photo, and see which rubric items they met and what is
missing. They try again as often as they like.

**[Students choose how they work](./waystowork.md)** (new). On the web page, in their own files, or with an agent such as Claude Code. The grader is the same.

**[A study partner that knows your course](./mcp.md).** The course's problems, rubrics, solutions, slides and code are open to the AI that each student
already uses, through an MCP connector.

**[Guide how their AI helps](./guideai.md)** (new). In a page of plain text, you say what students should try first and what to ask when they go wrong. The student's agent
follows it.

**[Labs with many steps](./labs.md)** (new). Students build a project one step at a time, on their own computer or with real hardware. Your checks catch a mistake before the
next step builds on it. Then the grader reads the code and looks at the plots.

## Show what you know

**[Handwritten exams](./paperexams.md).** You scan a paper exam into Gradescope as usual. LLM Grader removes the names, sorts the pages by question, and grades
each answer on your rubric, while you review and adjust. Feedback goes back to each student in Gradescope.

## For the instructor

**[Build and test your course with an agent](./buildwithai.md).** You describe the problems, and an agent writes the questions, solutions, figures and rubrics.
Before students see a problem, an AI can answer it from the question alone. That finds wording that misleads, and rubric items that grade the wrong way.

**[Grades in Gradescope](./gsexams.md), and [data to improve](../analytics/index.md).** Homework scores and exam feedback go into your gradebook. Every homework
attempt is kept, without a name, so you can see which problems take the most tries and which rubric items students miss.

---

## Is it for you?

**It fits well if** you want students to practice on open-ended problems with quick feedback, your exams are supervised, and homework can count for little.

**Look at something else if** homework has to be secure. LLM Grader doesn't watch students, lock their browser or detect AI. For scores that show what a
student did alone, without an exam, use a tool made for controlled assessment.

**It needs some work from you.** Your course is a set of files, in a repository. An agent can write and run most of it, but the rubrics are yours to judge.

## Evaluating it

- **[Under the Hood](./architecture.md)**: what runs where, the course format,
  and what is stored.
- **[Data Privacy](./dataprivacy.md)**: what is sent to the grading model and
  what is kept.
- **[Academic Integrity](./academicintegrity.md)**: what a homework score
  means, and what a signature does and doesn't prove.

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
| Homework in students' own files, or with an agent | New; not yet used in a class |
| Building courses with an agent, and blind AI tests | In use for writing the course's units |
| Analytics | In use; the MCP usage log and the ready-made queries are new |
| The course MCP | Live, and new this term |
| Labs and coding projects | New; tried on an example lab with test submissions, and not yet in a class |
| Labs in steps | New; tried on the example lab, and not yet in a class |
| Guidelines for students' agents | New; not yet used in a class |
| Grading scanned paper exams | Run once, on a final of 26 exams |
| Returning exam feedback through Gradescope | Run once, on that final; the upload is newly automated |

The code is on [GitHub](https://github.com/sdrangan/llmgrader), free for
[non-commercial teaching and research](https://github.com/sdrangan/llmgrader/blob/main/LICENSE).
