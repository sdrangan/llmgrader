---
title: Parsing the Exams
parent: Grading Scanned Exams
nav_order: 2
---

# Parsing the Exams

This page takes you from a Gradescope exam assignment full of scans to one
set of pages per question per student, with no names on them. Only the split
calls a model: one cheap call per exam, which sees no cover page and no name.

It starts where [Creating and Scanning the Exam](./create.md) ends. You will
need:

- the exam's **unit file**, for example `exams/final/final.xml`;
- the **duplex template** the exam was printed from, for example
  `exams/final/final_exam_duplex.pdf`, with its page map checked;
- the Gradescope exam assignment, with every scan matched to a student.

In the commands below, `<unit>` is the unit file, `<template>` is the duplex
template, `<export>` is the unzipped Gradescope export, and `<work>` is a new
working directory.

---

## 1. Export the scans from Gradescope

In the Gradescope exam assignment, go to **Review Grades** and click
**Export Submissions**. Gradescope emails or downloads a zip
(`assignment_<number>_export.zip`). Unzip it **somewhere private**, outside
any git repository. It contains:

- one PDF per student, named by submission id;
- `submission_metadata.yml`, which maps each PDF to the student's name, SID
  and email.

The names come from that file, not from the cover page.

## 2. Strip the covers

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

**The scanner's extra pages.** Scans may come with one extra page at the
front and one at the back (the Fall 2026 final's did), and `strip` drops one
of each by default. If your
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

## 3. Split into questions

```
llmgrader_exam split --work <work> --dry-run     # free: counts the pages, estimates the cost
llmgrader_exam split --work <work>               # one model call per exam
```

The split has two halves.

**Which page is which** is decided by matching. Each scanned page is
straightened, sized to the template, and matched to the template page it was
printed from by its printed text; students' writing doesn't get in the way.
The order of the exam tells apart pages that look the same, such as two
answer pages. This needs no model.

**Where the answers are** is decided by a model. Students don't stay on their
problem's pages: they continue on the back, on an extra page or on paper
they added, write "P3 cont." or "see page 12", and sometimes answer one
problem in another's space. So one call per exam shows the model every page
that is not blank, with the problems' statements (never the solution or the
rubric), and asks which problems the handwriting on each page belongs to,
with a line of evidence. It also reads each page's *Page n of N* footer; where
that disagrees with a confident match of the printed text, the match wins and
the page is flagged.

The model's answers are saved per exam, so running `split` again costs
nothing unless the scan changes (`--reroute` asks again). The model is the
simple tier's default; `--model` picks another. On the Fall 2026 final it
cost under a cent an exam. `--no-llm` skips the model and places pages by
where they were printed only.

Output, one line per student:

```
Laid out 26 exams; 380 non-blank pages to route, one call per exam, model gpt-5.6-luna.
x3f9a21: 30 pages -> P1 2p, P2 4p, P3 2p, P4 3p, P5 3p
x8e214a: 32 pages -> P1 2p, P2 5p, P3 2p, P4 3p, P5 3p
    P2: scan page 29 (extra page) routed here: P2(b) cont.
Routing: 26 calls, ... about $0.14.
Split 26 exams; 1 with flags (they head the review page).
```

`P1 4p` means four page images for Problem 1. The table shows where each kind
of page goes, and which ones are **flagged**, meaning listed for you to
look at:

| On the scan | Where it goes |
| --- | --- |
| A printed page | Its own problem, always, even when blank; and also any other problem the model finds work for on it (**flagged**). |
| The back of a page, with writing on it | Where the model says; usually with its front. A blank back is left out. |
| Paper the student added | Where the model says. **Flagged.** |
| Writing on the extra pages at the end | Where the model says. **Flagged.** Writing it assigns to no problem is flagged too. |
| A page missing from the scan, or a blank sheet where a printed page should be | **Flagged** on its problem. |
| A page the model numbered differently from its print | Placed by its print. **Flagged.** |
| A name or ID the model sees on a page | **Flagged**, so you can check it before grading. |
| No writing on a problem at all | **Flagged** as a blank answer. |

A problem that shares a page with another is told, when it is graded, to
grade only its own work.

For each student, `<work>/split/<id>/` holds:

- `q<n>.pdf`, the pages for Problem n;
- `q<n>_p<k>.png`, the same pages as images, which is what the grader
  receives;
- `split.json`, which records where every page went and every flag;
- `route.json`, the model's answer for each page, with its evidence.

`--dpi` sets the image resolution (default 110). `--only <id> ...` re-splits
just those students. Without the model (`--no-llm`, or if a call fails),
pages go where they were printed, a sheet the student added goes with the
page before it, and writing on the extra pages is flagged on every problem
(`--extra attach` also gives those pages to every problem).

## 4. Check the split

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
