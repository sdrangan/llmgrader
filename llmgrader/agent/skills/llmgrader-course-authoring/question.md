# Writing or revising a question

The goal is a question that a student can answer from its text alone, a
solution the grader can check against, and a rubric that awards the evidence
the instructor means and nothing else. The result must pass
`llmgrader_validate`.

The manual is `docs/admin/buildcourse/unitxml.md` (elements) and
`docs/admin/buildcourse/rubrics.md` (rubrics). The sections cited below are
in those pages.

## Filling a unit from existing material

The usual request is a whole unit at once: "Write unit 3 from `hw3.pdf` and
`hw3_soln.pdf`." Read the instructor's files first. Then make stop 1 a single
proposal for the whole unit: a table with one row per question (what it asks,
parts and points, binary or partial credit, tier). Don't send one proposal
per question. Draft, validate, and show the whole unit at stop 2. Follow the
source's numbering and point values unless the instructor says otherwise. A
problem whose answer is code with plots is a file submission
([The response type](question.md#the-response-type)). One whose answer is a drawing or a
physical build needs the instructor's choice: an image the student uploads, a
text answer that describes it, or leaving the problem out. Flag it in the
proposal; don't pick for them.

Use only material the instructor gives you for this. Never take it from a
student's submission.

## The response type

For a new question, work out how students answer it, and say why in one line of
the proposal. Ask only if it is unclear.

| Type | When it fits | In the XML | Example |
| --- | --- | --- | --- |
| **Typed answer** | Text, math, short code, or a photo of handwritten work | Nothing extra | [calculus.xml](examples/calculus.xml) |
| **File submission** | Files that can be named in advance. Plots are seen, and every student is graded on the same files | `<submission>`: see [files.md](files.md) | [file_submission.xml](examples/file_submission.xml) |
| **Open project** | Files that can't be named in advance. The answer is text with a link to a GitHub repository, public or private, and the model reads the files that it needs | `<tool>repository</tool>` | [open_project.xml](examples/open_project.xml) |

**Say the limits of an open project** when you propose one: the model
chooses what to read, up to 40 files, so it can miss one; it cannot read PDF
files; and a private repository needs a token that the student saves on the
portal. The feedback names the commit and the files that were read. If the main
files can be named, suggest a file submission. A question is never both, and
`repository` never goes with `web_search`.

## 1. Find a model to work from

A question modeled on a working one comes out right far more often than one
written from a description of the format. Look, in this order:

1. **This course's own units**: a question of the same kind (derivation,
   code, design, short answer) and the same grading mode. Its conventions
   are the course's: how the solution is laid out, how big the rubric items
   are, how grading notes are written.
2. **The shipped examples**, one for each [response type](question.md#the-response-type).
   The largest is [examples/calculus.xml](examples/calculus.xml).
   It has a binary question with a `one_of` group, a partial-credit question,
   and a multi-part partial-credit question with a solution image.
3. **The LLM Grader repository's `example_repo/`**, if it is in the
   workspace. `unit3/circuits.xml` has feedback-only items, and the
   `tests/` folders have grading tests.

## 2. Stop 1: agree on the question before writing XML

For a new question, or a rewrite, propose:

- what it asks, in a sentence or two;
- its parts, their labels and points;
- **binary** (`<partial_credit>false`: pass or fail) or **partial credit**
  (points added per rubric item);
- the model tier (`preferred_model`): `simple` unless the answer has several
  dependent steps (`standard`) or is a project, report or web-search task
  (`complex`). Never use a concrete model id. See `unitxml.md#why-you-should-set-it`;
- the question you're modeling it on.

Wait for the instructor. A small edit they've already described exactly (fix
a typo, change one point value) needs no proposal; it goes straight to stop 2.

## 3. Draft

Write the question text, solution, parts, rubric and grading notes together,
because each is checked against the others.

**Question text.** Everything a student needs to answer is in it: given
values, required form, what to show. HTML in CDATA, math as `\( ... \)`.

`<condition>`, `<display_text>` and `<notes>` are plain XML, not CDATA, so
a matrix's `&` or a `<` in them must be written `&amp;` and `&lt;`. Better,
write matrices there as `[[0, -1], [1, 0]]`.

**Solution.** Complete, with the reasoning. The grader compares the
student's work against it, so a step left out of the solution is a step the
grader can't check.

**Rubric.** Each item is one piece of evidence the grader can point to in
the student's answer (`rubrics.md#overview`).

- **Name the item after the evidence that earns it.** The grader anchors on
  `<display_text>` more than on `<condition>`. A label that describes a
  property the right answer happens to have, such as "Square computed from
  the registered input", gets awarded to wrong answers that also have it.
  Describe the evidence instead, such as "Square carried in a register".
  Test each label against the likeliest wrong answer, such as a sign flip,
  a transposed matrix or an off-by-one. If the label is also true of that
  answer, rewrite it: "signed sines off the diagonal" fits the transpose,
  but "−sin θ top right, +sin θ bottom left" doesn't.
  For an all-or-nothing item, give a countable test in the condition.
  If a later part gives credit for correctly carrying forward an earlier
  mistake, its label can't name the correct value: write "Slope from their
  f'(x) at x = π", not "Slope f'(π) = −π²".
- **Partial credit:** positive items should add up to the part's points
  under `sum_positive`. Size deductions so no single minor mistake dominates.
  Don't start `display_text` with the part label.
- **Binary:** `fail` only for decisive errors. Use `notes` for valid
  alternative methods, and `one_of` groups only for alternatives
  (`rubrics.md#optional-grouping-for-rare-cases`).
- **Don't count the same evidence twice** (`rubrics.md#avoiding-double-counting`).
- **Feedback-only items** (`scored="false"`) ask the grader to work
  something out on the student's answer, such as checking limits or tracing
  steps, and award nothing (`rubrics.md#feedback-only-items`).

**Grading notes** say what the solution and rubric can't: acceptable
variants, what not to penalize, common equivalent forms.

**`<show_thinking>`** lets students see a summary of Claude's thinking, which
can quote the solution and the rubric. Add it only if the instructor asks, and
tell them that (`unitxml.md`, `<show_thinking>`).

**`<rubrics student="after_grading">`** keeps the rubric from students until they are
graded. Add it only if the instructor asks. Tell them that any grade shows the labels, so
write labels that don't give the answer away, and ask whether the solution should be
`mcp="private"` too (`rubrics.md#hiding-the-rubric-until-grading`).

**Images** go under the config's `<assets>` and are referenced as
`/pkg_assets/<destination>/<file>`. Never write the `/c/<course>/` prefix:
the portal adds it. A solution figure is sent to the grading model, so use
PNG, JPEG, GIF or WebP, not SVG. If you add an asset entry to the config,
that's a config change: see [package.md](package.md).

**Editing an existing question.** Change only what was asked. Keep the
`qtag` unless the instructor asked to rename it. Renaming it, or changing
its points or parts in a unit already uploaded, is stop 3.

## 4. Validate

```
llmgrader_validate <unit file>
```

Fix every `ERROR` it reports. Read every `WARNING`: "not listed under
`<units>`" means the unit isn't in the package yet (see
[package.md](package.md)).

If the unit has grading tests (`<unit_test>` files naming it, usually in
`tests/` beside it), also run the free check:

```
llmgrader_test check <test file>
```

The test file names its unit. `--unit <file>` checks it against another one,
such as a draft.

A rubric edit can orphan a test case that asserts on an item you renamed or
removed. Report what it finds. Don't rewrite a test case's expectations to
make it pass: what a case should score is the instructor's call.

## 5. Stop 2: show the instructor

Show the question as it now reads, and the rubric. Use the full text for a
new question and `git diff` for an edit. Say that it validates, which model
you followed, and anything you weren't sure of, such as an item whose
wording might award the wrong answer or a point split you guessed.

Whether the rubric grades real answers correctly is only known by grading
some, which costs money (stop 4). Offer it. If the instructor wants it, the
`llmgrader-grading-tests` skill takes over
([SKILL.md](../llmgrader-grading-tests/SKILL.md)): you write test answers and
the results they should get, or a model answers the unit blind.
