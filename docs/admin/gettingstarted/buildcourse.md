---
title: Start Your Course
parent: Getting Started
nav_order: 2
has_children: false
---

# Start Your Course with an Agent

This page builds a course of your own with a coding agent: the setup, a
skeleton with every unit empty, one unit from homework you already have,
and a preview on your laptop. You describe what you want, and the agent
writes the XML, checks it and builds the package. It stops at each decision
that's yours.

Each step gives the prompt to type, what the agent comes back with, and what
you decide. The prompts are examples, so write them in your own words.

You need the items in [What You Need](./requirements.md). The API key is needed
only for the preview, in step 4. To do all of this without an agent, see
[Writing a Course by Hand](../buildcourse/byhand.md).

---

## 1. Start

Make an empty folder to hold your courses (`repos/`, say), start a Claude
Code session in it -- in the desktop app, pick the folder from the menu under
the message box -- and type one sentence:

> Set up a robotics course using llmgrader (github.com/sdrangan/llmgrader).

The agent reads LLM Grader's setup guide, then asks before it does anything:

- the **course material** you already have -- homework, solutions, slides --
  and where it is;
- whether you already have a **course repository** or an LLM Grader
  **portal** (you don't need a portal to start: everything up to step 4 runs
  on your laptop);
- the course **number, title and term**.

Then it builds [your workspace](./workspace.md): it clones LLM Grader,
installs it (saying which Python environment first), makes the course
folder as its own git repository, and installs the skills there. It stops
before creating anything on GitHub. You can carry on in the same session.
Later sessions start in the course folder
([why](./workspace.md#work-in-the-course-folder)).

The agent works from a guide written for it,
[The Agent's Setup Guide](../agent/start.md), which you can read to see
exactly what it was told.

**Want to see a finished course first?** Ask:

> Show me the example course that ships with LLM Grader.

The agent runs the portal on your laptop with the example course -- in the
desktop app it can open it beside the conversation; elsewhere it gives you
one command to run. The example has three units, including a question with partial credit, a
figure and feedback-only rubric items. Add your API key under
**File → Preferences** and grade an answer or two, then open
`example_repo/unit1/calculus.xml` in `llmgrader` to see the question,
solution and rubric you just used. That file is the whole content format.
You won't usually write it yourself, but reading one makes reviewing the
agent's easier.

## 2. Create the Skeleton

If you began with step 1, the agent moves on to this once you've answered its
questions. In a course folder that is already set up, ask for it directly:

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
- **The portal on your laptop.** In the desktop app, the agent offers to
  start it and open it beside the conversation. Otherwise it gives you the
  command to run from the `llmgrader` folder:

  ```bash
  python run.py --soln_pkg ../robotics/soln_package
  ```

  Open <http://127.0.0.1:5000/>, add your API key under
  **File → Preferences** yourself, and answer your own questions.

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
[Adding and Revising Units](../buildcourse/agent.md#where-it-stops-for-you).

## 6. When You Want Students on It

Up to here, nothing has left your laptop. To put the course in front of
students you need a portal, a small web service on your own Render account,
with Google sign-in. Ask:

> I'd like students to use this course. Help me set up a portal.

If you already have a portal, the agent skips to uploading the course. If you
don't, it creates the portal repository from LLM Grader's template (asking
first), then walks you through the steps only you can do, one at a time: a
Render account, a Google OAuth client, and creating the service. Finally you
upload the course package in the portal's **Manage Courses** -- the agent
gives you the file, and you upload it, since that puts the course in front
of students.

The details are in [Putting It Online](../deploy/) and
[Uploading the Package](../buildcourse/upload.md).

---

## What Next

The course is set up. Where you go from here depends on what you want:

| You want to | Go to |
| --- | --- |
| Write the other units, and make sure they grade fairly | [Developing Your Course](../buildcourse/) |
| Let students use it | [Putting It Online](../deploy/) |
| Let them answer in their own files, or with an agent | [How Students Will Work](../students/) |
| Record homework scores in Gradescope | [Homework in Gradescope](../gradescope/) |
| Grade a paper exam | [Grading Scanned Exams](../gsexams/) |
| Let students' own AI assistants read the course | [Course MCP](../mcp/overview.md) |
| Look up a file format or a command | [Reference](../reference/) |
