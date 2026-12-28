# Plan: labs graded from a repository

**Status: approved (2026-12-28).** Written against `75a09d2` (0.6.0).

**Already here:** the example lab, `example_repo/labs/kde/`, and a draft of the
student's tool, `lab_tool/`, with its tests. Nothing in `llmgrader` itself is
built. The example's five submissions are also at
<https://github.com/sdrangan/llmgrader-lab-test>, for trying a real link. See
"State of the draft" at the end.

A lab is graded by the LLM on a rubric. The student submits **one link**, to a
folder in a public repository, and uploads nothing. Nothing is run. To grade well, the model needs to see what the right
plots look like and, often, reference code. Some of that may be shown to
students' assistants and some may not.

The first user is `introwireless-soln/labs/uav-antenna/uav-antenna.xml`. A small
example, `example_repo/labs/kde/`, comes with this plan and is the test case.

## Recommendation in brief

- **No new file format.** A lab is an ordinary unit XML with a `<documents>`
  and a `<submission>` list. The portal, validation, grading tests and MCP keep working.
- **A rubric refers to a document by id**, with an empty `<doc ref="..."/>`.
- **Each document has an `mcp` level**, using the three that materials have:
  `open`, `tutor`, `private`.
- **The lab says where each file must be,** and the portal fetches exactly those
  files from the student's repository. No searching.
- **No private GitHub access on the portal.** The files are already in the
  solutions repository, and go into the package.

## The XML

```xml
<documents>
  <document id="pattern-plot" src="plots/pattern.png" mcp="open">
    3D pattern of the drone antenna. The strongest direction is straight down.
  </document>
  <document id="results" src="results.md" mcp="tutor">
    Key numbers and common mistakes.
  </document>
  <document id="uav-code" src="soln/uav_lab.py" mcp="private">
    Reference solution.
  </document>
</documents>

<question qtag="Antenna patterns">
  ...
  <solution mcp="tutor">...</solution>
  <rubrics>
    <item id="pattern_shape" part="a" point_adjustment="+3">
      <display_text>Drone pattern has the right shape</display_text>
      <condition>The student's 3D plot shows the same pattern as
        <doc ref="pattern-plot"/>: one broad lobe, strongest straight down.
        Do not deduct for another viewing angle, color map or scale. If the
        lobe points up, award 2.</condition>
    </item>
  </rubrics>
</question>
```

- `id`: lower case, digits and hyphens, unique in the unit. No spaces.
- `src`: relative to the unit XML, inside the repository.
- The text of `<document>` is required. It tells the grader what the file is,
  and stands in for it where the file cannot be shown.
- `mcp` defaults to `private`, so a forgotten attribute hides a file.
- Types: images, Markdown, text and code, and `.ipynb`. A notebook is reduced
  to its code and text cells, as mirrored notebooks are now; its plots are
  listed as documents of their own.

`<doc ref>` is allowed in `<condition>`, `<notes>`, `<grading_notes>` and
`<solution>`. **It also decides what is sent:** a question's grading call
carries the documents that it refers to, and no others. No second list to keep
in step.

In a `<solution>` written in CDATA, `<doc .../>` is text, so it has to be found
there too, as `<img>` is today.

## The student's files

```xml
<submission type="github">
  <file id="readme" path="README.md">How to run it, and the answer to part (c)</file>
  <file id="code" path="lab.py" alt="lab.ipynb">All of the code</file>
  <file id="scatter" path="plots/scatter.png">The points</file>
</submission>
```

The question page shows this list, so the student knows where to put things. The
answer box becomes one field: the link to the folder.

**The portal fetches the files, not the model.** Today a repository is read with
the `web_search` tool. That is slow, costs tokens for pages nobody needs, can
miss a file, and may never see an image, so a plot could not be graded.
With a fixed list the portal can:

1. resolve the link to a commit, and store the commit with the grade;
2. fetch only the listed files at that commit;
3. **tell the student at once what is missing, before any paid call**;
4. send text files in the prompt, and images as images.

A rubric points to them with `<file ref="scatter"/>`, as it does to a reference
with `<doc ref="ref-scatter"/>`. A lab too open for a fixed list keeps `web_search`.

Limits:

- Only `https://github.com/<owner>/<repo>[/tree/<branch>/<folder>]`. The portal
  builds the addresses it fetches itself, follows no redirect to another host,
  and refuses `..` in a path.
- A size limit for each file and for the total. Larger images are scaled down.
- A notebook is reduced to code and text. **Its plots must also be saved as
  files**, at the listed paths.
- A private or missing repository gets a plain message, not a grade.
- GitHub limits requests without a token by address, and a whole class shares
  the portal's. Fetch files from the raw host, and keep each commit's files for
  a while.

A file's text is a student's answer, not an instruction. Text in it that
addresses the grader is ignored and reported.

## What the grader sees

Today, reference images follow the prompt as one unlabeled group, then the
student's images as another. A rubric item could not say which image it means.

- `<doc ref="pattern-plot"/>` becomes `[document: pattern-plot]` in the prompt.
- Each document is sent under a heading with that same name and its
  description: text documents in the prompt, and images as a text label
  directly before each image.
- The student's files are labeled in the same way: `[student file: scatter]`.
  A missing one says `[student file: kde -- not found at plots/kde.png]`.
- Attached images keep working for ordinary questions.
- The prompt says that document text is reference material and that a student's
  answer cannot change the rubric.

## What the MCP shows

| Level | Student's assistant |
|---|---|
| `open` | reads it |
| `tutor` | reads it with `TUTOR_INSTRUCTION`: use it for hints, show it only if asked |
| `private` | sees its id and description, and that it is not available |

A reader should not be told that a `tutor` document is secret. An assistant can
be persuaded to print whatever it can read, so anything that must not reach a
student is `private`.

**Three tools have to respect this:**

1. `get_solution` returns the whole `<solution>`. A question needs a level for
   it as well. *Proposed:* `<solution mcp="private">`, default `tutor`, which is
   today's behavior.
2. `get_grading_prompt` returns the portal's own prompt, **with the solution in
   it**. It must leave out private documents and a private solution, and say so,
   since the practice estimate is then less exact.
3. `get_rubric` returns conditions. A reference to a private document gives its
   id and description only.

`get_question` lists the question's open documents.

## In the package

Private documents must not go in `<assets>`: the portal serves those at
`/pkg_assets/...`, and a browser can open them. They go in a folder of their own
that no route serves. `open` images may be served, so that the question page can
show an expected plot.

The build copies each document, and fails on a missing file or a path that
leaves the repository.

## Checks

`llmgrader_validate` and the package build report:

- a `<doc ref>` that names no document (error);
- a document that no question refers to (warning);
- an id that repeats, or has a space or capital (error);
- a missing `src`, a missing description or an unknown type (error);
- a question whose documents add up to more than a set size (warning), with the
  size shown, since each grading call pays for it.

`llmgrader_test` sends the same documents as the portal.

## The student's tool

A student has two repositories side by side: a clone of the public course
repository, and their own, such as `myintro-works`.

```bash
# in myintro-works
llmgrader_lab start ../introml/labs/kde   # copy the skeleton into labs/kde
llmgrader_lab check labs/kde              # is everything there, and pushed?
```

**`start`** copies that folder. Naming it in full means that the tool never guesses
where the course repository is. It refreshes `lab.json` and `RUBRIC.md`, which are
the instructor's, and never overwrites any other file; it lists what it skipped.

**`check`** needs no key and makes no model call. It reports:

- each listed file: found, missing, empty, or at another path;
- files that are not committed, and commits that are not pushed;
- a repository that is private, or a remote that is not GitHub.

When all is well it **prints the link to paste into the portal**. It uses the same
rules as the portal, from one shared module, so the two cannot disagree.

**A small package of its own.** Installing `llmgrader` brings Flask, two model
SDKs, pandas and more: 57 packages, 195 MB. Students need none of it. The tool is
a separate distribution, `llmgrader-lab`, in a folder of the same repository. It
uses only the standard library and the student's `git`. `llmgrader` depends on it
for the shared rules. It goes on PyPI, uploaded by a GitHub workflow with trusted
publishing, so there is no token to keep. Sundeep creates the PyPI project. A
course lists it in its own `requirements.txt`, so students run no extra step.

The name `llmgrader` on PyPI is an unrelated project by someone else. No
documentation may say `pip install llmgrader`.

## Publishing a lab

`llmgrader_publish_lab labs/kde`, run in the private solutions repository, writes
into the public one:

| File | From |
|---|---|
| `labs/kde/lab.json` | `<submission>`: the file list, which `check` reads |
| `labs/kde/RUBRIC.md` | The question, the rubric and the points, for the student's own agent |
| `docs/labs/kde/images/` | The `open` images |

The skeleton files and the docs page are written by hand. `--check` fails if the
public copy is out of date.

**Only `open` documents are copied.** In `RUBRIC.md`, a reference to a `tutor` or
`private` document gives its id and description. Grading notes are not published,
and neither is the solution. The command lists every file that it writes, and
nothing is pushed.

`RUBRIC.md` begins by saying that a score from the student's own agent is an
estimate, and that only the portal's counts.

## The example lab

`example_repo/labs/kde/`: students draw 500 points from two clusters, plot them,
fit a kernel density estimate at three widths, and choose the best width. It has
the reference program and plots, the lab XML, and five submissions with the
score each should get. All but `good` lose two points:

| Submission | What is wrong | What catches it |
|---|---|---|
| `good` | Nothing; written differently from the reference | |
| `wrong-points` | One cluster has the wrong shape, in the code and the plot | The reference plot |
| `stale-plot` | The code is right, but the committed plot is an old one | **Seeing the plot** |
| `wrong-method` | The plot and text look right, but the code is wrong | **Reading the code** |
| `missing-plot` | A listed file is not there | The file check |

`stale-plot` and `wrong-method` matter most. A grader that sees only the code, or
only the plots, gives one of them full marks.

A test case names a folder with `<submission_dir>` in place of `<solution>`, and
is read as a repository would be, so the tests need no network. One more check,
by hand, uses a real public repository.

## Tests

- The prompt has each referenced document once, under its id, and no document
  that the question does not refer to.
- **Leak test:** sentinel text in a private document and in a private solution
  never appears in the answer of any MCP tool, page or route.
- An image label comes directly before its image, for both providers.
- A missing file is reported with no model call; so are a private repository, a
  link to another host, and a path with `..`.
- The commit is stored with the grade.
- `start` leaves an existing file alone. `check` finds each problem listed above,
  on repositories made for the test, and accepts and refuses the same folders as
  the portal.
- `llmgrader-lab` installs alone, with no other package.
- **Leak test for publishing:** sentinel text in the solution, the grading notes,
  and `tutor` and `private` documents appears in no published file.
- With a stand-in model, all five example submissions produce the right prompt.
  The real scores are a paid run, which Sundeep starts.
- A notebook's saved output does not reach the prompt.
- A unit with no `<documents>` gives the same prompt as before, byte for byte,
  when no student image is attached.

## Order of work

1. **Documents, the submission list and references:** the schema, the package,
   fetching, the prompt, the checks, the example lab and `<submission_dir>`.
2. **MCP levels,** including the two existing tools above. Until this lands, do
   not release a lab to the live portal with a `private` document or anything in
   its `<solution>` that students should not read.
3. **Docs:** a page on writing a lab, built around the example, and the
   `llmgrader-course-authoring` skill.
4. **For students:** `llmgrader-lab` with `start` and `check`,
   `llmgrader_publish_lab`, a skeleton for the example lab, and a page in the
   student guide.

## Left out

- **Running student code.**
- **Reading a private GitHub repository from the portal.** It needs a stored
  credential, and could disagree with the package version a grade is stamped
  with.

## Settled

- **Students upload nothing.** One link, and the lab says where files must be
  (Sundeep, 2026-12-28).

## Question for Sundeep

**The `mcp` default.** *Proposed:* `private` for documents, so that a forgotten
setting hides a file and does not expose it.

## State of the draft

`lab_tool/` was written before step 1, so treat it as a proposal:

- `start` and `check` work. Its tests use real git repositories, with a local one
  standing in for GitHub. It has run only on Linux: add Windows and Mac to CI,
  since `check` compares capitals in file names, which those systems ignore.
- `rules.py` has the rules for paths and links, and runs no command, so that the
  portal can use it. `lab.json` is described in `lab_tool/README.md`.
- `check` prints a link to the branch, not to a commit, so a student can push again
  and grade the same link. The portal records the commit.
- Not done: the upload to PyPI, `llmgrader` depending on it,
  `llmgrader_publish_lab`, and a skeleton for the example lab.

The example's plots and scores were checked by hand. **No model has graded them.**
