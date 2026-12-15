---
title: Getting Started
parent: Administrator Guide
nav_order: 1
has_children: true
---

# Getting Started

Start here if you are new to LLM Grader.

You build a course by asking a coding agent for it, in plain words:
"Create a skeleton course for my robotics class," then "Write unit 1 from
`hw1.pdf` and its solutions." The agent writes the XML, checks it and builds
the package. It stops for you at every decision that's yours: the course's
permanent id, what each question is worth, whether a rubric awards the right
answers, and anything that costs money or reaches students.

- [What you need](./requirements.md): the accounts and software to start
  with, and the ones you only need at deployment
- [Quickstart](./quickstart.md): the example course running on your laptop in
  about 15 minutes, with no Google Cloud setup and no deployment
- [Start your course](./buildcourse.md): a skeleton course, one unit from your
  own homework, and a preview, with the prompt to type at each step

After that, [Working with an Agent](../agent/) covers the agent itself, and
[Building a Course Package](../buildcourse/) is the reference for the format,
rubric design and grading tests. The agent follows that reference too. To work
without an agent, see [Writing a Course by Hand](../buildcourse/byhand.md).
