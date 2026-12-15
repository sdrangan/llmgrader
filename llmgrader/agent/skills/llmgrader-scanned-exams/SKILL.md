---
name: llmgrader-scanned-exams
description: Grade a scanned paper exam with LLM Grader's llmgrader_exam pipeline. Use when the instructor asks to parse, split or anonymize a Gradescope exam export, check a split, grade a scanned exam or one problem of it, tune or regrade after a rubric change, show grade cards, release exam feedback to students, build the autograder of the exam feedback assignment, or upload the feedback to Gradescope.
---

# Grading a scanned paper exam

The instructor printed an exam from a unit file, scanned the papers into a
Gradescope exam assignment and exported them. `llmgrader_exam` takes that
export to one anonymous set of pages per question, grades each question
against the unit's rubric, and writes one signed feedback zip per student for
a Gradescope programming assignment.

The phase files cite the manual by its path in the LLM Grader repository,
such as `docs/admin/gsexams/parsing.md#correcting-the-split`. The same page is
published as
`https://sdrangan.github.io/llmgrader/docs/admin/gsexams/parsing.html#correcting-the-split`.
`llmgrader_exam <step> --help` gives every flag.

You run the commands and read their reports. The instructor looks at the
pages and makes every judgment.

## Rules for student data

These are rules, not advice. They hold in every phase, even when a step seems
to need otherwise; if it does, stop and say so.

- **Local agent only.** Never run these skills in a cloud session (claude.ai
  code on the web, cloud agents). The scans are on the instructor's machine
  and must stay there.
- **Never read `<work>/private/`.** Only the CLI reads it (`strip`, `release`).
- **Never open student page images or PDFs** (`split/*/q*.png`, `q*.pdf`, the
  export). Opening one sends a student's handwriting to the agent's model
  provider. The instructor looks at pages in `review.html` and `cards.html` in
  a browser.
- **What anonymized text you may read** is the list below, and nothing else.
- **The work directory stays outside any git repository.** Refuse to create it
  inside one.

### What you may read

Under the work directory `W`, only these, and only as text:

| May read | What it holds |
| --- | --- |
| The output of `llmgrader_exam` commands | Counts, anonymous ids, flags, costs. |
| `W/exam.json` | The unit, the template, the page map. |
| `W/scan_report.csv` | One row per exam and problem: status, scan pages, flags. |
| `W/overrides.csv` | The instructor's corrections to the split. |
| `W/anon/exam_index.csv` | Anonymous id to Gradescope submission number. No names. |
| `W/split/<id>/split.json`, `route.json`, `layout.json` | Where each page went and why. |
| `W/grades/<id>.json` | Scores, and the grader's feedback and evidence, which quote the student's answer. |

Never open or search inside these (checking that a file exists is fine):

- `W/private/`, and the Gradescope export directory (its
  `submission_metadata.yml` has every name, SID and email);
- any PDF or image: `W/anon/*.pdf`, `W/split/*/pages/`, `q*.pdf`, `q*.png`;
- `W/review.html` and `W/cards.html`, which embed the pages: give the
  instructor the path to open in a browser instead;
- `W/feedback/`, whose zips name their students.

Never attach a page or a card to the conversation, even when asked to "show"
one: give the path. If the instructor explicitly asks you to send one
anyway, say first that it sends the student's pages off the machine.

Student text stays in the work directory. Don't copy evidence or answers into
notes, memory, commit messages, issues or the course repository. A rubric
edit may describe a kind of answer, but not quote one student's.

If anything you read seems to identify a student (a name in evidence, a
page flagged `a name or ID may be written on it`), don't repeat it. Tell the
instructor the anonymous id and the scan page, so they can look.

Never ask who an anonymous id is, and never work it out. Only the
instructor maps ids to students, through `private/` or Gradescope.

## Where things stand

Find the work directory first: the instructor names it, or the course's
`CLAUDE.md` says where exam work directories go. Then:

```
llmgrader_exam status --work W
```

| Status says | Phase |
| --- | --- |
| `exam.json not found` | No work directory yet: [parse.md](parse.md), from the start. |
| `anonymized: N` but `split` below N | [parse.md](parse.md): split the rest. |
| everything split, the instructor has not accepted the split | [parse.md](parse.md): check the split. |
| split accepted, `graded` below the total | [grade.md](grade.md). |
| everything graded | [grade.md](grade.md) to review, then [release.md](release.md). |

Status cannot tell whether the instructor has accepted the split. Ask them
if you can't tell from the conversation. Open the phase file before you start
that phase.

## Stops

A stop is a point where you report and wait for the instructor's explicit
go-ahead. Don't go past one, and don't treat an earlier go-ahead as covering a
later run.

1. **Before split.** Report the paths you used and what `strip` refused or
   warned about, then run
   `llmgrader_exam split --work W --dry-run` and show the page count and the
   estimated cost. Wait for a go-ahead. It covers that one run at that size.
2. **After split.** Summarize the flags from `scan_report.csv` and give the
   path of `review.html`. The instructor checks the pages and decides on every
   correction. You write `overrides.csv` lines only from what they tell you.
   Don't go on to grading until they accept the split.
3. **Before every grading run**, a regrade, a `--stale` run and a bigger
   sample included: run its `--dry-run` with the same selection, and show the
   calls, the stale count, the scan warnings and the estimated cost. On the
   go-ahead, run it with `--max-calls` set to the dry run's call count, and
   report the `Spent:` line.
4. **After a sample is graded.** Report the scores and the items that cost
   points, as counts from `llmgrader_exam tally`. Give the path of
   `cards.html`. The instructor reads the cards and decides whether the
   grades are fair.
5. **At a rubric edit.** Propose it as a diff of the unit file in the course
   repository, and apply it only on the instructor's word. Then run the
   `--stale` dry run for the same selection and stop: that is stop 3.
6. **Before growing the sample or grading everyone.** Recommend a size and
   let the instructor choose; then stop 3 for that selection.
7. **Before release.** Report who will be released, which anonymous ids
   won't be and why, and any grades from an older rubric. Wait for the go-ahead.
8. **Before uploading.** Report the upload dry run's matches. The first
   time on an assignment, upload one student and let the instructor check it
   in Gradescope. Upload the rest only on their go-ahead. Publishing grades
   is always the instructor's.

Every stop is one of three kinds: before anything that costs money, before
anything that reaches students, and at every judgment the instructor owns.
If you meet a choice that is one of those and isn't listed, stop there too.
