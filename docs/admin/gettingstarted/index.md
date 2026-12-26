---
title: Getting Started
parent: Administrator Guide
nav_order: 1
has_children: true
---

# Getting Started

Start here if you are new to LLM Grader.

You build a course by asking a coding agent for it, in plain words: "Set up
a robotics course using llmgrader," then "Write unit 1 from `hw1.pdf` and its
solutions." The agent installs LLM Grader, writes the XML, checks it and
builds the package. It stops for you at every decision that's yours: the
course's permanent id, what each question is worth, whether a rubric awards
the right answers, and anything that costs money, touches your accounts or
reaches students.

1. [What You Need](./requirements.md): the accounts and software to start
   with, which agents work, and what you only need to deploy.
2. [Set Up the Agent](./agent.md): install it once; what it does and where it
   stops for you; LLM Grader's skills and its permissions.
3. [Your Workspace](./workspace.md): the folders the agent creates and why --
   LLM Grader beside your course, and later a portal -- and how to set them up
   by hand.
4. [Start Your Course](./buildcourse.md): one sentence to start, then a
   skeleton, a unit from your own homework, and a preview on your laptop,
   with the prompt to type at each step. Last, putting it in front of
   students.

After that, [Developing Your Course](../buildcourse/) covers the rest of the
units, rubric design and grading tests, and
[Putting It Online](../deploy/) covers the portal your students use. To work without an agent, see
[Writing a Course by Hand](../buildcourse/byhand.md).
