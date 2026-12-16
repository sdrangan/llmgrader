# Plan: grading scanned paper exams with LLM Grader

Students sit a paper exam printed with `create_qfile --print exam`. The
instructor scans it into Gradescope, LLM Grader grades each question against
the unit's own rubric, and the grades and feedback go back to students through
Gradescope.

## Terms

| Name | What it is |
| --- | --- |
| **Gradescope exam assignment** | The Gradescope "Exam / Quiz" assignment the papers are scanned into. Its export -- one PDF per student -- is the pipeline's input. It holds no grades. |
| **Cover stripper** | Deterministic. Drops each PDF's cover page, gives each student an anonymous id, and writes the **roster map** (anonymous id -> student). Nothing after it sees a name until the release step. |
| **LLM exam parser** | Deterministic despite the name. Splits each anonymous exam into one PDF (and page images) per question. |
| **LLM exam grader** | Grades each question's pages against the unit's rubric and writes one **feedback submission** per anonymous student. The last step, **release**, joins those to the roster map. It is deterministic and calls no model. |
| **Feedback submission** | A zip for one student: Gradescope-format `results.json`, its signature, and that student's question PDFs. |
| **GS exam feedback assignment** | A Gradescope *programming* assignment. The instructor uploads each student's feedback submission to it, and its autograder displays it. It holds the grade of record. |

```
Gradescope exam assignment --export--> one PDF per student (cover page has the name)
  -> cover stripper         -> anon/<id>.pdf  +  roster_map.csv (private)
  -> LLM exam parser        -> anon/<id>/q<n>.pdf, q<n>_p<k>.png
  -> LLM exam grader        -> anon/<id>/grades.json, review.html
  -> release (no model)     -> feedback/<lastname>_<sid>.zip
  -> instructor uploads each zip to the GS exam feedback assignment
```

## Why a second Gradescope assignment

Gradescope has no way to import scores or comments into an Exam / Quiz
assignment's rubric. A programming assignment, though, shows whatever its
autograder writes: a score, a block of text, and one card per "test" with its
own score and formatted output. Students already know that page from the
homework autograder. So the grades go to an assignment that can accept them,
and the Gradescope exam assignment is left as the scanning step.

## Design decisions

### 1. Anonymity ends at release, not before

No model call ever carries a name. The cover stripper is the only step that
reads identities, and it reads them from the export's metadata rather than from
the cover page, which is dropped unread. `roster_map.csv` stays on the
instructor's machine and is read only by release.

The export confirms this works (Final F2026, `assignment_8546206_export`):
one `<submission id>.pdf` per student plus `submission_metadata.yml`, which
maps each file to `:submitters` with `:name`, `:email` and `:sid`. All 26
files had one.

Students sometimes write their name on an inner page. The parser cannot
promise anonymity against that. It only promises never to send the cover page.

### 2. Questions are located by a page map written at print time

`<print>` gives each question's `answer_pages`, but where a question *starts*
depends on how long the printed question text runs, which only rendering
knows. So `create_qfile --print exam --duplex` also writes
`..._pagemap.json`: for each qtag, its pages in the duplex template's
numbering, found by locating each question's heading in the rendered PDF. The
parser reads that file and never guesses.

**A scan is not the template page for page.** Gradescope's export adds one page
at the front and one at the back (the Final F2026 template is 32 pages, and its
exported scans are 34); neither is an image, which is how `strip` finds them
(2026-12-16; a fixed one-and-one before that). And students ask for extra paper, which goes in wherever they put it,
so some scans are longer still. The parser therefore cannot route by position.
It first drops those added pages, then matches every
remaining page to a template page:

- **As built (2026-12-14), pages are matched by registration**, for every exam,
  with no mark on the page. Each scan page is deskewed, registered to a
  template page by cross-correlation, and scored by the fraction of the
  template's print found on it (footer excluded). Dynamic programming over the
  exam's order separates the look-alike answer pages; a second pass moves
  sheets scanned out of order. Blank backs match each other, so they are placed
  by their front. See `llmgrader/exams/align.py`.
- **A per-page QR mark** (exam id and page number, from `create_qfile --print`)
  is a possible later improvement, not built: registration already handles
  Final F2026, which has no mark, and a mark would not remove the need for it.
- **A page that matches nothing** is paper the student added. It goes with
  the question on the page before it, and is flagged for review.

Checks the parser makes, each one a loud per-student warning, never a silent
skip:
- every template page was found, and in order;
- the back of a page that has ink (students do write on backs) is kept with the
  question on its front;
- the `extra_pages` at the end with ink are attached to **every** question
  flagged for review, since "continued on the last page" cannot be routed
  (see open questions).

A back with no ink is dropped by an ink threshold, so it costs no tokens.

### 3. The grader is the existing `Grader`, given images

Students can already submit images, so a scanned answer goes through the same
path with the page images as the answer and no text. Two additions:

- A short scan preamble in `PromptBuilder`: the images are scans of handwritten
  work; the printed question text appears on them and is not the student's
  answer; and evidence should transcribe what the student wrote.
- A run driver modelled on `gradetests._execute_run`: concurrency, `--dry-run`
  and `--cost`, the per-question `preferred_model`, and a storage path
  redirected to a temp tree so no portal submission rows are written.

It writes `grades.json` per anonymous student (one `GradeResult` per question)
and a `review.html` across the class, sorted so the instructor reads the
riskiest grades first: grades where the model was unsure, grades at a band
boundary, questions with a flagged page, and blank answers.

### 4. The feedback submission is signed and bound to its student

`results.json` is in Gradescope's own format, so the autograder copies it as
`autograde.py` already does. It carries a `student` block (SID and email) from
the roster map. The release step signs it with the existing
`LLMGRADER_PRIVATE_KEY`. The autograder checks the signature and then compares
`student` against `/autograder/submission_metadata.json`.

Both checks are needed. Students can submit to the GS exam feedback
assignment as well, so without a signature anyone could upload a made-up
score. Without the student check, a signed file could be uploaded to a
different student's account. The check is a new mode on `build_autograder`
(`--exam-feedback`), not a fork of `autograde.py`.

### 5. Corrections go in a manual Adjustment question

The GS exam feedback assignment has manual grading turned on and one extra
question, **Adjustment**, worth 0 points with its score bounds turned off.
The instructor fixes a wrong AI grade with a per-submission point adjustment
(+ or −), and regrade requests land there. Total = autograder score +
adjustment. Whether a re-upload keeps an adjustment is checked in Stage 1.
Until it is confirmed, adjust only after the final upload.

### 6. Upload is manual for now

On Manage Submissions, the instructor uploads each student's zip to that
student. Release names each zip `<lastname>_<sid>.zip` so the right student is
easy to pick. Automating this would need an unofficial Gradescope API and is
out of scope.

### 7. Develop on instructor-filled exams, never student scans

Every stage is tested on exams the instructor or TAs fill in by hand, including
deliberately wrong, partial and messy answers. Real student scans enter the
pipeline only on a real exam.

The shared test case is **`example_repo/exams/calc_exam.xml`**: two calculus
questions (a two-part chain rule, 4 + 6 points; an integration by parts, 10
points), a title page and one extra page, so 12 pages with blank backs. It is
not in the example course's config: it is printed, never served. Filled-in
copies, written by the instructor with right, partial and wrong answers, are
the fixtures for Stages 3-6 and the figures in the documentation, since real
student work never goes in the repo.

## Stages

### Stage 1 -- a mock GS exam feedback assignment

Goal: see what students will see, and settle the Gradescope behaviour the rest
of the plan assumes, before writing any pipeline code.

Almost nothing to build. `build_autograder` on a unit without
`<digitalsign>` already produces an autograder that copies `results.json`
through unchanged, which is all the mock needs.

**Built** (2026-12-14):
- `tools/mock_exam_feedback.py --unit <exam xml> --template <..._duplex.pdf>`
  writes three mock feedback submissions, `autograder.zip` and a
  `CHECKLIST.md` to `local_data/mock_exam_feedback/<exam>/`. Grades are
  invented from the unit's own rubric: every item met but the last, and the
  one before it half met, so the cards show full, partial and zero. The
  question PDFs are cut from the blank duplex template. Built for both
  `calc_exam` (2 questions, 20 points) and Final F2026 (5 questions, 100
  points). The three versions:
  - **A** -- one card per question, Markdown: score, a one-paragraph summary,
    then each rubric item with points and evidence.
  - **B** -- one card per rubric item, grouped by question name. (Final F2026
    gets 45 cards this way, which may itself rule it out.)
  - **C** -- one card per question in HTML, with a table of rubric items.

  - **D** -- added after rows 1 and 2, and the **likely choice**: one card per
    question in HTML. It has the summary, then each rubric item as a block,
    with the item and points on one line and the evidence wrapped at 80
    characters below it. Then come all the pages of the answer that have
    writing on them, each embedded as a grayscale PNG and captioned *Page k of
    n*. The size of real scans is the open risk: with blank 80 dpi template
    pages, Final F2026's `results.json` is 340 KB, and handwriting at a
    readable resolution will be several times that. Measure it in Stage 4,
    and if there is a limit, crop to the writing or drop the resolution.
    **Measured 2026-12-15 on the real Final F2026 scans:** grayscale PNG
    pages made `results.json` 1.2-2.4 MB, and Gradescope showed broken
    images. Pages re-encoded as 1-bit black and white (at most about 260 KB)
    display and read well. That is now the default (`release --pages
    bilevel`); `gray4` and `png` remain as options. The limit looks like the
    total size, so splitting a page into several images would not help.

  Each version puts the page reference in the card title ("Problem 3. Max
  pooling (pages 8-9)"), sets `visibility: "after_published"`, and includes
  the question PDFs under `pages/` and the same feedback as `feedback.md`.
- A GS exam feedback assignment with manual grading on, plus the Adjustment
  question.

Check, using a test student account:

| # | Question | Decides |
| --- | --- | --- |
| 1 | Do the question PDFs display inside the submission page, or only download? **Only download**, then open in the student's PDF viewer. **But a PNG embedded as a data URI in an HTML card displays inline** (layout D). | the answer pages go *in the card*, as images; the PDF stays under Code as a download |
| 2 | How do Markdown and HTML render: code blocks, tables, math? **A Markdown table renders well (A). An HTML `<table>` shows as unwrapped monospace text (C)**, so layout D uses no table, and wraps its own text at 80 characters. | the output format |
| 3 | Which of A, B, C reads best? **D, chosen 2026-12-14**, after seeing it in Gradescope: the wrapped rubric blocks and the inline pages both render as intended. | the card layout |
| 4 | Does `after_published` hide the score and cards until grades are published? | how results are released |
| 5 | Can a 0-point Adjustment question with bounds off take +3? Does the total add up? | design decision 5 |
| 6 | Does re-uploading a student's zip keep their adjustment? | when adjustments may be made |
| 7 | Can the student file a regrade request on Adjustment? | where appeals go |
| 8 | ~~Does the export carry submission-to-student metadata?~~ **Yes**: `submission_metadata.yml` (design decision 1). | how the cover stripper finds identities |

Done when every row has an answer, written into this plan, and a layout is
chosen.

### Stage 2 -- page map

`create_qfile --print exam --duplex` writes `..._pagemap.json` and prints the
per-page mark. `tools/mock_exam_feedback.py` already locates questions from
the template's "Problem n." headings; that logic moves here. Tests: a
question that spans two pages, `page_per_question` both ways, `extra_pages`,
and the duplex offset.

**Built (2026-12-14)** as `llmgrader/exams/pagemap.py`; `create_qfile --print`
writes `<base>_pagemap.json`. No per-page mark (see decision 2). Checked on
`calc_exam` and on the Final F2026 template.

### Stage 3 -- cover stripper and LLM exam parser

One console script with two subcommands (`strip`, `split`). Input is the
Gradescope export directory and the page map. Checked against instructor-filled
`calc_exam` scans: one with writing on a back, one with an added sheet, and
one scanned out of order.

**Built (2026-12-14)** as `llmgrader_exam strip` / `split`
(`llmgrader/exams/{align,strip,split}.py`). Checked against *synthetic* scans
(`llmgrader_exam synth`, `synthetic.py`): writing on a back, an added sheet,
skew and shift, a missing sheet, sheets out of order, a cover that cannot be
found (refused). `pytest tests/exams`. Not yet checked: real handwriting on
paper, scanned by Gradescope.

### Stage 4 -- LLM exam grader

Scan preamble, run driver, `grades.json`, `review.html`. Validation: grade a
set of instructor-filled exams whose hand grades are known and report how far
apart the scores are, per question. The bar for using it on a real exam is
decided from that report, not set in advance.

**Code built (2026-12-14)**, no model call made yet: `llmgrader_exam grade`
(`--dry-run`, `--cost`, `--max-calls`, reruns grade only what is missing) and
`review`. The scan note goes in as the student text rather than as a
`PromptBuilder` preamble, so `Grader` is unchanged. Tested with a stand-in
grade function. Still to do: hand-filled `calc_exam` copies and a paid run,
then the comparison report.

### Stage 5 -- release and the signed autograder

Release joins the grades to the roster map and writes the signed zips.
`build_autograder --exam-feedback` adds the student check. The layout chosen in
Stage 1 is used. Tests: tampered file, wrong student, missing `student` block.

**Built (2026-12-14)**: `llmgrader_exam release`, `autograde.py` exam mode,
`build_autograder --exam-feedback [--exam-id]`. Tests cover the three above
plus another exam's file and an unsigned file. Not yet uploaded to Gradescope.

**Uploaded (2026-12-15)**: all 26 Final F2026 zips, through
`llmgrader_exam upload` (Playwright in a browser the instructor logs in to):
one student checked by hand first, then 25 in about 10 minutes, and
`--verify` found every score on Manage Submissions equal to `scores.csv`.
Gradescope has no instructor upload API, so the command depends on the
page's layout; `--inspect` records it, names scrambled, when it changes.

### Stage 6 -- dry run end to end

The full pipeline on a batch of instructor- and TA-filled copies of a past
exam, through to uploads on a test student, before the first real exam.

## Open questions

- **Answers continued elsewhere.** "See last page" can't be routed by page
  number. Should every non-blank extra page go with every question (more
  tokens, and the model has to find the right part), or only be flagged for the
  instructor?
- **Telling students.** What do students need to be told, and where, about AI
  grading, the review step and how to appeal? The top `output` block of the
  results is the natural place.
- **Review depth.** Does the instructor read every grade, or only those
  `review.html` flags? The answer probably depends on the Stage 4 report.
- **Cost.** Roughly students × questions × pages per question of image input.
  `--cost` prints an estimate before any real run.
- **Added sheets with no problem number.** An added sheet goes with the page
  before it. Should a sheet the student labelled with another problem number
  go there instead? Reading the label needs a model, so this would be the one
  routing step that is not deterministic.
