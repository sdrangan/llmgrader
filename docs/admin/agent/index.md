---
title: Working with an Agent
parent: Administrator Guide
nav_order: 1.5
has_children: true
---

# Working with an Agent

Most of the work of running a course on LLM Grader means running a command,
reading its output, fixing a file and running it again. That includes writing
units, building the package, checking grading tests and grading a scanned
exam. A coding agent does that loop well. This guide is written for working
through one. Every task page says what to ask the agent first, and still
gives the commands to run yourself.

## What the agent does, and what you do

LLM Grader ships **skills**: written procedures an agent loads when you ask
for a task they cover. For example, "parse the exams in this export" loads
the scanned-exam skill. The skill tells the agent which commands to run, in
what order, how to check each result, and where to stop.

The agent handles the mechanics. You make the judgments, and the skills are
written around that split. Each one has **stops**, points where the agent
reports and waits for you:

- **Before anything that costs money.** It runs the free `--dry-run` first,
  shows you the number of model calls and the estimated cost, and waits for
  you to agree.
- **Before anything that reaches students.** Releasing feedback, publishing
  a package.
- **At every decision that is yours.** Whether a split is right, whether a
  grade is fair, whether to change a rubric. The agent prepares the evidence
  and may recommend something. A rubric change is shown to you as a diff and
  applied only when you say so.

Each task page lists its stops under **Where it stops for you**.

## Pages in this section

| Page | What it covers |
| --- | --- |
| [Setting Up with an Agent](./start.md) | The guide an agent follows to set a course up from nothing: course repo, a local preview, and a portal only when you want one. `llmgrader_guide` prints it. |
| [Setting Up an Agent](./setup.md) | Which agent to use, the workspace to open, and permissions. |
| [LLM Grader Skills](./skills.md) | Which skills ship, how to install and update them. |

## Student work stays on your machine

Grading scanned exams works on students' papers. For those tasks:

- Use an agent that runs **on your computer**, such as Claude Code in VS Code
  or in a terminal. Do not use a cloud agent (a web session that runs in a
  hosted sandbox), because the scans would have to be uploaded to it.
- The skills tell the agent never to open a student's page images or the
  private roster. It works from the command output and the anonymous reports.
  You look at the pages yourself, in the review pages the tools write.

See [Privacy](../gsexams/index.md#privacy) for the full rules on exams.
