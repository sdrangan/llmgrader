---
title: Writing a Lab
parent: Developing Your Course
nav_order: 2.5
has_children: false
---

# Writing a Lab

In a lab, students write code, save plots, and submit **one link**: to a folder
in their own public GitHub repository. The portal reads the files you list from
that folder and a model grades them on your rubric. Nothing is run.

This page follows a small lab that ships with LLM Grader,
[`example_repo/labs/kde`](https://github.com/sdrangan/llmgrader/tree/main/example_repo/labs/kde):
students draw points from two clusters, estimate their density, and choose the
best kernel width.

## Ask the agent

> Make a lab from labs/kde: students draw points from two clusters, plot them,
> and fit a kernel density estimate at three widths. My solution and its plots
> are in soln/ and plots/.

> In the KDE lab, give credit for a contour plot as well as a color map.

> Write three example submissions for the KDE lab, each with one mistake, and
> say what each should score.

Give the agent your own working solution and the plots it makes. It proposes the
parts, the files to submit and the rubric before it writes anything.

## Where it stops for you

1. **Before writing any file.** It proposes the parts and points, the files that
   students submit, the reference documents and who may see each, and the rubric.
2. **After writing the lab.** It shows the lab and its rubric, and what
   `llmgrader_validate` reports.
3. **Before anything that costs money.** Grading the example submissions makes
   real calls. See [Testing Your Grading](./gradetests.md).

## What to check yourself

- **Who may see each document, and the solution.** `private` is the default for
  a document, but **not for the solution**: see
  [The solution's level](#the-solutions-level).
- **The plots.** Open the reference plots. A grader compares students' plots
  with them, so a wrong one marks right answers wrong.
- **What the rubric reads.** An item about a plot should name the plot's file,
  and an item about the method should name the code. See
  [Pointing to files](#pointing-to-files-in-the-rubric).

## The files students submit

A lab is a [unit file](./unitxml.md) with a `<submission>` in its question:

```xml
<submission type="github">
  <file id="readme" path="README.md">How to run it, and the answer to part (c)</file>
  <file id="code" path="lab.py" alt="lab.ipynb">All of the code</file>
  <file id="scatter" path="plots/scatter.png">The points</file>
</submission>
```

| Attribute | Meaning |
|---|---|
| `id` | A name for the rubric to use: lower case, digits and hyphens |
| `path` | Where the file must be in the student's folder, capitals included |
| `alt` | Optional: one other path that is also accepted |

The text describes the file. The question page shows students the list, and the
answer box becomes a field for the link.

When a student presses **Grade**, the portal finds the latest commit, and reads
the listed files at that commit. If one is missing, empty or unreadable, it says
which, and nothing is graded or paid for. The student can push it and try again,
or choose to be graded without it. The feedback names the commit and the files
that were graded.

- **Files can be** images (PNG, JPEG, GIF, WebP), Markdown, text, code and
  notebooks. Each can be up to 5 MB, and all together up to 20 MB. A text file,
  or a notebook without its outputs, can have up to 100,000 characters.
- **A notebook is read without its saved outputs.** Ask for its plots as files.
- **The repository must be public.** The portal has no GitHub account.
- For a project too open for a fixed list, use
  [`<tool>web_search</tool>`](./unitxml.md#-tool-element-optional) instead. It
  cannot see plots.

## Reference documents

`<documents>` goes at the top of the unit, before its questions. It lists the
files that the grader compares with:

```xml
<documents>
  <document id="ref-kde" src="plots/kde.png" mcp="open">
    The KDE at widths 0.1, 0.25 and 1.5, and the true density.
  </document>
  <document id="ref-results" src="results.md" mcp="tutor">
    Expected numbers with typical ranges, and common mistakes.
  </document>
  <document id="ref-code" src="soln/kde_lab.py">
    The reference program.
  </document>
</documents>
```

- `src` is relative to the unit file, and must be inside your repository.
- The description is required. It tells the grader what the file is, and stands
  in for the file where it cannot be shown.
- `mcp` says what a student's own AI assistant may do with it:

| Level | A student's assistant |
|---|---|
| `open` | may read it |
| `tutor` | may read it, and is asked to use it for hints |
| `private` (default) | is told that it exists, and what it is |

In the [course MCP](../mcp/overview.md), `get_question` gives a student's
assistant the `open` documents, and `get_solution` the `tutor` ones.

An assistant can be talked into showing whatever it can read, so make anything
that must not reach a student `private`. The portal's grader always sees the
document.

**Never list a document under `<assets>`** in `llmgrader_config.xml`. Anyone can
open those. `create_soln_pkg` copies documents into a folder of the package that
the portal never serves.

### The solution's level

`<solution>` takes the same attribute. **Its default is `tutor`**, as for every
question: a student's assistant can read it. If the solution shows what students
must work out, write:

```xml
<solution mcp="private">...</solution>
```

The assistant is then told that the solution is private. It can still read the
rubric and the grading notes, so don't put the answer in those. A practice
estimate from the student's own assistant is made without anything `private`, and
says so.

## Pointing to files in the rubric

Point to your document with `<doc ref="..."/>`, and to a student's file with
`<file ref="..."/>`:

```xml
<item id="kde_plot" part="b" point_adjustment="+2">
  <display_text>The plots show too little, about right, and too much smoothing</display_text>
  <condition>Judge <file ref="kde"/> itself, not what the code should produce.
    As in <doc ref="ref-kde"/>, width 0.1 is spiky, 0.25 shows two smooth
    clusters, and 1.5 is a single wide blob. Contours and color maps are both
    fine.</condition>
</item>
```

They work in `<condition>`, `<notes>`, `<grading_notes>` and `<solution>`, and
not in text that students read.

**A question sends only the documents that it refers to.** One that no question
refers to is never sent, and `llmgrader_validate` warns you. Every grading call
pays for the documents, so it also warns when a question's add up to a lot.

**Say which file settles each item.** Students commit old plots, and write
READMEs that claim more than the code does:

- For a plot, "judge the plot itself, not what the code should produce".
- For a method, name the code, and say that a right-looking plot is not enough.
- Say what may differ: seeds, colors, axis limits, another library.

## Testing the lab

Make a few example submissions, each a folder laid out as a student's would be,
with one mistake in each. A test case names the folder:

```xml
<case id="stale_plot" qtag="Density estimation">
  <description>The code is right, but plots/kde.png is an old one.</description>
  <submission_dir>../students/stale-plot</submission_dir>
  <expected_points>
    <part label="b" min="2" max="2"/>
  </expected_points>
</case>
```

Two mistakes are worth a case in every lab: **a plot that does not match the
code**, which a grader that reads only code misses, and **a wrong method with a
right-looking plot**, which a grader that looks only at plots misses. Add a right
answer written differently from yours, and one with a file missing.

```bash
llmgrader_validate labs/kde/kde.xml
llmgrader_test check labs/kde/tests/kde_tests.xml
llmgrader_test run labs/kde/tests/kde_tests.xml --dry-run
```

These three are free. Without `--dry-run`, the last one makes real calls. See
[Testing Your Grading](./gradetests.md).

`llmgrader_answer` skips labs, since a blind answer cannot be a folder of files.
