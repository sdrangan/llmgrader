---
title: Administrator Guide
parent: LLM Grader
nav_order: 3
has_children: true
---

# Administrator Guide

This section contains documentation for instructors and administrators who wish to set-up and manage the LLM Grader system.  We recommend the following steps:

- **[Getting started](./gettingstarted/):  [what you need](./gettingstarted/requirements.md) to begin, a [quickstart](./gettingstarted/quickstart.md) that gets the example course running on your laptop in about 15 minutes, and [Start your course](./gettingstarted/buildcourse.md): a skeleton course and a first unit from your own homework, each from one prompt to a coding agent**
- [Work with an agent](./agent/):  The agent, its skills, and where it stops for you
- [Set-up LLM grader](./setup/):  Install the LLM grader python package and IDE on your local machine
- [Build the course package](./buildcourse/):  The reference for the course package -- the units, the XML for questions and rubrics, and grading tests -- which the agent follows and you can write by hand
- [Deploy the course on a web portal](./deploy/).  We recommend render.com.  At this point, students will be able to view and answer questions, and download submissions.
- [Integrate with Gradescope](./gradescope/):  For each unit, create an assignment in Gradescope with an autograder that can receive the student submissions.
- [Grade scanned exams](./gsexams/) (new):  Grade a paper exam scanned into Gradescope, and return the feedback through a Gradescope programming assignment.
- [Course MCP](./mcp/overview.md) (optional, early):  Let students connect their own AI assistant to the course material.


