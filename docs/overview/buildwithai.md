---
title: Build Your Course with AI
parent: Overview
nav_order: 1
has_children: false
---

# Build Your Course with AI

You describe the problem you want. A coding agent, such as Claude Code, writes
it in LLM Grader's course format: the question, a worked solution, figures, and
the rubric the grader will use. It checks what it wrote, shows you, and changes
it until you are happy. Then it can have an AI take the problem blind, before
your students do, to find the places where the question or the rubric reads
the wrong way.

You stay the author. The agent stops for you before anything costs money,
before anything reaches students, and at every decision about what a question
asks or what earns credit.

---

## One problem, start to finish

This is how the double-integral problem used throughout these pages was made,
in one conversation with Claude Code in the course's folder.

1. **You:** "Add an exam problem on double integrals where the student has to
   sketch the region. Make it one that can't be done without reversing the
   order."
   *It proposes before writing anything: ∫₀¹∫ᵧ¹ e^(x²) dx dy, which has no
   elementary antiderivative in the order given; parts for the sketch,
   reversing the order, and evaluating; partial credit; a standard grading
   model. It waits for your OK.*

2. **You:** "Good, but drop the separate part on reversing. If a student finds
   another way, that's fine."
   *It writes the question, the solution, the rubric and the grading notes,
   checks the file against LLM Grader's format, and shows you the rubric. The
   setup item now accepts any correct method, and the notes say the sketch is
   graded from the drawing itself.*

3. **You:** "Draw the true region for the solution in TikZ."
   *It writes the figure, compiles it, and exports it as a PNG, since a
   grading model cannot read a PDF or SVG figure. It adds it to the solution.*

4. **You:** "Have an AI take it blind, three times, and grade the answers."
   *It quotes the cost, about 7 cents, and waits. A model answers from the
   question text alone, with no solution and no rubric; then the grader grades
   each answer against your rubric.*

5. **You:** "Build the course package."
   *It builds it and gives you the file. Uploading it to the portal is yours.*

### What came out

The question and the worked solution, with the figure, as students see them
after the exam:

<img src="../images/overview/build_solution.png" alt="The double-integral question and its worked solution: the region drawn as a shaded triangle below y = x, with the original and reversed integration strips, and the evaluation to (e - 1)/2" width="600" style="border: 1px solid #d0d7de;">

And the rubric, which is what the grader holds every answer to:

| Part | Rubric item | Points |
| --- | --- | --- |
| (a) | The sketch shows the triangle below y = x, on the correct side of the line | 2 |
| (a) | The line y = x and x = 1 or the corners are labeled | 1 |
| (b) | A setup that can be evaluated, with limits that describe the region (any correct method) | 3 |
| (b) | Reduces I to ∫₀¹ x e^(x²) dx | 1 |
| (b) | Substitutes u = x², keeping the factor 1/2 | 2 |
| (b) | Final answer (e − 1)/2 | 1 |

All of it is one file in your course repository,
[`dblint_exam.xml`](https://github.com/sdrangan/llmgrader/blob/main/example_repo/exams/dblint_exam.xml),
next to the figure's TikZ source. Your course is versioned like code: every
rubric change is a commit you can read, review and undo.

---

## Testing the rubric before students see it

A rubric you have only read is a guess about how it grades. LLM Grader gives
you two ways to test it, both run by the agent on request.

**Have an AI take it blind.** A model answers from the question text alone, as
a capable student who has not seen the solution would, and the grader grades
its answers against your rubric. A correct-looking answer that loses points
usually means the question does not ask for what the rubric rewards, or a
rubric item keys on wording rather than substance. Three answers that differ
mean the question can be read more than one way.

On the double integral, all three blind answers scored 10/10: each reversed the
order, kept the 1/2, and reached (e − 1)/2, so the question reads one way. The
run also surfaced a decision that was the instructor's to make. A text-only
model cannot draw, so each answer described the region in words and sketched it
in text, and the grader gave the sketch points for that. On paper that cannot
happen; on typed homework it would, and whether it should is a rubric choice.

**Keep known answers as tests.** You record answers with the grade each should
get, such as "this one drops the 1/2 and should score 7", and rerun them after
every rubric edit or model change. It works like unit tests for code: a change
that breaks a grade you meant to keep shows up before a student sees it.

---

## What you need

- **A coding agent.** Claude Code is recommended; the
  [setup guide](../admin/gettingstarted/agent.md) covers it and others.
- **LLM Grader's agent skills**, installed into your course repository with
  one command, so everyone who clones the course, including your TAs, has them.
  [Agent skills](../admin/gettingstarted/agent.md#llm-graders-skills)
- **An OpenAI API key** for the paid steps: testing the rubric, and grading.
  Writing and checking content costs nothing.

You never have to learn the XML format, but you can read it: it is plain text,
and the agent shows you every change. If you want to see how the pieces fit,
[Under the hood](./architecture.md) explains the course package, the portal,
and where each part runs.
