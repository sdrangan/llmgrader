---
title: LLM Grader Skills
parent: Working with an Agent
nav_order: 2
has_children: false
---

# LLM Grader Skills

A **skill** is a written procedure an agent loads when you ask for a task it
covers. The skills are part of LLM Grader, not of any course. They come with
it, are versioned with it, and work in every course you open.

## Skills that ship

| Skill | For | Guide |
| --- | --- | --- |
| `llmgrader-scanned-exams` | Parsing, grading and returning a scanned paper exam | [Grading Scanned Exams](../gsexams/index.md) |

{: .note }
The scanned-exam skill is being written alongside the feature. Skills for
building a course package and for grading tests come next. Until then, those
pages describe the manual path.

## Install

In the Python environment where LLM Grader is installed:

```
llmgrader_agent_setup --list     # what ships and what is installed; changes nothing
llmgrader_agent_setup            # install or update
```

This copies the skills into `~/.claude/skills/` (on Windows,
`%USERPROFILE%\.claude\skills\`), where Claude Code finds them in every
workspace. Open sessions pick them up. If one doesn't appear, run
`/reload-skills` in the agent.

`--target <dir>` installs into another skills directory instead, for
example an agent other than Claude Code.

## Update after updating LLM Grader

The skills describe the commands of the LLM Grader you have installed. After
`git pull` on LLM Grader, run `llmgrader_agent_setup` again. It updates the
skills that changed, adds new ones and removes retired ones, and leaves any
other skills in the directory alone.

## Don't edit the installed copy

The installed skills are a generated copy. `llmgrader_agent_setup` records
what it installed, and refuses to overwrite a skill that has been edited
since, or a directory of the same name that it did not install. It names the
files and changes nothing. `--force` replaces them anyway.

To change a skill, edit it in `llmgrader/agent/skills/` in the LLM Grader
repository and reinstall. If a skill does something wrong, that's a bug in
LLM Grader, so report it there. A local fix would be lost at the next
install.

## Don't commit them to a course

The skills belong to LLM Grader, so they don't go in your course
repository. If you install into a directory inside a git repository,
`llmgrader_agent_setup` says so.
