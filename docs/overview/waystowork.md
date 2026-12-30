---
title: How Students Work
parent: Overview
nav_order: 2
has_children: false
---

# How Students Work

LLM Grader began as a web page. The page is still there, and it is the easiest start. But many students now have an AI agent that can open
files, run commands and talk about both. For them, the agent can be the interface. So the way to work is the student's choice, and what decides
the grade stays the same.

<img src="../images/home/ways_to_work.svg" alt="A student answers on the web page, in their own files, or by talking to their own AI agent. All three go to one grader, with your rubric" width="480">

## The same unit, three ways

- **On the web page.** Read the question, type an answer or attach a photo, and press Grade. It needs only an API key.
- **In their own files.** Each answer is a file in the student's own private repo, in the editor they like. A few commands check it, have it graded
  and make the file for Gradescope.
- **With an agent.** The same files, but the student asks. This is a shortened example, and not a recording:

> **Student:** I'm stuck. How do I start?
>
> **Claude:** The question is z = x y². For ∂z/∂x, treat y as if it were a number, such as 3. Then z is 9x. What is its derivative?
>
> **Student:** Here is my answer. Let's see what the grader says.
>
> **Claude:** The portal gave 2 of 4 points. The derivative in x is right. In the derivative in y, the constant factor x is missing.

Students can also [chat about the course](./mcp.md) with an AI that reads its material. That helps them study, and gives no official grades.

The student guide [compares them](../student/), with the set-up that each needs.

## What stays fixed

| Yours | The student's |
|---|---|
| The questions, solutions and rubrics | The web page, an editor or an agent |
| The grader: the course portal, which works in the same way for all three | Which AI they talk to, and how much |
| Signed grades, which students can't edit | When to stop improving, and which grade to hand in |

You can also [guide how the agent helps](./guideai.md), such as what it lets students try first.

The agent never decides a grade. It sends the work to the portal and shows what comes back.

## What it can't tell you

An agent that explains a problem can also write the answer. The skill that LLM Grader gives it says to help a student who is stuck, and doesn't try to
police them: no instruction file could. A good homework score shows that the student reached a good answer, and not how. See
[Academic Integrity](./academicintegrity.md) for what to do about that.

How much a student learns in any of these ways depends mostly on the student. We don't know yet if one way works better than another.

{: .note }
Working in files, alone or with an agent, is new, and no class has used it yet. The web page has been used for two semesters.

To offer it in your course, see [How Students Will Work](../admin/students/) in the administrator guide.
