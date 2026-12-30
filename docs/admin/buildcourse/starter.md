---
title: A Starter Repository for Students
parent: How Students Will Work
nav_order: 3
has_children: false
---

# A Starter Repository for Students

With a starter repository, a student opens Claude Code, says "I would like to start the unit 1 problems", and goes from there to a graded
submission. What they do is in [Do a Unit with an Agent](../../student/claude.md).

It is a small public repository that each student copies into a **private** one of their own. It has no question, solution or rubric: those come from your
course repository and the portal, so students always get the current ones.

## Before you start

- At least one unit is [published for students' own files](./local.md).
- Your portal is [newer than release 0.9.0](../students/), and the students' tool is `llmgrader-lab` 0.8 or later.
- `llmgrader_config.xml` has the `<course_id>`, `<name>` and `<portal>`.

## Ask the agent

> Make the template repo that students copy, so that they can do units with Claude.

## Where it stops for you

1. **Before it creates the public repo** on GitHub.
2. **After it writes the files**: you read `README.md` and `CLAUDE.md`, and give it your rules on using AI for both.
3. **At the push, and at the Template repository setting**, which are yours.

## Make it

**1. On GitHub,** make an empty **public** repository, such as `mycourse-work-template`, and clone it beside your solutions repository.

**2. In your private solutions repository:**

```bash
pip install --upgrade "llmgrader-lab>=0.8"
llmgrader_publish_starter ../mycourse-work-template --dry-run   # list what would be written
llmgrader_publish_starter ../mycourse-work-template
```

| File | What it is |
|---|---|
| `README.md` | How a student makes a private copy, and what to say to Claude |
| `CLAUDE.md` | Which course this is, and where its repository and portal are |
| `.claude/skills/llmgrader-work/` | The students' skill, from `llmgrader-lab` |
| `.claude/settings.json` | Lets Claude run the free commands without asking, and not read a saved key. A paid grade still asks |
| `.mcp.json` | The [course connector](../../student/mcp.md), if your course has a `llmgrader_mcp_config.xml` |
| `.gitignore` | |

The address of your public course repository comes from the `<code repo=...>` of the MCP config. Without one, add
`--repo https://github.com/you/mycourse`. `--no-connector` leaves out `.mcp.json`.

**3. Read it, then commit and push it.** `README.md` and `CLAUDE.md` are yours from now on, and are never written again. Your rules on using AI belong in both.
How the agent should help with one lab or unit goes in [`agent_guidelines.md`](../students/guidelines.md), in your public course repo.

**4. On GitHub,** turn on **Settings → General → Template repository**. That gives students the button **Use this template**.

{: .warning }
**Tell students not to fork it.** A fork of a public repository can't be private.

**5. [Try it as a student](../students/launch.md)** before you announce it: make a private copy, start a unit, have one answer graded, and make the zip.

## Later

`--check` tells you if the starter is out of date, for example after a new version of `llmgrader-lab`:

```bash
llmgrader_publish_starter ../mycourse-work-template --check
```

**Students who already have a copy don't get your changes.** They rarely need them: `llmgrader_work start` updates the skill in their copy, and the rest comes from the course
repository and the portal. If the address of either changes, tell them.

If your connector needs a token, each student adds it on their own computer. Never put it in this repository.
