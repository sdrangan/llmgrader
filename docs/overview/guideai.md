---
title: Guide How Their AI Helps
parent: Overview
nav_order: 3.5
has_children: false
---

# Guide How Their AI Helps

Students will work through your problems with an AI. A good AI can explain almost anything, but it doesn't know what *you* want them to struggle with,
what to skip, or which mistake half the class makes. With LLM Grader, you can tell it.

## A real example

In a lab of a wireless course, students load an antenna's electric field, and scale it to show how strongly the antenna radiates in each direction. This is the method that
they fill in:

```python
def scale(self):
    """Scale the fields to directivity"""
    # TODO: Scale the fields E_theta and E_phi so that
    # |C_theta|^2 + |C_phi|^2 is the directivity, in linear scale
    self.C_theta = ...
    self.C_phi = ...
```

You don't need to know antennas to follow this. Look at what the agent does:

> **Student:** I got `self.E_theta` and `self.E_phi`. Where did we discuss how they relate to `C_theta` and `C_phi`? How do I scale them?
>
> **Claude:** It's on slide 40, [Two patterns: V and H](https://sdrangan.github.io/introwireless/units/free-space/index.html#/polarization-patterns). The slide's
> C<sub>V</sub> and C<sub>H</sub> are the lab's `C_theta` and `C_phi`. Both fields are scaled by the same constant:
>
> C<sub>θ</sub> = a E<sub>θ</sub>, &nbsp; C<sub>φ</sub> = a E<sub>φ</sub>
>
> To find *a*, you need the average intensity over the sphere. The tempting line is `U_avg = U.mean()`, which counts every entry in your table equally. Before you use it,
> compare two rows, each with 180 points: one next to the pole, and one at the horizon. **Which row covers more of the sphere, and how should that change your average?** If you
> get stuck, [slide 32](https://sdrangan.github.io/introwireless/units/free-space/index.html#/steradians) has the idea.

This is shortened from a real answer, which Claude Code gave to the instructor, who was trying the lab as a student.

- **It answers the question,** with a link to the slide from class.
- **It connects the slide's symbols** to the names in the lab's code.
- **It leaves the one idea that matters to the student:** rows near the pole cover less area. It's the reason that Greenland looks too big on a flat map.
- **It says where to look** if the student is stuck.

The links come from the [course's own slides](./mcp.md), which the agent can search. Where to stop, and what to ask, is something that you can guide.

## What you write

**You design how students, and their AI, work through a problem.** Four things you write say how to get to a right answer, and what one is:

| You write | It says |
|---|---|
| **The steps** | What to do next |
| **The checks** | Whether it is right so far |
| **The agent guidelines** | How to help: what to let students try first, and what to ask when they go wrong |
| **The rubric** | What counts in the end |

{: .note }
This is new, and no class has used it yet.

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

If the student leaves out the 0.4, the lab's **check** finds that the cluster is round, and the **guidelines** have the agent ask about the 0.4, and not fill it in.

There is nothing to configure, and no tutor to build. It says what you would tell a new teaching assistant. You can have one file for the whole course, and one for a lab or
a unit.

## It guides, and doesn't police

- **A student who is still stuck gets the answer.** The guidelines set the order of the help: a question, a hint, then the step.
- **Students can use an AI that never reads them.** No file can prevent that, and this one doesn't try. What it offers is a better way to work, for those who want to learn.
- **They never affect a grade.** The grader sees the work and the rubric, and not the guidelines.
- **Students can read them too,** so they are no place for a solution.

## Which AI reads them

An [agent in the student's own files](./waystowork.md), such as Claude Code, GitHub Copilot or Codex, with the skill that comes with LLM Grader. A [chat](./mcp.md) that is connected to the
course doesn't read them yet. It gets the course's material, and a general request to help students reason.

## Try it

- **Instructors:** [Guide the Students' Agent](../admin/students/guidelines.md) says where the file goes and what to put in it. Your own agent can draft it.
- **Students:** [Do a Lab](../student/lab.md) shows a lab with an agent.
