---
title: LLM Grader Skills
parent: Working with an Agent
nav_order: 2
has_children: false
---

# LLM Grader Skills

A **skill** is a written procedure an agent loads when you ask for a task it
covers. The skills are written and versioned as part of LLM Grader, and you
install a copy into each course repository that uses them. Your other
projects never see them.

## Skills that ship

| Skill | For | Guide |
| --- | --- | --- |
| `llmgrader-course-authoring` | Starting a course; writing units from your homework; writing and revising questions, rubrics and the course config; checking and building the package | [Start Your Course](../gettingstarted/buildcourse.md), [Authoring with an Agent](../buildcourse/agent.md) |
| `llmgrader-scanned-exams` | Parsing, grading and returning a scanned paper exam | [Grading Scanned Exams](../gsexams/index.md) |

The scanned-exam skill covers every step after printing: parsing the
export, grading with rubric tuning, and release. The authoring skill covers
everything from an empty folder to the built package, and stops before any
paid grading. Each was checked in a fresh session, and the authoring skill
has blind tests that replay the prompts from
[Start Your Course](../gettingstarted/buildcourse.md) against a fresh agent
(`evaluation/skill_tests/` in the repository). A skill for testing a rubric with paid
grading calls (grading tests and AI answers) comes next. Until then, those
pages describe the manual path.

## Install

In your course repository, using the Python environment where LLM Grader is
installed:

```
cd hwdesign-soln
llmgrader_agent_setup --list     # what ships and what is installed; changes nothing
llmgrader_agent_setup            # install or update
llmgrader_agent_setup --init     # the same, plus .gitignore and permissions (a new course)
git add .claude/skills
git commit -m "LLM Grader skills"
```

This copies the skills into the course's `.claude/skills/`, where Claude
Code finds them whenever it works in that repository. Open sessions pick
them up. If one doesn't appear, run `/reload-skills` in the agent.

**Commit them with the course.** That way:

- a TA who clones the course gets the same skills;
- a cloud session working on the repository sees them;
- the skills stay matched to the course until you choose to update.

`--target <dir>` installs into another skills directory instead, for
example one an agent other than Claude Code reads.

## Update after updating LLM Grader

The skills describe the commands of the LLM Grader you have installed. After
`git pull` on LLM Grader, run `llmgrader_agent_setup` again in the course
repository. It updates the skills that changed, adds new ones and removes
retired ones, and leaves any other skills in the directory alone. Review the
diff before committing it: it shows exactly what changed in how the agent
will work.

## Don't edit the installed copy

The installed skills are a generated copy. `llmgrader_agent_setup` records
what it installed, and refuses to overwrite a skill that has been edited
since, or a directory of the same name that it did not install. It names the
files and changes nothing. `--force` replaces them anyway.

To change a skill, edit it in `llmgrader/agent/skills/` in the LLM Grader
repository and reinstall. If a skill does something wrong, that's a bug in
LLM Grader, so report it there. A local fix would be lost at the next
install.

## Your course's own instructions

The LLM Grader skills are generic: they know how to run the tools, not how
your course does things. Put the course's particulars in its own `CLAUDE.md`:
where exam work directories go, which exam file is this term's, your rubric
habits. A course can also have skills of its own in `.claude/skills/`. The
installer leaves any skill it didn't install alone.
