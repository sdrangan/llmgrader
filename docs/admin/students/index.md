---
title: How Students Will Work
parent: Administrator Guide
nav_order: 4
has_children: true
has_toc: false
---

# How Students Will Work

With your course on a [portal](../deploy/), students can already use it: they answer on its web page. Three other ways need a little more from you. You
can add them at any time, and offer several at once.

| | Portal | Their work repo | Their work repo + agent | Chat |
|---|---|---|---|---|
| **What students do** | Answer on the web page | Write answers in files, and grade them with commands | The same, by asking an agent such as Claude Code, GitHub Copilot or Codex | Discuss the course with their own AI |
| **What you set up** | Nothing more | [A public course repo](./classrepo.md), with [each unit published](../buildcourse/local.md) | The same, and [a template to copy](../buildcourse/starter.md) | [The course MCP](../mcp/overview.md) |
| **What they set up** | An API key | Two repos, Python, the tool, an API key | The same, with the agent's help | A connection. No API key |
| **Official grades** | Yes | Yes | Yes | **No**, only practice estimates |
| **Labs** | Yes, by upload or link, if the course repo has the starting files | Yes | Yes | Discussion only |

The first three use the same questions, rubrics and grader, and their grades can go to [Gradescope](../gradescope/). What students read about them is in
the [Student Guide](../../student/).

Students work with two repositories: the public **course repo**, which they only read, and a private **work repo** of their own.

## Which should you offer?

- **Your first term, or typed homework only:** the portal. There is nothing else to set up, for you or for them.
- **Labs, or long answers:** add the public course repo.
- **Students who use an agent anyway:** add the template. The set-up with two repos is a bit of a pain, and the agent does much of it.
- **Chat goes with any of them.** Decide first whether you want your worked solutions readable by students' assistants: see
  [Deploying the Course MCP](../mcp/deploy.md).

{: .warning }
**Students' own files need a portal newer than release 0.9.0.** To check, look at the pin in your portal repo's `requirements.txt`. If it says
`@v0.9.0` or older, [upgrade](../deploy/upgrade.md) to a later
release first. If there is none yet, pin `@main`, and deploy with **Manual Deploy → Clear build cache & deploy** in Render.

## In order

1. [Make the public course repo](./classrepo.md)
2. [Publish units for students' own files](../buildcourse/local.md)
3. [Make the template that students copy](../buildcourse/starter.md), and, if you like, [guide the students' agent](./guidelines.md)
4. [Try everything as a student](./launch.md), before you announce it

## Ask the agent

In your private course folder:

> I'd like students to answer unit 1 in their own files, with an agent. Set up what's missing.

It finds out what you already have, and does these steps with you.

## Where it stops for you

1. **Before it creates a repository** on your GitHub account.
2. **Before it writes anything into a public repo**: it lists every file, and what stays private.
3. **At every commit and push there.** These are yours, since they reach students.
4. **At your rules on using AI.** You write them. LLM Grader has none.
