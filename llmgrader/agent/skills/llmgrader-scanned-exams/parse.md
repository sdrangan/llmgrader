# Parse: export to one set of pages per question

The goal: every exam in the export anonymized and split into pages per
question, and the instructor satisfied that the split is right. Only the split
calls a model, once per exam (under a cent each). Everything else here is
free and stays on the machine.

The manual is `docs/admin/gsexams/parsing.md`. The sections cited below
are in it.

## 1. Settle the inputs

`strip` needs four paths. Get each from the instructor, or from the course's
`CLAUDE.md`. Where there is exactly one candidate, such as the only
`..._duplex.pdf` beside the unit, use it, and list all four paths in your
report at stop 1; `strip` is free and safe to rerun. Where there is more than
one candidate, ask.

- **The export.** The unzipped Gradescope export directory. It holds one PDF
  per submission and `submission_metadata.yml`; check that the yml exists, and
  don't open it. If you were given a zip, extract it next to itself with a
  quiet command. Never extract it into a git repository.
- **The unit.** The exam's unit file, with a `<print>` block.
- **The template.** The `..._duplex.pdf` the exam was printed from, beside
  the unit. If the instructor isn't sure the page map was checked when they
  printed, do `docs/admin/gsexams/create.md#2-check-the-page-map` first.
- **The work directory `W`.** A new directory beside the export, such as
  `<exam>_work`. Check it is not inside a git repository
  (`git -C <its parent> rev-parse --show-toplevel` must fail). If it is,
  refuse, say why, and propose a place outside.

If `W/exam.json` already exists, this exam was started before: go by
`status` and don't strip again unless the export changed.

## 2. Strip the covers

Run `llmgrader_exam strip` with the four paths (`#2-strip-the-covers`).
It is free and local. Note from its output:

- `Anonymized N of M`. Every scan should be anonymized.
- `REFUSED <submission>.pdf: ...`: no anonymous file was written for that
  student. Only the instructor can look at why. Give them the submission
  number and the reason.
- Warnings, each naming a submission and an anonymous id: writing on the back
  of the cover, pages dropped before the cover.
- `Dropped F page(s) before and B after the scan`: the pages Gradescope added,
  found in each PDF. Export files have 1 and 1; a submission the instructor
  downloaded on its own has 0 and 0. Any other count is worth naming to them.

Don't look at any of the scans to explain a refusal or warning. Overriding
the found counts (`--scanner-lead`, `--scanner-trail`) is the instructor's
call, once they have looked.

When the instructor finds a page blank in the export that has writing on it
in Gradescope, offer `llmgrader_exam download --work W --exam <id>`
(`#2-strip-the-covers`, "Replacing one student's scan"). It is free, but a
browser opens that the instructor may have to log in to, so say so first. It
fetches the original, strips it and prints the `split --reroute` command:
that split is a paid call, so stop before it as at stop 1. Report the
download by submission and anonymous id only, and don't open the PDF.

Running `strip` again is safe: every student keeps their anonymous id.

## 3. Stop 1: before split

Check that `OPENAI_API_KEY` is set without printing it. If it isn't, ask the
instructor to set it in their environment. Never ask them to paste it into the
conversation.

Run the dry run, with `--dry-run` last:

```
llmgrader_exam split --work W --dry-run
```

Report, together:

- the four paths from step 1;
- what `strip` refused or warned about, from step 2;
- the dry run's exam count, non-blank page count, model and estimated cost.

Then wait. If the instructor wants to start with a few exams, `--exam` and
`--sample` choose them (`llmgrader_exam split --help`). Dry-run that
selection, since a go-ahead covers only the run it was given for.

## 4. Split

Run `llmgrader_exam split --work W` (`#3-split-into-questions`), with any
`--exam` or `--sample` the instructor agreed to and nothing else. Its last
lines give the cost, the number of exams with flags, and the paths of
`scan_report.csv` and `overrides.csv`.

If routing failed for some exams, say which. Running `split` again retries
only those, but it is a paid call: go back to stop 1 for them.

## 5. Stop 2: after split

Run `llmgrader_exam review --work W` to write `W/review.html`. It is free.

Read `W/scan_report.csv` (`#the-scan-report`) and report to the instructor:

- counts by status (`missing`, `check`, `blank`, `ok`);
- every `missing` and `check` row: anonymous id, problem, scan pages and
  flags, `missing` first;
- `blank` rows briefly, as a list of ids per problem;
- any page flagged `a name or ID may be written on it`, by id and scan page
  only, as something to check before grading;
- the path of `review.html`, to open in a browser.

You may recommend which rows to look at first and say what a flag usually
means, using the table in `#3-split-into-questions`. Whether a page is in the
right place is the instructor's judgment. Don't say a flag is fine, because
you haven't seen the page. Suggest they also open a few unflagged exams.

Then wait.

## 6. Corrections

When the instructor says where a page belongs, add a line to
`W/overrides.csv` in the format in `#correcting-the-split`. Use exactly the
exam, scan page and problems they named, and a note with their reason.
Write only what they told you. Don't add lines for pages they haven't decided
on. Don't change a line they wrote unless they ask you to.

Then apply the corrections:

```
llmgrader_exam split --work W --exam <the ids you changed>
```

This costs nothing when every one of those exams was routed before, because
the model's answers are cached. Check that `W/split/<id>/route.json` exists
for each. If one doesn't, that exam needs a paid call: go back to stop 1. If
`split` rejects the file, it lists every bad line; fix the lines and say what
you changed.

Rerun `review`, report the rows that changed, and give the path again. Repeat
until the instructor accepts the split.

## Done

The split is accepted when the instructor says so. Report the final counts
from `llmgrader_exam status --work W`. The next phase is
[grade.md](grade.md).
