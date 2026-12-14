---
title: Grading Scanned Exams
parent: Building a Course Package
nav_order: 5.3
has_children: false
---

# Grading Scanned Paper Exams

Students sit a paper exam printed with `create_qfile --print exam --duplex`
(see [Printing a Unit as an Exam](./print.md)). You scan the papers into
Gradescope as usual. `llmgrader_exam` then grades every question against the
unit's own rubric, the same way the portal grades a typed answer. It returns
the grades and feedback to students through a second Gradescope assignment.

```
Gradescope exam assignment   scan the papers; export the submissions
  llmgrader_exam strip       drop the cover sheets; no name past this point
  llmgrader_exam split       one set of pages per question
  llmgrader_exam grade       the model grades each question (costs money)
  llmgrader_exam review      review.html: every grade, riskiest first
  llmgrader_exam release     one signed feedback zip per student
GS exam feedback assignment  you upload each student's zip; they see their feedback
```

Gradescope cannot import grades or comments into an Exam/Quiz assignment.
A *programming* assignment, though, displays whatever its autograder
writes. So the grades go to a programming assignment, and the exam assignment
is used only for scanning.

{: .note }
Install the extra libraries once: `pip install -e ".[exams]"` (PyMuPDF,
NumPy, Pillow, PyYAML).

---

## 1. Print the exam

```
create_qfile --input exams/midterm.xml --print exam --duplex
```

This also writes `midterm_exam_pagemap.json`, which records which template
page belongs to which question. Keep it beside the `_duplex.pdf`: the parser
reads it rather than guessing. For an exam printed before the page map
existed, build it from the template:

```
llmgrader_exam pagemap --unit exams/midterm.xml --template exams/midterm_exam_duplex.pdf
```

Put *"Do not write any solutions on this cover page. For privacy, it will be
removed prior to grading."* in the title page's instructions. The cover is
the one page that is never graded.

## 2. Scan, and export from Gradescope

Scan into the Gradescope exam assignment as usual. Then use **Export
Submissions**: you get one PDF per student and `submission_metadata.yml`.
Unzip it somewhere private.

## 3. Strip the covers

```
llmgrader_exam strip --export <export dir> --unit exams/midterm.xml \
    --template exams/midterm_exam_duplex.pdf --work midterm_work
```

For each student this writes `anon/<id>.pdf`, the scan without its cover
sheet. It also adds a row to `private/roster_map.csv`, which maps the
anonymous id to the student's name, SID and email. **Identities come from the
export's metadata; the cover page is never read.** Keep `private/` private:
nothing else in the work directory carries a name.

The scanner adds one page at the front and one at the back
(`--scanner-lead`, `--scanner-trail`). The cover itself is *found*, by
matching the scan against the template, and everything up to it is dropped.
If no page matches the cover, that student is refused and named, and no
anonymous file is written for them: a scan whose cover cannot be found may
still have a name on its first page.

## 4. Split into questions

```
llmgrader_exam split --work midterm_work
```

Every scanned page is matched to the template page it was printed from, by
its print. Students' writing doesn't get in the way. The order of the exam
tells apart pages that look alike, such as two answer pages.

| On the scan | Where it goes |
| --- | --- |
| A printed page | Its question, always, even blank. |
| The back of a page, with writing on it | With its front. A blank back is left out. |
| Paper the student added | With the page before it, **flagged**. |
| A sheet scanned out of order | Placed by its print, **flagged**. |
| A missing page | **Flagged** on its question. |
| Writing on the extra pages | **Flagged** on every question; `--extra attach` also gives those pages to every question. |
| No writing on a question at all | **Flagged** as a blank answer. |

Each question's pages are written as `split/<id>/q<n>.pdf` and as PNG images
(`--dpi`, default 110).

## 5. Grade

```
llmgrader_exam grade --work midterm_work --dry-run    # free: counts calls, estimates cost
llmgrader_exam grade --work midterm_work              # costs money
```

Each question is graded by the portal's own grader, with the student's pages
as images, against that question's rubric and with its `preferred_model`
(`--model` overrides it). The model sees the pages and a note saying they are
a handwritten scan. It never sees a name.

Grades are saved per student as they finish. A re-run grades only what is
missing, so a stopped run or a failed call costs nothing already paid for.
`--regrade` redoes what is graded, `--question 3` limits the run to one
problem, and `--max-calls` refuses a run larger than you expect.

## 6. Review

```
llmgrader_exam review --work midterm_work
```

`review.html` lists every grade by anonymous id, one section per problem. Each
entry shows the score, the summary, every rubric item with its evidence, and
the student's pages as thumbnails. The riskiest come first:

- failed calls;
- answers the parser flagged;
- blank answers.

Re-grade what needs it with `grade --regrade --only <id> --question <n>`.

## 7. Release, and upload

```
generate_signing_keys                    # once; keep LLMGRADER_PRIVATE_KEY secret
llmgrader_exam release --work midterm_work
```

This writes `feedback/<Last>_<First>_<SID>.zip` for each student, and
`feedback/scores.csv` with every total. A student with any question not
graded is refused and named; releasing part of an exam would show a score
that is not theirs.

**Set up the GS exam feedback assignment once per exam:**

1. Create a **Programming Assignment**, worth the exam's total.
2. Build its autograder and upload `autograder.zip`:

   ```
   build_autograder --exam-feedback --exam-id midterm_f2026
   ```

   It checks three things before showing a student anything: the feedback's
   signature, that it is for the student Gradescope says submitted, and that
   it is for this exam. Students can submit to the assignment too. Without the
   signature, anyone could upload a score of their choosing. Without the
   student check, a signed file could be uploaded to a classmate's account.
3. Turn on **manual grading**. Add a question **Adjustment** worth 0 points,
   and in its rubric settings turn off the score floor and ceiling. Correct a
   wrong grade there with a point adjustment; regrade requests land there
   too.

Then, on **Manage Submissions**, upload each student's zip *to that student*.
The file name says who it belongs to. Each problem shows as a card with the
score, the summary, each rubric item with its evidence, and the student's own
pages. The cards appear when you **publish grades**.

---

## Trying it first

`llmgrader_exam synth` writes a synthetic export: four made-up students, no
real work, with the cases the parser has to handle. One student leaves an
answer blank, one writes on a back, one adds a sheet, and one is scanned
skewed. Run the whole pipeline on it with `--dry-run` at the grade step, which
needs no API key:

```
llmgrader_exam synth --unit example_repo/exams/calc_exam.xml \
    --template example_repo/exams/calc_exam_exam_duplex.pdf --out synth_export
llmgrader_exam strip --export synth_export --unit example_repo/exams/calc_exam.xml \
    --template example_repo/exams/calc_exam_exam_duplex.pdf --work synth_work
llmgrader_exam split --work synth_work
llmgrader_exam grade --work synth_work --dry-run
```

The scribbles in a synthetic exam are not legible, so grading one tests
nothing. To see the grader read handwriting, fill in a few copies of
`example_repo/exams/calc_exam.xml` yourself and scan those.

## Limits

- **Two answer pages of the same problem** are identical, so if they are
  swapped, nothing notices. Both go to the right problem anyway.
- **Low-resolution scans** (below about 150 dpi) blur small print, and
  answer pages are then flagged as weak matches. The flag is a warning; the
  routing still follows the exam's order.
- **"Continued on the last page"** is not routed. Writing on the extra pages
  is flagged on every question for you to check, unless `--extra attach`.
