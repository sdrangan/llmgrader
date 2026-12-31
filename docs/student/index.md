---
title: Student Guide
parent: LLM Grader
nav_order: 2
has_children: true
has_toc: false
---

# Student Guide

LLM Grader reads your answers to a course's questions and labs, gives a score, and says what is missing. You can improve your work and
have it graded again. There are four ways to work:

| | [Portal](./grade.md) | [Your work repo](./local.md) | [Your work repo + agent](./claude.md) | [Chat](./mcp.md) |
|---|---|---|---|---|
| **What it is** | Answer in a box on the course's web page | Answer in files on your computer, and grade them with commands | The same files, but you ask an agent, such as Claude Code, GitHub Copilot or Codex | Discuss the course with Claude, ChatGPT or another assistant that can read it |
| **Set-up** | An API key | Clone the course repo, make your work repo, install Python and the tool, save an API key | The same, and an agent. The agent does part of the set-up | Connect the assistant to the course. No API key |
| **Official grades** | Yes | Yes | Yes | **No**, only practice estimates |
| **File for Gradescope** | Yes | Yes | Yes | **No** |
| **Your work is kept in** | That one browser | Your work repo | Your work repo | The chat |
| **Labs** | Hand in files that you made on your computer | Yes | Yes | Discussion only |
| **Good for** | A first try, short answers | Long answers and labs, in your own editor | Most of a course | Understanding a problem, studying for an exam |

The grader is the same in the first three, and so is the cost of a grade.

## Which one?

- **To try it now,** use the portal. You need only a key.
- **For a whole course,** we suggest a work repo with an agent. Long answers are easier to write in an editor, your work is saved in files, and
  labs work in the same way as questions.
- **Chat goes with any of the others.** It gives no grades, so there is nothing to mix up.

{: .note }
**A repo takes some set-up, once.** You work with two: the **course repo**, which you only read, and your **work repo**, where you write. It is a bit of a pain the first
time, and an agent can do much of it for you. See [Set Up Your Repositories](./repo.md).

{: .warning }
**Use one place for the grades of a unit.** Grades from the portal's page and grades from your work repo are not combined. With an agent or
without one makes no difference: both use the same files.

Not every course supports all four. Your instructor gives you the address of the portal, and of the course repo if there is one. **Follow your
course's rules on using AI.**

## The pages

1. [Get an API key](./openai.md), for every way except chat
2. [Set up your repositories](./repo.md)
3. [Do a unit with an agent](./claude.md)
4. [Do a unit by hand](./local.md), with commands
5. [Do a unit on the portal](./grade.md)
6. [Do a lab](./lab.md), [do a lab in steps](./labsteps.md), and [have a project graded](./projects.md)
7. [Submit on Gradescope](./dashboard.md)
8. [Study with your own AI](./mcp.md), in a chat
9. More on [submitting files on the portal](./files.md), [giving the portal a private repository](./private.md), and [labs graded from GitHub](./labgithub.md)
