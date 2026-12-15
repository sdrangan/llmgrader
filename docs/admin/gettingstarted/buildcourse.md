---
title: Start Your Course
parent: Getting Started
nav_order: 3
has_children: false
---

# Start Your Course with an Agent

This page builds a course of your own with a coding agent: first a skeleton
with every unit empty, then one unit from homework you already have, then a
preview on your laptop. You describe what you want, and the agent writes the
XML, checks it and builds the package. It stops at each decision that's
yours.

Each step gives the prompt to type, what the agent comes back with, and what
you decide. The prompts are examples, so write them in your own words. The
agent works from LLM Grader's
[course-authoring skill](../agent/skills.md), which loads when your request
matches it.

You need the items in [What You Need](./requirements.md): an OpenAI key only
for the last step, and an agent. The guide assumes Claude Code in VS Code
([Setting Up an Agent](../agent/setup.md) covers others). To do all of this
without an agent, see [Writing a Course by Hand](../buildcourse/byhand.md).

---

## 1. Set Up (Once)

These few commands are the only ones you type yourself. If you did the
[Quickstart](./quickstart.md), you already have the first two.

1. **Install LLM Grader** in a virtual environment. Clone it beside where your
   course will live:

   ```bash
   git clone https://github.com/<your-github-user>/llmgrader.git
   cd llmgrader
   python -m venv .venv
   source .venv/bin/activate        # Windows: .\.venv\Scripts\Activate.ps1
   pip install -e .
   cd ..
   ```

2. **Make the course folder** next to it, as its own git repository, and set
   it up for the agent:

   ```bash
   mkdir robotics && cd robotics
   git init
   llmgrader_agent_setup --init
   ```

   `--init` installs the skills into `.claude/skills/`, adds the build output
   to `.gitignore`, and lets the agent run the free checking commands without
   asking you each time (`.claude/settings.json`). Commit all three with the
   course.

3. **Open the course folder in VS Code, with `llmgrader` beside it**: open
   `robotics`, then **File → Add Folder to Workspace...** and add `llmgrader`.
   The agent then reads the schemas and working examples there. Make sure
   VS Code's terminal uses the environment from step 1. Then open Claude Code.

```
repos/
├── llmgrader/      ← the application: you pull updates into it, never edit it
└── robotics/       ← your course: everything below happens here
```

## 2. Create the Skeleton

> Create a skeleton LLM Grader course for my undergraduate robotics course,
> Spring 2027. I'll fill in the units one at a time.

The agent proposes before it writes anything:

- the course **name** students see and the **semester**;
- the **course id**: a short, lowercase name such as `robotics`;
- a **list of units**. If you named only a subject, it suggests one, so check
  it against your syllabus;
- the folder layout.

**What you decide: the course id.** It's the one permanent choice. It ties the
course to every submission and to every student's saved work, and it can't
be renamed later. Keep the term out of it, so a corrected package you upload
mid-semester lands on the same course
([The Course Id](../buildcourse/pkgconfig.md#the-course-id)). Names and the unit
list can change any time.

An exchange looks like this:

> **Agent:** Here's what I'd create. Name: *Introduction to Robotics*;
> semester: *Spring 2027*; course id: `robotics` (permanent: it can't be
> renamed later). Units: 1 Rigid-Body Motion, 2 Forward Kinematics, 3 Inverse
> Kinematics, 4 Jacobians, 5 Dynamics, 6 Control, 7 Motion Planning. One
> folder per unit under `units/`. Shall I go ahead?
>
> **You:** Call it *ME 4510: Robotics*, and merge 5 and 6 into one unit,
> "Dynamics and Control". Otherwise go ahead.

It then writes `llmgrader_config.xml` and one empty unit file per unit, and
checks the course with `llmgrader_validate`. Each empty unit is reported as
"no questions yet". That's expected: a unit appears on the portal once it has
a question, so you can fill them in any order through the semester.

## 3. Fill a Unit from Your Homework

Put the homework and its solutions anywhere in the course folder, such as
`homework/hw1.pdf` and `homework/hw1_soln.pdf`. PDF, LaTeX, Markdown or Word
all work. Then:

> Write unit 1 from homework/hw1.pdf and homework/hw1_soln.pdf.

The agent reads them and proposes the whole unit before writing any XML: one
row per problem, with what it asks, its parts and points, **partial credit or
pass/fail**, and the grading-model tier.

> **Agent:**
>
> | Problem | Asks | Parts, points | Credit | Tier |
> | --- | --- | --- | --- | --- |
> | 1 | Rotation matrices: write R(θ), compose two | (a) 4, (b) 6 | partial | simple |
> | 2 | Homogeneous transform of a point | (a) 8, (b) 7 | partial | simple |
>
> In 2(b) your solution says to carry forward an error from (a); I'll put
> that in the grading notes. Go ahead?
>
> **You:** Yes. In 1(b), they must actually multiply the matrices: quoting the
> angle-addition formula isn't enough.

**What you decide:** the points, partial credit or pass/fail, and anything
the solution doesn't say about how to grade. A problem whose answer is a
drawing or a file gets flagged, and you choose how students submit it.

Then it drafts the questions, solutions and rubrics, validates them and shows
you the result. **Read the rubric.** It's the one part only you can judge.
The grading model leans on each rubric item's short label (`display_text`).
So a label like "Correct rotation matrix" can be awarded to an answer that
merely contains a matrix. A good label names the evidence, such as "Sine
signs in the right places". See [Rubrics](../buildcourse/rubrics.md). Ask for
changes the way you'd ask a TA:

> In problem 2, split the translation item: 2 points for the column, 1 for
> the bottom row.

## 4. Preview and Grade It Yourself

> Build the package so I can preview it.

The agent runs `create_soln_pkg` and gives you two ways to look:

- **HTML** of the unit, with solutions, to open in a browser. Check the math
  and the figures, which the agent can't see.
- **The portal on your laptop.** From the `llmgrader` folder, run this
  yourself: the agent doesn't start servers.

  ```bash
  python run.py --soln_pkg ../robotics/soln_package
  ```

  Open <http://127.0.0.1:5000/>, add your OpenAI key under
  **File → Preferences**, and answer your own questions.

Answer **badly on purpose**. That tells you more about a rubric than reading
it does:

- a right answer with one step missing: does the right item fail?
- a right answer by a different valid method: does it still get full marks?
- the classic wrong answer: does it lose the points you expect?

When something scores wrong, tell the agent what you answered and what you
expected. It changes the rubric and shows you the diff.

## 5. Keep Going

Each unit after that is the step 3 prompt again. Other things you can ask:

| You want | Ask, for example | It stops |
| --- | --- | --- |
| Another unit | "Write unit 4 from hw4.pdf and its solutions." | with a proposal, then with the draft |
| One new question | "Add a 10-point partial-credit question on Jacobian singularities to unit 4, parts (a) and (b)." | with a proposal |
| A fix | "In unit 2, the rubric for 3(b) gives credit for the wrong sign. Fix it." | with the diff |
| A figure | "Add figs/arm.png to the solution of unit 3, question 1." | with the diff |
| A check of everything | "Check the whole course and build the package." | with the package path |
| Rubric tests | "Write grading tests for unit 1: a right answer, a typical mistake and an incomplete one." | before any paid run ([Testing Your Grading](../buildcourse/gradetests.md)) |
| A commit | "Commit the unit 1 work." | the agent commits only when asked |

The agent stops by itself **before anything that costs money** (grading
calls, which it estimates first with a free dry run) and **before anything
that reaches students** (you upload the package). See
[Authoring with an Agent](../buildcourse/agent.md#where-it-stops-for-you).

When the course is ready for students, go to [Deploying the App](../deploy/)
and [Uploading the Package](../buildcourse/upload.md).
