---
title: Gradescope Integration
parent: Overview
nav_order: 4
has_children: false
---

# Gradescope Integration: Homework and Exams

LLM Grader keeps no gradebook of its own. Gradescope stays your gradebook, and
both homework scores and exam grades arrive there as ordinary Gradescope
assignments, so regrade requests, extensions, late penalties and the export to
your registrar all work the way they already do.

- **Homework**: students have their answers graded as often as they
  like, then upload one file to a Gradescope programming assignment that
  records the score.
- **Paper exams**: you scan into Gradescope as usual, LLM Grader grades the
  scans on your computer, and the feedback goes back to Gradescope.

In both, the Gradescope autograder runs no model. It reads a result LLM Grader
already produced and checks that it is genuine.

---

## Homework

<img src="../images/overview/gs_homework_flow.svg" alt="A student answers on the LLM Grader portal and gets rubric feedback in seconds, trying again as often as needed; when done, downloads a signed submission from the Dashboard and uploads it to a Gradescope programming assignment, whose autograder checks it without a model and records the score in the gradebook. The instructor builds the autograder once per unit." width="100%">

1. **Students practice on the portal.** They answer, read the feedback, and try
   again until they are satisfied. See
   [Homework with Instant Feedback](./homework.md).
2. **They download a submission.** The portal's dashboard lists their score on
   every problem in the unit. **Download submission** saves one zip with the
   results, any photos they attached, and a readable copy for a human grader.
   Students who work [in their own files or with an agent](../student/) get
   the same kind of zip from `llmgrader_work submit`, or by asking the agent.
3. **They upload it to Gradescope.** The unit's programming assignment has an
   autograder that LLM Grader builds from the unit file with one command. It
   posts the score the dashboard showed, problem by problem, and the zip stays
   in Gradescope for you to open.

What the autograder checks:

- **The signature.** With signing turned on for the unit, the portal signs each
  submission, and the autograder refuses one that was edited or written by
  hand. A student cannot upload a score of their own making.
- **The course.** If your portal serves more than one course, the autograder
  can refuse a file from the wrong one.

Only the problems you mark as required go into the submission, so students can
practice the rest without it counting.

You build each unit's autograder once, before the unit opens. You can test it
without answering anything by hand: the grading tests can write the same
submission file a student would download. The steps are in the administrator
guide, [Homework in Gradescope](../admin/gradescope/index.md).

---

## Paper exams

LLM Grader fits around the way paper exams already run in Gradescope. You scan
the papers into a Gradescope exam assignment as usual. LLM Grader grades them on
your computer. Students then see their scores and feedback in Gradescope.

[Grading Handwritten Paper Exams](./paperexams.md) shows the grading itself, with
a worked example. This section shows how the scans and the feedback move between
the two systems.

{: .note }
This has been run end to end on one real class's final: 26 exams parsed,
graded, released and uploaded to Gradescope.

### The flow

<img src="../images/gsexams/gs_flow.svg" alt="Paper exam, scanned into a Gradescope exam assignment; exported to LLM Grader on your computer, which removes the covers, splits by question and grades with AI, while you check the split and review the grades; signed feedback files are uploaded to a Gradescope feedback assignment, where students see their cards" width="100%">

The exam travels in a U:

1. **Into Gradescope.** Students write the exam on paper, and you scan it into a
   Gradescope **exam assignment**, exactly as you do today. Nothing changes in the
   exam room or at the scanner.
2. **Down to your computer.** You export the submissions from Gradescope: one
   PDF per student, and a metadata file with the roster.
3. **Through LLM Grader.** It removes the cover pages, so nothing after this
   carries a name, splits each exam into one set of pages per question, and grades
   each answer against your rubric. You check the split and review the grades
   along the way.
4. **Back up to Gradescope.** LLM Grader writes one signed feedback file per
   student and uploads each to its student in a second Gradescope assignment,
   the **feedback assignment**, through Gradescope's own page in a browser
   window you log in to. You publish, and students see one card per problem.

### Why two Gradescope assignments

Gradescope cannot import grades or comments into an exam assignment. A
*programming* assignment, though, displays whatever its autograder writes. So
the exam assignment is used only for scanning, and the grades and feedback go
back through a programming assignment whose autograder shows the cards.

The feedback assignment's autograder runs no model and grades nothing. Before it
shows a student anything, it checks three things:

- the file's signature, so a student cannot upload a score of their own making;
- that the file is for the student Gradescope says submitted it, so a file
  uploaded to the wrong account shows nothing and scores 0;
- that it is for this exam.

### What you do, and what is automated

| You | LLM Grader |
| --- | --- |
| Write the exam as a unit file: questions, solutions, rubrics. A coding agent can draft it with you. | Prints it with a cover page and answer pages, and a template that records which page is which. |
| Give the exam and scan it into the Gradescope exam assignment. | |
| Export the submissions from Gradescope. | Removes the cover pages. Matches every scanned page to the page it was printed from, even when students add paper or pages are scanned out of order. |
| Check the split on a review page. | |
| Grade one problem on a few exams and read the cards. Adjust the rubric if a grade looks wrong. | Grades with the same code and rubric format as the portal's homework, and regrades only what a rubric change affects. |
| Approve, then grade everyone. | Writes one signed feedback file per student, named for the student. |
| Set up the feedback assignment once per exam. | Builds its autograder. |
| Log in to Gradescope in the upload window, and check the first student's upload. | Uploads every student's file to that student, then reads back each score and lists any that differs. |
| Publish grades. | |

### After release

- **Correcting a grade.** The feedback assignment has a manual question named
  *Adjustment*, worth 0 points. A wrong grade is corrected there with a point
  adjustment, in Gradescope.
- **Regrade requests** land on that question too, so students use Gradescope's
  regrade flow as for any assignment.
- **Totals** are also written to a private CSV on your computer, by name.

### Limits

- **Uploading drives Gradescope's web page.** Gradescope has no other way to
  upload on a student's behalf, so the upload command does what you would do on
  **Manage Submissions**, one student after another, in a window you can watch.
  If Gradescope changes that page, the command stops at the step that changed
  until it is updated. Uploading by hand always works: each file is named for
  its student.
- **Two assignments for one exam.** The grade lives on the feedback assignment;
  the exam assignment holds only the scans.
- **Setup is once per exam.** The feedback assignment and its autograder are
  made for each exam.

The step-by-step setup is in the administrator guide,
[Grading and Returning Feedback](../admin/gsexams/grading.md).
