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

## Ask the agent

First export the scans from Gradescope ([step 1](#1-export-the-scans-from-gradescope)
below; that part is yours). Then, in your course repository:

> Parse the exams in ~/exams/final-export for exams/final/final.xml and show
> me anything flagged.

The agent settles the paths, making sure the work directory is outside any
git repository, and strips the covers. It shows you the cost of the split
before running it. After the split it summarizes the flags from the scan
report and gives you the review page to open. It never opens a scan, a page
image or the private roster; see [Privacy](./index.md#privacy).

## Where it stops for you

1. **Before the split**: the paths it used, anything the cover stripper
   refused or warned about, and the split's dry run (exams, pages, estimated cost) -- you decide
   whether to run it, on all exams or a few.
2. **After the split**: the flags by exam and problem, and the path of
   `review.html` -- you check the pages and say where any misplaced page
   belongs. The agent writes your corrections into `overrides.csv` and
   re-splits (free; the model's answers are cached), until you accept the
   split.

## What to check yourself

- Every refused scan, in Gradescope: the agent can't look at it.
- Every flagged exam on the review page: are its pages where you would put
  them?
- A few unflagged exams: each problem shows that problem and the student's
  own writing.
- Any page flagged as possibly carrying a name, before grading.

## Doing it by hand

In the commands below, `<unit>` is the unit file, `<template>` is the duplex
template, `<export>` is the unzipped Gradescope export, and `<work>` is a new
working directory.

### 1. Export the scans from Gradescope

In the Gradescope exam assignment, go to **Review Grades** and click
**Export Submissions**. Gradescope emails or downloads a zip
(`assignment_<number>_export.zip`). Unzip it **somewhere private**, outside
any git repository. It contains:

- one PDF per student, named by submission id;
- `submission_metadata.yml`, which maps each PDF to the student's name, SID
  and email.

The names come from that file, not from the cover page.

### 2. Strip the covers

Choose a working directory for this exam. Put it next to the export, not in
a repository: it will hold the students' work and the private roster.

```
llmgrader_exam strip --export <export> --unit <unit> --template <template> --work <work>
```

For each student, this writes:

- `<work>/anon/<id>.pdf`, the scan without its cover sheet or the pages
  Gradescope added;
- a row in `<work>/private/roster_map.csv` mapping the anonymous id to the
  name, SID and email from the metadata.

It also writes `<work>/exam.json`, which records the unit, the template and
the page map. That is why the later steps need only `--work`.

Expected output:

```
Anonymized 26 of 26 scans into <work>\anon.
The roster map is <work>\private\roster_map.csv: keep it private.
```

**Gradescope's added pages.** The bulk export prints each submission from
a web page, which adds a summary page at the front and an empty page at the
back. A submission downloaded on its own from Gradescope has neither. Every
page of a scan is an image and neither added page is, so `strip` finds them
in each PDF and the output says how many it dropped:

```
  Dropped 1 page(s) before and 1 after the scan: 25 scans
  Dropped 0 page(s) before and 0 after the scan: 456438619
```

`--scanner-lead` and `--scanner-trail` set the counts by hand, for every PDF
the run reads.

**Replacing one student's scan.** The bulk export sometimes prints a page
blank that has writing on it in Gradescope (the export is a web page printed
before its images loaded). Fetch that submission's original instead:

```
llmgrader_exam download --work <work> --exam xed18e3
```

`--exam` takes anonymous ids or submission ids. A browser opens, the one
`upload` uses; log in to Gradescope if it asks. For each exam it opens the
submission's page on the exam assignment, saves its **Download Original**
into the export folder as `<submission>.pdf`, moves the file it replaces to
`<export>_replaced/`, and strips it. The student keeps their anonymous id.
It ends by printing the `split --reroute` command for those exams, which
costs one cheap routing call each.

The exam assignment's URL comes from the export folder's name
(`assignment_<id>_export`) and the course of the feedback assignment
`upload` saved; otherwise give `--assignment` once, and it is saved in
`<work>/gradescope.json`. `--dry-run` prints each submission's page and
opens no browser.

By hand: download the submission from its page on Gradescope (Manage
Submissions, the student, **Download Original**), put it in the export
folder under the same name, keeping the old file outside the folder, and run
`strip` and `split --reroute` with `--exam <submission>`.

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

**One exam, or a few.** `strip`, `split`, `grade` and `release` all take
`--exam`, followed by any part of the export's file names or the anonymous
ids: `--exam 124 568` takes the exams whose file name contains 124 or 568.
The default is every exam. `strip` writes `anon/exam_index.csv`, which maps
each file name to its anonymous id (no names), so later steps can find exams
by file name too.

**Re-running `strip`** is safe. A student keeps the anonymous id they had
before, so later steps don't lose track of anyone.

### 3. Split into questions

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

`--dpi` sets the image resolution (default 110). Without the model (`--no-llm`, or if a call fails),
pages go where they were printed, a sheet the student added goes with the
page before it, and writing on the extra pages is flagged on every problem
(`--extra attach` also gives those pages to every problem).

### 4. Check the split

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

#### The scan report

`split` also writes `<work>/scan_report.csv`: one row per exam and problem,
plus one row per exam for flags about the whole exam, with the scan pages
and the flags. The status column says where to look:

| Status | Means |
| --- | --- |
| `missing` | A page of this problem was not found in the scan, or a blank sheet was scanned in its place. Check the original in Gradescope. |
| `check` | The split flagged something: pages moved by the model, added paper, a footer the model misread, a name seen on a page. |
| `blank` | Nothing written, and nothing else flagged. An unwritten answer page is still found by its print, so a problem left blank is `blank`, not `missing`. |
| `ok` | Nothing to look at. |

Re-splitting some exams (`--exam`) rewrites their rows and keeps the rest.
The grader reads the status too: a problem with a `missing` page is graded
with a note telling the model the answer may be incomplete, so its feedback
says so rather than marking the missing part wrong. Every grade records its
scan status.

#### Correcting the split

Where a page went to the wrong problem, say where it goes in
`<work>/overrides.csv`. `split` creates it the first time, with just a
header:

```
exam,scan_page,problems,note
x3f8810,23,5,P5 statement page
456438621,29,2 3,extra page has 2(b) and 3(a)
x00736e,31,none,scratch work
```

- `exam` is an anonymous id or the export's file name, or any part of one
  that names a single exam.
- `scan_page` is the page number under each thumbnail on the review page,
  which is also the number the flags give.
- `problems` lists the problems the page goes to, such as `2`, `2 3` or
  `P2`, or `none` to leave it out of grading.

An override replaces wherever the split put that page and clears the flags
about it, since you have looked. Apply it with
`llmgrader_exam split --work <work> --exam <id>`. The model's answers are
cached, so this costs nothing. A mistake in the file (an exam that doesn't
exist, a page that isn't a number, a problem the exam doesn't have) stops
`split` before anything runs, listing every bad line.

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
