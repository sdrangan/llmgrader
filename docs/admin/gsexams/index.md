---
title: Grading Scanned Exams
parent: Administrator Guide
nav_order: 5.5
has_children: true
---

# Grading Scanned Paper Exams

Students sit a paper exam that you printed from a unit file. You scan the
papers into Gradescope as usual. LLM Grader then grades every question
against the unit's own rubric, the same way the portal grades a typed
answer. The grades and feedback go back to students through a second
Gradescope assignment.

{: .warning }
This is new. Parsing has been tested on synthetic scans, and grading and
release have been tested with a stand-in grader. Neither has yet been run on
a real class's exam. Check each step's output before going on to the next.

## Terms

| Term | What it is |
| --- | --- |
| **Gradescope exam assignment** | The Exam/Quiz assignment you scan the papers into. It is used only for scanning; its export is the input to everything below. |
| **Cover stripper** | `llmgrader_exam strip`. It removes the cover sheet, so the scans that follow carry no name, and it writes the private list mapping anonymous ids to students. |
| **LLM exam parser** | `llmgrader_exam split`. It splits each anonymous scan into one set of pages per question. Which page is which is found by matching the print; where each answer is, by one cheap model call per exam. |
| **LLM exam grader** | `llmgrader_exam grade`. It grades each question's pages with a model, then collects the grades into one **feedback submission** per student. |
| **GS exam feedback assignment** | A Gradescope *programming* assignment that receives the feedback submissions and shows each student their grades and feedback. |

## Why a second Gradescope assignment

Gradescope cannot import grades or comments into an Exam/Quiz assignment.
A programming assignment, though, shows whatever its autograder writes. So
the grades go to a programming assignment, and the exam assignment is used
only for scanning.

## The process

```
 1. Print     create_qfile --print exam --duplex      the exam and its page map
 2. Scan      Gradescope exam assignment               as usual
 3. Export    Gradescope: Export Submissions           one PDF per student
 4. Strip     llmgrader_exam strip                     no name past this point
 5. Split     llmgrader_exam split                     pages per question (under a cent an exam)
 6. Grade     llmgrader_exam grade                     the main cost
 7. Review    llmgrader_exam review                    every grade, riskiest first
 8. Release   llmgrader_exam release                   one signed zip per student
 9. Upload    GS exam feedback assignment              students see their feedback
```

| Steps | Page |
| --- | --- |
| 1–2 | [Creating and Scanning the Exam](./create.md) |
| 3–5 | [Parsing the Exams](./parsing.md) |
| 6–9 | [Grading and Returning Feedback](./grading.md) |

## Key features

- **Anonymous from the start.** Names, SIDs and emails come from the
  Gradescope export's metadata file, never from the cover page. The cover
  page is dropped without being read, and no model sees a name.
- **Pages are matched, not counted.** Students add paper, write on the backs
  of pages, and sometimes get scanned out of order. The parser matches every
  scanned page to the template page it was printed from, using the printed
  text, and flags anything unusual.
- **The portal's own grader and rubrics.** Each question is graded by the
  same code that grades typed answers on the portal, against the same
  rubric, using the question's `preferred_model`.
- **Rerunnable and cost-capped.** `--dry-run` estimates the cost without
  spending anything. A rerun grades only what is still missing, and
  `--max-calls` refuses a run larger than you expect.
- **Feedback students can read.** Each problem appears as a card with the
  score, a summary, every rubric item with its evidence, and the student's
  own pages shown inline.
- **Signed and bound to the student.** A feedback submission is signed, and
  the autograder checks that it is for the student who submitted it and for
  this exam. A made-up or misdirected file is refused.

## What is still done by hand

| Step | Why it's manual |
| --- | --- |
| Scanning into the Gradescope exam assignment | Unchanged from a normal paper exam. |
| Exporting the submissions from Gradescope | One click, from the exam assignment's **Review Grades** page. |
| Reading the review page | You decide which grades to check, and regrade or adjust them. |
| Uploading each student's zip to the GS exam feedback assignment | Gradescope has no bulk upload of submissions on a student's behalf. You upload each zip to its student, one at a time, from **Manage Submissions**. |
| Correcting a wrong grade | A point adjustment on the feedback assignment's manual **Adjustment** question. Regrade requests land there too. |
| Publishing grades | As for any Gradescope assignment. |

Setting up the GS exam feedback assignment is also manual, once per exam.

## Privacy

- **Where names are kept.** The only file with names is
  `<work>/private/roster_map.csv`, written by the cover stripper from the
  export's metadata. It is read only when the feedback zips are written.
  Everything else in the work directory is labelled by anonymous ids such
  as `x3f9a21`.
- **What the model sees.** Two kinds of call, both after the cover is gone.
  The split shows the model every non-blank page of one exam with the
  problems' statements, to sort the answers. Grading shows it one problem's
  pages with that problem's question, solution and rubric. The pages go to
  OpenAI through your API key, as portal grading does. Neither call sees a
  name, SID or email, and the cover page is never sent.
- **What anonymity cannot cover.** The cover stripper removes the cover. It
  cannot remove a name that a student writes on an inner page.
- **What the parser refuses.** If a scan's cover page cannot be found, that
  student is refused and no anonymous file is written for them, because the
  scan's first page might still carry a name.
- **Keep the work directory private.** Put it outside any git repository:
  the anonymous scans are still students' work, and `private/` holds the
  roster. Steps 3 and 4 run entirely on your machine; step 5 sends the
  pages after the cover to the model, as grading does.
- **The feedback zips carry identity.** Each zip names its student, because
  the autograder needs that to check it is uploaded to the right account.
  The autograder removes that block before Gradescope displays anything.
- **No portal records.** Grading writes no submission rows to the portal's
  database.

## Install

The scripts need a few extra libraries (PyMuPDF, NumPy, Pillow, PyYAML).
Install them once, in the environment where LLM Grader is installed:

```
pip install -e ".[exams]"
llmgrader_exam --help
```
