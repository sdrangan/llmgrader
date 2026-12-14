---
title: Parsing the Exams
parent: Grading Scanned Exams
nav_order: 1
---

# Parsing the Exams

This page takes you from a Gradescope exam assignment full of scans to one
set of pages per question per student, with no names on them. Nothing here
calls a model or costs money, and nothing leaves your machine.

You will need:

- the exam's **unit file**, for example `exams/final/final.xml`;
- the **duplex template** that the exam was printed from, for example
  `exams/final/final_exam_duplex.pdf` (see step 1);
- the Gradescope exam assignment, with every paper scanned in.

In the commands below, `<unit>` is the unit file, `<template>` is the duplex
template, `<export>` is the unzipped Gradescope export, and `<work>` is a new
working directory.

---

## 1. Make sure you have the template the exam was printed from

The parser finds each question by matching the scans against the template,
page by page. The template has to be the exam as printed: the same
questions, on the same pages.

For an exam you are about to print:

```
create_qfile --input <unit> --print exam --duplex
```

This writes `..._exam_duplex.pdf` and, beside it,
`..._exam_pagemap.json`, which records which template page belongs to which
question. Keep both, and don't edit the unit file's question text after
printing (the rubric and solution can still change).

For an exam that has already been printed, check the template before you
start:

- **If the unit file has changed since you printed,** regenerate the template
  from the version you printed. For example:
  `git log -- <unit>` to find the commit, then
  `git show <commit>:<unit> > printed.xml` and
  `create_qfile --input printed.xml --print exam --duplex`. Changes to the
  rubric or solution don't move anything on the page. Changes to the
  question text, a figure's size, or `<print>` settings can.
- **Open the template beside one scanned exam** and check that each problem
  starts on the same page in both.

## 2. Check the page map

```
llmgrader_exam pagemap --unit <unit> --template <template>
```

This prints the problems and their pages, and writes `..._pagemap.json`
beside the template if it was not there already:

```
final_exam_pagemap.json: 32 pages
  Problem 1, Critical path: template pages [3, 4, 5, 6] (pages 2-3)
  Problem 2, ...
  cover [1, 2], extra [31, 32]
```

The *template pages* count every side of the duplex PDF, blank backs
included. The *pages* in parentheses are the "Page n of N" numbers printed
on the exam. Check them against the paper: every problem, its first and last
page, and the extra pages at the end. If anything is wrong, stop here. The
rest depends on it.

## 3. Export the scans from Gradescope

In the Gradescope exam assignment, go to **Review Grades** and click
**Export Submissions**. Gradescope emails or downloads a zip
(`assignment_<number>_export.zip`). Unzip it **somewhere private**, outside
any git repository. It contains:

- one PDF per student, named by submission id;
- `submission_metadata.yml`, which maps each PDF to the student's name, SID
  and email.

The names come from that file, not from the cover page.

## 4. Strip the covers

Choose a working directory for this exam. Put it next to the export, not in
a repository: it will hold the students' work and the private roster.

```
llmgrader_exam strip --export <export> --unit <unit> --template <template> --work <work>
```

For each student, this writes:

- `<work>/anon/<id>.pdf`, the scan without its cover sheet or the scanner's
  extra pages;
- a row in `<work>/private/roster_map.csv` mapping the anonymous id to the
  name, SID and email from the metadata.

It also writes `<work>/exam.json`, which records the unit, the template and
the page map. That is why the later steps need only `--work`.

Expected output:

```
Anonymized 26 of 26 scans into <work>\anon.
The roster map is <work>\private\roster_map.csv: keep it private.
```

**The scanner's extra pages.** Gradescope's scanning adds one page at the
front of each scan and one at the back, and `strip` drops them. If your
scans differ, pass `--scanner-lead` and `--scanner-trail` with the right
counts (0 for none).

**How the cover is found.** The cover sheet is *found*, by matching each
page against the template's cover. Everything up to and including it is
dropped. The output warns you, naming the student's anonymous id, when:

- a student wrote on the back of the cover (`writing on the back of the
  cover was dropped with it`);
- pages came before the cover and were dropped with it
  (`2 page(s) before or inside the cover sheet were dropped with it`).
  Usually that means the cover was scanned late, so check that scan.

**If a student is refused.** A line such as:

```
  REFUSED 123456789.pdf: cover not found (a page at 0.41 matched it); not anonymized. ...
```

means that no page in that scan looked enough like the cover (a match needs
0.80). No anonymous file is
written for that student, because the scan's first page might still carry a
name. Open that PDF and look at what's wrong: usually a cover scanned upside
down, a missing cover, or a different exam version. You can fix the scan in
Gradescope and export again, or grade that student by hand.

**Re-running `strip`** is safe. A student keeps the anonymous id they had
before, so later steps don't lose track of anyone.

## 5. Split into questions

```
llmgrader_exam split --work <work>
```

Each scanned page is matched to the template page it was printed from, using
the printed text, and students' writing doesn't get in the way. The order of
the exam tells apart pages that look the same, such as two answer pages.

Output, one line per student:

```
x3f9a21: 32 pages -> P1 4p, P2 4p, P3 6p, P4 4p, P5 4p
x8e214a: 34 pages -> P1 6p, P2 4p, P3 6p, P4 4p, P5 4p
    P1: added page (scan page 5, after template page 4) included
Split 26 exams; 1 with flags (they head the review page).
```

`P1 4p` means four page images for Problem 1. The table shows where each kind
of page goes, and which ones are **flagged**, meaning listed for you to
look at:

| On the scan | Where it goes |
| --- | --- |
| A printed page | Its question, always, even when blank. |
| The back of a page, with writing on it | With its front. A blank back is left out. |
| Paper the student added | With the question on the page before it. **Flagged.** |
| A sheet scanned out of order | Placed by its printed text. **Flagged.** |
| A page missing from the scan | **Flagged** on its question. |
| A page that matches only weakly | **Flagged.** Usually a faint or low-resolution scan. |
| Writing on the extra pages at the end | **Flagged** on every question. With `--extra attach`, those pages are also given to every question. |
| No writing on a question at all | **Flagged** as a blank answer. |

For each student, `<work>/split/<id>/` holds:

- `q<n>.pdf`, the pages for Problem n;
- `q<n>_p<k>.png`, the same pages as images, which is what the grader
  receives;
- `split.json`, which records the matches and flags.

`--dpi` sets the image resolution (default 110). `--only <id> ...` re-splits
just those students.

## 6. Check the split

Before any grading, look at the result:

```
llmgrader_exam review --work <work>
```

This writes `<work>/review.html`. Open it in a browser. Before grading, it
shows each problem with every student's pages as thumbnails and their flags,
and every student marked "not graded". Check that:

- every flagged student's pages are where you would put them by hand;
- a few unflagged students look right: each problem's thumbnails show that
  problem and the student's own writing;
- a student who wrote "continued on the back" or "see last page" has that
  page with the right question.

```
llmgrader_exam status --work <work>
```

This prints how far the exam has got: anonymized, split, graded, released.

If a page landed in the wrong place, note the anonymous id, the problem and
the flag text from the output. The anonymous id is enough to find it again;
you don't need to share the scan itself.

When the split looks right, go on to
[Grading and Returning Feedback](./grading.md).

---

## Trying it on a made-up exam first

`llmgrader_exam synth` writes a synthetic Gradescope export of four made-up
students. It uses no real work, only scribbles, and it includes the cases the
parser has to handle: a blank answer, writing on a back, an added sheet, and
a skewed scan. The example exam in the repository has two calculus problems:

```
create_qfile --input example_repo/exams/calc_exam.xml --print exam --duplex
llmgrader_exam synth --unit example_repo/exams/calc_exam.xml \
    --template example_repo/exams/calc_exam_exam_duplex.pdf --out synth_export
llmgrader_exam strip --export synth_export --unit example_repo/exams/calc_exam.xml \
    --template example_repo/exams/calc_exam_exam_duplex.pdf --work synth_work
llmgrader_exam split --work synth_work
llmgrader_exam review --work synth_work
```

## Limits

- **Identical answer pages.** Two answer pages of the same problem look the
  same, so if they are swapped, nothing notices. Both still go to the right
  problem.
- **Low resolution.** Below about 150 dpi, small print blurs and answer pages
  are flagged as weak matches. The flag is a warning; the routing still
  follows the exam's order.
- **"Continued on the last page"** cannot be routed to a question. Writing
  on the extra pages is flagged on every question for you to check, unless
  you pass `--extra attach`.
