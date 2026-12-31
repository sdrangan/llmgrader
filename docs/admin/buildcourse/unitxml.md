---
title: Unit XML Format
parent: Reference
nav_order: 2
has_children: false
---

# Unit XML Format 

Each unit in the course is described by a **unit XML file**.
This file defines the questions, reference solutions, grading rubrics and notes, point assignments, and other metadata needed by the LLM grader.
Two examples available in the repository at:

```
llmgrader/example_repo/unit1/calculus.xml
llmgrader/example_repo/unit2/python.xml

```

This document explains the structure and meaning of each element in the unit XML schema.
To have an agent write or revise questions, see
[Adding and Revising Units](./agent.md). Either way, check a unit after each
edit with [`llmgrader_validate <unit file>`](../reference/validate.md).

---

## 🧱 Overall Structure

A unit XML file has the following high‑level structure:

```xml
<unit id="...">
    <documents>...</documents>      <!-- file submissions only -->
    <question qtag="..." preferred_model="simple">
        <question_text>...</question_text>
        <solution>...</solution>
        <submission>...</submission> <!-- file submissions only -->
        <checks>...</checks>         <!-- file submissions only -->
        <partial_credit>...</partial_credit>
        <required>...</required>
        <show_thinking>...</show_thinking>
        <parts>...</parts>
        <tool>...</tool>
        <rubrics>...</rubrics>
        <rubric_total>...</rubric_total>
        <grading_notes>...</grading_notes>
    </question>

    <!-- Additional <question> elements -->
</unit>
```

The `<unit>` element is the root.  Each `<question>` element defines one question within the unit.

---

## How students answer

A question has one of three response types:

| Type | Use it for | In the XML | The model reads |
|---|---|---|---|
| **Typed answer** | Text, math, short code, a photo of handwritten work | Nothing extra | The text and the attached images |
| **File submission** | Files that you can name in advance. A [lab](./labs.md) is one use of it | [`<submission>`](./labformat.md#the-files-students-submit) | The listed files, plots included |
| **Open project** | Files that you can't name in advance | [`<tool>repository</tool>`](#-tool-element-optional) | The files that it chooses in the GitHub repository that the answer links to |

An open project has limits: the model chooses what to read, so it can miss a file, and it can't read
PDF files. If you can name the main files, use a file submission. A
question can't be both, and `llmgrader_validate` reports one that tries.

---

## 🏷️ `<unit>` Element

| Attribute | Required | Description |
|----------|----------|-------------|
| `id` | Yes | A unique identifier for the unit (e.g., `calculus`) |
| `title` | No | The unit's title |
| `unit_type` | No | What kind of unit this is: `problem_set` (the default), or a key you choose such as `midterm`, `final` or `quiz` -- lowercase letters, digits, `-` and `_`. Reported by the course MCP; the grader ignores it. |
| `semester` | No | When past material was given, as free text (`Spring 2026`). Reported by the course MCP. |

`unit_type` and `semester` matter for a past exam published to the course MCP
without appearing on the portal; see
[Past Exams and Unit Types](../mcp/units.md).

After its questions, a unit may also hold `<print>` blocks saying how it
prints as a paper exam or handout; the portal ignores them. See
[Printing a Unit as an Exam](./print.md).

The `<unit>` element contains one or more `<question>` elements.

---

## ❓ `<question>` Element

Each question is defined by a `<question>` block.

| Attribute | Required | Description |
|----------|----------|-------------|
| `qtag` | Yes | A short identifier for the question (e.g., `q1`, `Integration by parts`) |
| `preferred_model` | No | The difficulty tier that picks the grading model; see the `preferred_model` section below |

A question's points are set by its `<parts>`. A question typically contains:

- `<question_text>` — the question prompt (HTML allowed)
- `<solution>` — the reference solution (HTML allowed)
- `<slide_question>`, `<slide_solution>` — optional shorter versions for a slide
- `<partial_credit>` — `true` for points per rubric item, `false` for pass/fail grading
- `<parts>` — required: the parts and their points
- `<required>` — optional flag controlling whether the question is required in normal grading/export flows
- `<show_thinking>` — optional: `true` lets students see a summary of Claude's thinking
- `<tool>` — optional built-in tool request for the grader
- `<preferred_model>` — optional model hint for the grader
- `<rubrics>` — optional grading rubrics. `student="after_grading"` [hides them until a grade](./rubrics.md#hiding-the-rubric-until-grading)
- `<grading_notes>` — instructor notes for the grader

The `rubrics` and `grading_notes` elements are described in [Rubrics and Grading Notes](./rubrics.md).

---

## 📝 `<question_text>` Element

Contains the question prompt.  HTML is allowed and often wrapped in CDATA:

```xml
<question_text><![CDATA[
    <p>Find the derivative of \( y = a e^{bx} \).</p>
]]></question_text>
```

### Including Images in Question Text

If your question requires a diagram or figure, add the file or directory to the
`<assets>` section of `llmgrader_config.xml`. The unit XML should then reference
the packaged asset path using the `/pkg_assets/` URL prefix.

For example, if the config contains:

```xml
<assets>
    <asset>
        <source>unit1/images</source>
        <destination>unit1_assets</destination>
    </asset>
    <asset>
        <source>shared/func.png</source>
        <destination>unit1_assets/func.png</destination>
    </asset>
</assets>
```

Reference the image in your `<question_text>` using the `/pkg_assets/` URL prefix:

```xml
<question_text><![CDATA[
    <p>Consider the circuit shown below:</p>
        <img src="/pkg_assets/unit1_assets/circuit_diag.png" alt="Circuit diagram">
    <p>Find the output for the given inputs.</p>
]]></question_text>
```

The URL pattern is:

```
/pkg_assets/<asset-destination-path>
```

where `<asset-destination-path>` is the path created in the solution package by the
`<assets>` section of `llmgrader_config.xml`. For example, if an asset is copied to
`unit1_assets/func.png`, it is served at `/pkg_assets/unit1_assets/func.png`.

For backward compatibility, `create_soln_pkg` still recognizes an `images/` directory
next to a unit XML file and copies it to `<destination-stem>_images/`, unless an
`<assets>` entry already ships that folder and the unit does not link to the
`<destination-stem>_images/` name. New course packages should prefer explicit
`<assets>` mappings.

> **Note:** The `/pkg_assets/` path is served by the LLM Grader web application.
> When generating standalone HTML or PDF with `create_qfile`, pass the related
> `llmgrader_config.xml` (or keep it in a parent directory so it can be found
> automatically). `create_qfile` rewrites `/pkg_assets/...` URLs to local file
> paths for the generated document.

> **Write `/pkg_assets/...` exactly as shown.** The portal serves assets under
> the course they belong to -- `/c/<course_id>/pkg_assets/...` -- and adds that
> prefix itself when it loads your package, so that one course's question can
> never resolve a figure out of another course's package. Do not write the
> prefix by hand: the course id is assigned by the portal, and a hard-coded one
> would break as soon as the package is loaded into a differently-named
> course.

---

## 🧠 `<solution>` Element

Contains the reference solution.  Also supports HTML and CDATA.
This is what the grader uses to evaluate student responses.

`mcp` is optional, and says what a student's assistant may do with the solution
through the course MCP. `tutor`, the default, lets it read the solution, and asks
it to help the student reason and to show the solution only if asked. `private`
withholds it. A solution marked `open` is treated as `tutor`. The portal's grader
always sees the solution.

### File submissions and labs

`<documents>` lists reference files for the grader, `<submission>` lists the
files a student submits and where they may come from, and `<doc ref="..."/>` and
`<file ref="..."/>` point to them. `<checks>` names checks of yours that run on the
student's computer, and `<check ref="..."/>` points to one. A document's `student` attribute, `<ignore>`
and `<allow_shared>` say what students start from and what is published. See [Lab Format](./labformat.md).

### Slide Versions

`<slide_question>` and `<slide_solution>` are optional HTML, in CDATA, that
`llmgrader_fill_questions` puts on a slide in place of `<question_text>` and
`<solution>`. Use them when the full text is too long for a slide. The portal,
the course MCP and the grader ignore both. See
[Questions on Your Slides](./slides.md).

---

## 🧩 `<parts>` Element

Sets the question's points, and optionally breaks it into parts. Every
question has one. A question graded as a whole has a single part labelled
`all`:

```xml
<parts>
    <part>
        <part_label>all</part_label>
        <points>10</points>
    </part>
</parts>
```

A question in parts lists each one:

```xml
<parts>
    <part>
        <part_label>a</part_label>
        <points>5</points>
    </part>
    <part>
        <part_label>b</part_label>
        <points>5</points>
    </part>
</parts>
```

| Child | Description |
|----------|-------------|
| `<part_label>` | The part's label, as students see it and as rubric items name it in their `part` attribute |
| `<points>` | Points for this part |

The question's total is the sum of its parts' points.

---

## ✅ `<required>` Element (Optional)

Controls whether the question is treated as required by the grader and by submission/export workflows.

Example:

```xml
<required>true</required>
```

Allowed values:

- `true` — the question is required
- `false` — the question is optional

If omitted, the default is `true`.

Use `false` for questions that should remain available in the unit but should not be enforced as part of the standard required set.

---

## 💭 `<show_thinking>` Element (Optional)

Controls whether a student sees a summary of Claude's thinking while their answer is graded:

```xml
<show_thinking>true</show_thinking>
```

- `true` — it appears in the **Feedback** panel during grading, and stays above the feedback
  afterwards as a closed **Show thinking** section
- `false` — only admins see it (default)

**It can give the answer away.** The summary can quote the solution, the rubric, the grading notes and
any [private document](./labformat.md), so use it where students may see those, such as an optional
practice question. `llmgrader_validate` warns about each question that has it on.

A student sees only the thinking on their own answer. The portal keeps it in memory for about an hour,
and never in the database, a log or the submission file. It costs nothing extra. OpenAI models don't
show their thinking, so the setting does nothing with them.

---

## 🔏 `<digitalsign>` Element (Optional)

Controls whether the portal signs each grade and the student's submission file. See [Submission Signing Keys](../setup/gskeys.md).

Example:

```xml
<digitalsign>true</digitalsign>
```

Allowed values:

- `true` — the server signs each submission with the configured private key; the Gradescope autograder verifies the signature before accepting the file
- `false` — no signing is performed (default)

If omitted, the default is `false`.

Setting this to `true` requires that:

- `LLMGRADER_PRIVATE_KEY` is set as an environment variable on Render
- `LLMGRADER_PUBLIC_KEY` is set in the local environment where `build_autograder` is run

See [Submission Signing Keys](../setup/gskeys.md) for setup instructions.

---

## 🔧 `<tool>` Element (Optional)

Requests a built-in tool for the LLM grader when grading this question.

Example:

```xml
<tool>repository</tool>
```

A question can have one of two tools, and not both:

- `repository` — the model reads files from the student's GitHub repository, public or private
- `web_search` — the model searches the web and opens pages

### `repository`

Use it for an [open project](#how-students-answer). The student puts a link to a repository, or to a folder in
it, in the answer, with any notes on where to look. The portal opens the repository at its latest commit and shows the
model the list of files, and the model asks for the ones that it needs.

- **Private repositories** work with a token that the student saves on the portal. See
  [Private Repositories](../../student/private.md). The model never gets the token.
- **Limits:** up to 40 files, of which 10 are images, 12 requests to the model and 5 minutes. It can't read PDF files, so ask for Markdown.
- **The feedback** names the commit and the files that were read.
- **Cost:** a large project on a `complex` model can cost one or two dollars. Try one with
  `llmgrader_test run` first, which reads public repositories only.
- **Changing from `web_search`:** take out grading notes about searching, URLs and links that can't be opened. If the portal can't open
  a repository, it says so and grades nothing.

### `web_search`

Why use `web_search`:

Only OpenAI models can do this. Use it:
- when correctness depends on current external information rather than only the reference solution
- when students must analyze live documentation, standards, product details, or public web resources
- when you want the grader to verify claims against an authoritative source during evaluation

Use it sparingly. Most questions should rely only on the provided question text, reference solution, and grading notes. Web search is most appropriate when the question genuinely depends on information outside the course package.

If an unsupported tool value is provided, the grader ignores it and logs a warning during unit-package loading.

---

## 🤖 `preferred_model` Attribute (Optional)

Sets which model grades this question, as an attribute on `<question>`:

```xml
<question qtag="Exponential derivative" preferred_model="simple">
```

**Use a difficulty tier, not a model id.** The tier says how hard the question
is; the grader maps it to whichever model currently serves that tier, so your
course package keeps working across a model refresh without being edited.

| Tier | Use it for | Currently |
|---|---|---|
| `simple` | Short answers, single derivations, one-step problems | GPT-5.6 Luna |
| `standard` | Multi-part derivations, proofs, short code | GPT-5.6 Terra |
| `complex` | Projects, reports, long context, web search | GPT-5.6 Sol |

A concrete model id (`gpt-5.6-terra`) is also accepted, and is the right
choice only when you have a specific reason to pin one exact model — it will
go stale when the slate changes.

The newer `gpt-6-luna` (tier `simple`) and `gpt-6-sol` (tier `standard`) are
offered too, but as options only: no tier resolves to them yet. Note that
`gpt-6-sol` is the GPT-6 counterpart of Terra, not of `gpt-5.6-sol`.

The live list of models, their tiers and the current defaults is served by
`GET /api/models`.

If the attribute is omitted, the grader uses the `simple` tier default. If it
names something unrecognizable the unit still loads: the grader logs a warning
and falls back to that same default, so a typo degrades rather than breaking
your course. Retired model ids and the older tier names `cheap`/`mid`/`strong`
still resolve, with a deprecation warning.

`preferred_model` sets the *default selection*, it does not lock the question.
A student using their own API key can still choose another model in
**File → Preferences**.

### Why you should set it

If you pin the tier per question, students rarely touch the model selector at
all — which is the point. You know which of your questions are one-liners and
which are multi-step; a student picking from a dropdown does not, and a student
who guesses wrong gets either a needlessly expensive grading or a model that
loses the thread halfway through a derivation.

Rules of thumb:

- **Default to `simple`.** It handles most homework questions, and it was
  validated against real submissions from this course before being made the
  default.
- **Move to `standard`** when the answer has several dependent steps and an
  error in step 2 should not necessarily cost the student step 4 — proofs,
  multi-part derivations, short code.
- **Move to `complex`** for project plans, reports, anything with a long input,
  and anything using `<tool>`.
- **Do not upgrade "to be safe."** `complex` costs roughly 18x `simple` per
  graded question, and on routine work it does not grade better.

---

Next: [Checking a Course](../reference/validate.md).
