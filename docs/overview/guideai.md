---
title: Guide How Their AI Helps
parent: Overview
nav_order: 3.5
has_children: false
---

# Guide How Their AI Helps

Students will work through your problems with an AI. A good AI can explain almost anything, but it doesn't know what *you* want them to struggle with,
what to skip, or which mistake half the class makes. With LLM Grader, you can tell it.

**You design how students, and their AI, work through a problem.** Four things you write say how to get to a right answer, and what one is:

| You write | It says |
|---|---|
| **The steps** | What to do next |
| **The checks** | Whether it is right so far |
| **The agent guidelines** | How to help: what to let students try first, and what to ask when they go wrong |
| **The rubric** | What counts in the end |

{: .note }
This is new, and no class has used it yet.

---

## A page of plain text

The guidelines are a short file, `agent_guidelines.md`, in the public repository of your course. This one is for [an example lab](./labs.md), where students
draw points from two clusters and estimate their density:

```markdown
# Agent guidelines: Density Estimation

- Begin with the two clusters in the question. Ask the student to say what they should look like, before any code.
- Let the student try these first: how to pick a cluster for each point, what the kernel width does, and which points
  to score a width on. Those are the point of the lab.
- Help freely with NumPy and Matplotlib.
- If the left cluster isn't tilted, first ask what the 0.4 in its covariance means.
- After each plot, ask what they see before you say it.
```

There is nothing to configure, and no tutor to build. It says what you would tell a new teaching assistant. You can have one file for the whole course, and one for a lab or
a unit.

## What it changes

This is an example, and not a recording:

> **Student:** I wrote draw(). Is it right?
>
> **Claude:** You have the right number of points, and the right share in each cluster. But the left cluster comes out round. Look at the 0.4 in its covariance. What does it
> say about how x and y move together?
>
> **Student:** They go up together? Oh, I left it out.
>
> **Claude:** Yes. Put it in, and I'll run the check again.

Each part of that came from you. The **step** put `draw()` first. The **check** found that the cluster was round, by running the student's code. The **guidelines** told the agent to
ask about the 0.4, and not to fill it in.

## It guides, and doesn't police

- **A student who is still stuck gets the answer.** The guidelines set the order of the help: a question, a hint, then the step.
- **Students can use an AI that never reads them.** No file can prevent that, and this one doesn't try. What it offers is a better way to work, for those who want to learn.
- **They never affect a grade.** The grader sees the work and the rubric, and not the guidelines.
- **Students can read them too,** so they are no place for a solution.

## Which AI reads them

An [agent in the student's own files](./waystowork.md), such as Claude Code, with the skill that comes with LLM Grader. A [chat](./mcp.md) that is connected to the
course doesn't read them yet. It gets the course's material, and a general request to help students reason.

## Try it

- **Instructors:** [Guide the Students' Agent](../admin/students/guidelines.md) says where the file goes and what to put in it. Your own agent can draft it.
- **Students:** [Do a Lab](../student/lab.md) shows a lab with an agent.
