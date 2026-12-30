---
title: Getting Started
parent: Administrator Guide
nav_order: 1
has_children: true
has_toc: false
---

# Getting Started

You build a course by asking a coding agent for it, in plain words. The agent installs LLM Grader, writes the files, checks them and builds the
course. You make the decisions: what each question asks, what earns credit, and when students see it.

## The short version

1. **Install an agent.** We suggest the [Claude desktop app](https://claude.ai/download), with a paid Claude plan. You also need
   [Python](https://www.python.org/downloads/) 3.12 and [git](https://git-scm.com/).
2. **Make an empty folder** for your courses, such as `repos/`. Open it in the app: the **Code** tab, a new session set to **Local**, and the folder.
3. **Type one sentence:**

   > Set up a robotics course using llmgrader (github.com/sdrangan/llmgrader).

It asks about your course before it does anything, and it stops before anything that costs money, touches your accounts or reaches students. At the
end of a first session, you can have one unit from your own homework running on your laptop, and grade your own answers. That last part needs an
[OpenAI or Claude API key](./requirements.md#to-start).

**No portal, server or Google set-up is needed for this.** Those come later, when you want students on it.

## The pages

1. [What You Need](./requirements.md): now, and later for students
2. [Start Your Course](./buildcourse.md): each step, with the prompt to type and what you decide
3. [Working with the Agent](./agent.md): what it does alone, where it stops, its skills and permissions. Read it when you want to know more
4. [Your Workspace](./workspace.md): the folders and repositories, and why they are separate

To work without an agent, see [Writing a Course by Hand](../buildcourse/byhand.md).
