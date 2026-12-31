---
title: Guide the Students' Agent
parent: How Students Will Work
nav_order: 3.5
has_children: false
---

# Guide the Students' Agent

Students who [work with an agent](../../student/claude.md) get a skill with the general rules of tutoring. It can't know what your lab is about, or what
you want students to try first. You can say that in a short file, `agent_guidelines.md`. **It is optional:** without it, the agent goes by your
instructions and starting files. For why, with an example, see [Guide How Their AI Helps](../../overview/guideai.md).

## Ask the agent

> Write agent guidelines for lab 1.

## Where it stops for you

1. **Before it writes**: it asks how students should work, and what they should try first.
2. **After the draft**: you read it, since students can read it too.
3. **At the commit and push** in the public repo, which are yours.

## Where it goes

In your **public course repo**:

| File | What it is for |
|---|---|
| `agent_guidelines.md`, at the top | The whole course, such as how much help to give |
| `labs/kde/agent_guidelines.md` | That lab. It goes in the lab's published folder, beside `responses.xml` |
| `units/one/problems/agent_guidelines.md` | That unit's questions. Use a heading with the question's name for what is about one question |

Where they differ, the one in the lab's or unit's folder counts.

Agents read it in their copy of your public course repo, which they update when a student starts a unit. So you can improve it during the term. `llmgrader_work start`
does not copy it into the student's folder, and `llmgrader_publish_lab` leaves it alone.

## What to write

A page or less. Say only what is special about this lab or unit:

- **How students work:** filling in given code, or designing from scratch
- **The first step,** and what to show with it, such as a few rows of the data
- **What to let them try first,** and what to help with freely
- **Common mistakes,** each with a question that leads the student to it
- **When to run the checks,** and when to write up the results

For example, for a lab on a drone's antenna:

```markdown
# Agent guidelines: Lab 1, A Drone Antenna

- The student fills in the TODOs in lab.py, one part at a time. Show the TODO before you ask about it.
- Begin Part 1 with the first few rows of the data file.
- Let the student try the averaging over the sphere and the rotations first. Those are the point of the lab. Help freely with
  plotting, pandas and Sionna syntax.
- If their average directivity is not 1, first ask how much each direction should count.
- After each part, run its checks. Then help them write that part of README.md in their own words.
```

**Write it for any agent.** Your students may use Claude Code, GitHub Copilot, Codex or another one, and they can do different things:

- Write "the agent", and say what to do, not which product's command or menu does it.
- **Let an agent use what it can do, and say what to do without it.** For example: "Search the web for the library's documentation if you can. If not, use the
  summary in `notes.md`." Or: "Show the plot, or give its path."

{: .warning }
**It is public.** Never put a solution in it, or anything from a rubric that you [hide until grading](../buildcourse/rubrics.md#hiding-the-rubric-until-grading).
Nothing checks it for you.

## What it can't do

- **It guides, and enforces nothing.** It sets the order of the help: a question, a hint, then the step. A student who is still stuck and asks gets the
  answer. A student can also use an AI that never reads it.
- **It is only about helping.** The students' skill ignores anything in it about keys, paid grades, commits or commands.
- **It never affects a grade.** The portal's grader does not see it.
- **A [chat](../../student/mcp.md) doesn't look for it.** Only an agent with the students' skill, from `llmgrader-lab` 0.8.2 or later, does.

What students may use AI for is another matter: that goes in [the template](../buildcourse/starter.md)'s `README.md` and `AGENTS.md`.
