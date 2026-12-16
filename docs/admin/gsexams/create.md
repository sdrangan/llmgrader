---
title: Creating and Scanning the Exam
parent: Grading Scanned Exams
nav_order: 1
---

# Creating and Scanning the Exam

This page covers everything before LLM Grader reads a single scan:
- printing the exam from its unit file;
- checking which page belongs to which question;
- setting up the Gradescope exam assignment;
- scanning the papers.

## Ask the agent

> Print exams/final/final.xml as an exam for duplex printing and show me its
> page map.

The agent runs `create_qfile` and `llmgrader_exam pagemap` and shows you
which printed pages belong to which problem. There is no skill for this
step; the commands below are all it needs. Setting up the Gradescope
assignment and scanning are yours.

## Where it stops for you

1. **The page map**: each problem's printed pages -- you compare them with
   the printed exam before it is copied. Every later step relies on them.

## Doing it by hand

### 1. Write the exam and print it

An exam is a unit file with a `<print>` block, printed with
`create_qfile --print`. [Printing a Unit as an Exam](../buildcourse/print.md)
describes the block and the command. For an exam that LLM Grader will grade:

- **Print with `--duplex`:**

  ```
  create_qfile --input <unit> --print exam --duplex
  ```

  This writes three files beside the unit:

  | File | Use |
  | --- | --- |
  | `..._exam.pdf` | **Print this one**, one-sided. |
  | `..._exam_duplex.pdf` | The Gradescope template, with a blank page after every page for the backs (see [Double-sided scanning](../buildcourse/print.md#double-sided-scanning-for-gradescope)). LLM Grader also matches the scans against it. |
  | `..._exam_pagemap.json` | Which template page belongs to which question. |

- **Tell students the cover page is not graded.** Put this in the title
  page's `<instructions>`:

  ```xml
  <item>Do not write any solutions on this cover page. For privacy, it will
        be removed prior to grading.</item>
  ```

  The cover sheet, front and back, is dropped before anything is graded.

- **Give students extra pages** (`extra_pages="1"` or more on the `<print>`
  block) rather than letting them bring their own paper. Extra pages are
  printed and recognized; paper a student adds is only flagged.

- **Don't change the question text after printing.** The rubric and the
  solution can still change, because neither is printed. But the question
  text, a figure's size or the `<print>` settings can move a problem to a
  different page, and the scans would no longer match the template.

### 2. Check the page map

```
llmgrader_exam pagemap --unit <unit> --template <..._exam_duplex.pdf>
```

This prints every problem and its pages:

```
final_exam_pagemap.json: 32 pages
  Problem 1, Critical path: template pages [3, 4, 5, 6] (pages 2-3)
  Problem 2, ...
  cover [1, 2], extra [31, 32]
```

The *template pages* count every page of the duplex PDF, blank backs
included. The *pages* in parentheses are the *Page n of N* numbers printed on
the paper. Check them against the printed exam: each problem's first and
last page, and the extra pages at the end.

The command also writes `..._exam_pagemap.json` if it is missing, for
example for an exam printed before `create_qfile` wrote one.

#### An exam that has already been printed

The template has to be the exam *as printed*. If the unit file has changed
since then, rebuild the template from the version you printed:

```
git log -- <unit>                              # find the commit you printed from
git show <commit>:<unit> > printed.xml
create_qfile --input printed.xml --print exam --duplex
```

Then open the template beside one scanned exam and check that each problem
starts on the same page in both.

### 3. Create the Gradescope exam assignment

Create an **Exam / Quiz** assignment in Gradescope and upload
`..._exam_duplex.pdf` as its template. For the steps, see Gradescope's own
guides at [guides.gradescope.com](https://guides.gradescope.com), under
creating an Exam/Quiz assignment.

You don't need to grade in this assignment. It is used only to scan the
papers and match them to students. You only need to mark question regions
if you also want to grade by hand there. In that case, include the back of
each answer page in its question's region (see
[Double-sided scanning](../buildcourse/print.md#double-sided-scanning-for-gradescope)).

### 4. Scan the papers

- Scan **double-sided**, so writing on the backs is captured.
- Upload the scans to the exam assignment and let Gradescope split them into
  one submission per student, as described in its guides on managing
  scanned submissions.
- **Match every submission to a student.** LLM Grader takes each student's
  name, SID and email from this match, never from the cover page. A
  submission left unmatched is refused at the next step.

The export wraps each scan in two pages of Gradescope's own: a summary page
at the front, with the student's name and score, and an empty page at the
back. LLM Grader finds and drops them; see
[Gradescope's added pages](./parsing.md#2-strip-the-covers).

Next: [Parsing the Exams](./parsing.md).
