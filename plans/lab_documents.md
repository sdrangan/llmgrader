# Plan: labs graded from a repository

**Status: approved (2026-12-28).** Written against `75a09d2` (0.6.0).

**Already here:** the example lab, `example_repo/labs/kde/`, and a draft of the
student's tool, `lab_tool/`, with its tests. Step 1 is built. The example's five submissions are also at
<https://github.com/sdrangan/llmgrader-lab-test>, for trying a real link. See
"State of the steps" and "State of the draft" at the end.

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

The docs page is written by hand. `--check` fails if the
public copy is out of date.

**Only `open` documents are copied.** In `RUBRIC.md`, a reference to a `tutor` or
`private` document gives its id and description. Grading notes are not published,
and neither is the solution. The command lists every file that it writes, and
nothing is pushed.

`RUBRIC.md` begins by saying that a score from the student's own agent is an
estimate, and that only the portal's counts.

## Skeletons

The lab's designer chooses, file by file, how much to give. Some labs give code
with parts to fill in, and others give nothing.

| `student` | The student gets |
|---|---|
| `full` | the whole file: a helper, or data |
| `skeleton` | the file with the marked parts removed |
| `none` (default) | nothing: they write it themselves |

```xml
<document id="ref-code" src="soln/lab.py" mcp="private" student="skeleton" to="lab.py">
  The reference program.
</document>
```

`student` is about the published lab folder, and `mcp` is about the assistant, so
a `private` reference can still ship a skeleton. **Validation refuses `private`
or `tutor` with `student="full"`.**

**Adopt `labkit`, and do not write a new one.** It is in `sdrangan/hwdesign`,
`hwdesign/labkit/` (about 630 lines, documented in `docs/instructor/labs.md`), and
hwdesign's labs use it now. Keep:

- its markers, `BEGIN SOLUTION`, `BEGIN TODO`, `BEGIN STUB` and `END SOLUTION`;
- the annotated file **is** the working solution, and only the student's is
  generated;
- a malformed marker is an error, never a guess;
- **every file in the lab's folder must be accounted for.** One that is not listed
  stops the publish. `lab.toml` said this for hwdesign; here the XML does, with an
  `<ignore>` list.

New:

- **Notebooks.** Markers work inside a code cell. A cell tagged `solution` is
  removed whole. **All saved outputs are removed**, or the answer plots would ship
  in the skeleton.
- A generated Python file or cell must still parse. If it does not, say which
  block needs a `BEGIN STUB`.
- **The grader gets the skeleton too,** labeled as given code, so that a student
  earns nothing for lines that were there from the start.

hwdesign keeps its own copy until it moves to this. Moving it is not part of this
plan.

### The example, annotated

This replaces `soln/kde_lab.py` in the example lab, as `soln/lab.py`, with its
plots made again. It was run, and `labkit` as it stands today made a clean
skeleton from it.

```python
"""Lab: density estimation. Run it from this folder: python lab.py"""
import matplotlib.pyplot as plt
import numpy as np
from sklearn.model_selection import train_test_split
from sklearn.neighbors import KernelDensity

# Use your own seed, so that your points are yours
seed = 1
rng = np.random.default_rng(seed)
n = 1000                               # 500 to fit, and 500 to test

# TODO:  Set the means and covariances of the two clusters.
#   mu[k] is the mean of cluster k, and cov[k] is its covariance
prob = np.array([0.6, 0.4])
mu = np.array([[-1.5, 0], [1.5, 1]])
# BEGIN SOLUTION
cov = np.array([[[0.6, 0.4], [0.4, 0.5]],
                [[0.2, 0.0], [0.0, 0.2]]])
# BEGIN TODO
# cov = ...
# END SOLUTION

# TODO:  Draw n points. First pick a cluster for each point.
#   X[i,:] is point i
# BEGIN SOLUTION
cluster = rng.choice(2, size=n, p=prob)
X = np.array([rng.multivariate_normal(mu[k], cov[k]) for k in cluster])
# BEGIN TODO
# cluster = ...
# X = ...
# END SOLUTION

# TODO:  Split the points into halves for training and test
# BEGIN SOLUTION
Xtr, Xts = train_test_split(X, test_size=0.5, random_state=seed)
# BEGIN TODO
# Xtr, Xts = train_test_split(...)
# END SOLUTION

# TODO:  Create a 2D scatter plot of the training points, with labeled axes
scatter_file = "plots/scatter.png"
fig, ax = plt.subplots(figsize=(5.4, 4.2))
# BEGIN SOLUTION
ax.scatter(Xtr[:, 0], Xtr[:, 1], s=9, alpha=0.6)
ax.set(xlabel="x", ylabel="y", title=f"{len(Xtr)} points", aspect="equal")
# END SOLUTION
fig.savefig(scatter_file, dpi=110, bbox_inches="tight")

# TODO:  Fit a KDE with a Gaussian kernel for each width.
#   Evaluate the density at the grid points G, and plot it in axes ax
kde_file = "plots/kde.png"
widths = [0.1, 0.25, 1.5]
x, y = np.linspace(-4.5, 4, 120), np.linspace(-3, 3.5, 120)
G = np.array([[xi, yi] for yi in y for xi in x])
fig, axes = plt.subplots(1, len(widths), figsize=(12, 3.6))
for ax, h in zip(axes, widths):
    ax.set(title=f"Width {h}", xlabel="x", ylabel="y")
    # BEGIN SOLUTION
    kde = KernelDensity(kernel="gaussian", bandwidth=h).fit(Xtr)
    density = np.exp(kde.score_samples(G))
    im = ax.pcolormesh(x, y, density.reshape(len(y), len(x)))
    fig.colorbar(im, ax=ax)
    # END SOLUTION
fig.savefig(kde_file, dpi=100, bbox_inches="tight")

# TODO:  Find the average log-likelihood per point for each width in htest,
#   using points that were not used in the fit. Set hbest to the best width
width_file = "plots/width.png"
htest = np.geomspace(0.05, 2, 25)
# BEGIN SOLUTION
loglike = [KernelDensity(bandwidth=h).fit(Xtr).score(Xts)/len(Xts) for h in htest]
hbest = htest[np.argmax(loglike)]
# BEGIN TODO
# loglike = ...
# hbest = ...
# END SOLUTION
fig, ax = plt.subplots(figsize=(5.4, 3.6))
ax.semilogx(htest, loglike, "o-")
ax.set(xlabel="Kernel width", ylabel="Log-likelihood per test point", title=f"Best width: {hbest:.2f}")
ax.grid()
fig.savefig(width_file, dpi=110, bbox_inches="tight")
```

A student sees, for example:

```python
# TODO:  Split the points into halves for training and test
# Xtr, Xts = train_test_split(...)
```

Fixed names such as `scatter_file` also put each plot where `<submission>` says it
will be. A student may still rewrite the file from scratch, as the submission
`good` does, and the rubric must allow it.

## Instructions

A feature that nobody can find is not finished. Each step ships with its own.

**For instructors**

- A guide page, **Writing a Lab**, under Developing Your Course: the XML, the
  documents and their levels, skeletons and markers, publishing, and testing the
  rubric with example submissions. It is built around the KDE lab, and has "Ask
  the agent" and "Where it stops for you" like the other pages.
- A new phase file, `lab.md`, in the `llmgrader-course-authoring` skill. Its
  stops: the parts and rubric before writing files; **the list of files that
  publishing will write, before it writes them**; and any paid run.
- `llmgrader-grading-tests` learns `<submission_dir>`.
- A blind skill test: from "make a lab where students ...", the agent ends with a
  lab that validates and a skeleton with no solution in it.

*Not an authoring MCP.* It was retired for the authoring skill
(`agent_guides.md`, Decision 2), and the same reasons hold: the work is editing
files in the instructor's repository, which an agent already does.

**For students**

- A guide page, **Doing a Lab**: the two repositories, `start`, `check`, commit
  and push, getting an estimate from their own agent, and pasting the link.
- **The course MCP explains it too,** with its existing tools. For a lab,
  `get_question` also returns the file list, the page's address, the `start` and
  `check` commands, and a short note on how to submit. The server's instructions
  say to read that when a student asks how to do or submit a lab.
- The generated `RUBRIC.md` begins with the same steps, for an agent that has no
  MCP.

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
- **Skeletons:** no line between `BEGIN SOLUTION` and the next marker appears in
  any published file, for Python and for a notebook, and no notebook output does.
  An unlisted file stops the publish. The annotated example gives a file that
  parses.
- `get_question` on a lab returns the file list and the commands.
- **Leak test for publishing:** sentinel text in the solution, the grading notes,
  and `tutor` and `private` documents appears in no published file.
- With a stand-in model, all five example submissions produce the right prompt.
  The real scores are a paid run, which Sundeep starts.
- A notebook's saved output does not reach the prompt.
- A unit with no `<documents>` gives the same prompt as before, byte for byte,
  when no student image is attached.

## Order of work

Each step includes its part of "Instructions".

1. **Documents, the submission list and references:** the schema, the package,
   fetching, the prompt, the checks, the example lab and `<submission_dir>`.
2. **MCP levels,** including the two existing tools above. Until this lands, do
   not release a lab to the live portal with a `private` document or anything in
   its `<solution>` that students should not read.
3. **Publishing and skeletons:** `labkit` moved in, `llmgrader_publish_lab`, and
   the annotated example.
4. **The student's tool:** `llmgrader-lab` finished and on PyPI.

## Left out

- **Running student code.**
- **Reading a private GitHub repository from the portal.** It needs a stored
  credential, and could disagree with the package version a grade is stamped
  with.

## Settled

- **Students upload nothing.** One link, and the lab says where files must be
  (Sundeep, 2026-12-28).

- **Skeletons are optional,** set for each file (Sundeep, 2026-12-28).

## Question for Sundeep

**The `mcp` default.** *Proposed:* `private` for documents, so that a forgotten
setting hides a file and does not expose it.

## State of the steps

**Step 1 is built.** `services/lab_documents.py`, `lab_submission.py` and
`lab_rules.py`, the guide page `docs/admin/buildcourse/labs.md`, and `lab.md` in
the authoring skill. The five examples have been fetched from the real test
repository. What it settled:

- `lab_rules.py` is a copy of the student tool's `rules.py`, held equal by a test,
  until `llmgrader-lab` is on PyPI and `llmgrader` can depend on it (step 4).
- A student whose files are not all there can choose to be graded without them.
- The commit comes from git's own listing of the repository, not GitHub's API,
  which limits requests by address.
- The leaks that step 1 itself would open are closed: `/unit` leaves documents out,
  and `get_grading_prompt` leaves out private ones.
- The blind skill test waits for step 3, since it ends with a skeleton. The page
  for students waits for step 4, which has the commands that it describes.

**Step 2 is built.** No new tool: `get_question` carries the `open` documents,
`get_solution` the `tutor` ones with its instruction, `get_rubric` says which can
be read, and `get_grading_prompt` names what it left out. A test calls every MCP
tool and student route and looks for sentinel text. `get_question` also returns a
lab's file list and how to submit it; the `start` and `check` commands join them in
step 4.

**Step 3 is built.** `services/lab_skeleton.py`, `services/lab_publish.py` and
`llmgrader_publish_lab`, the annotated example, and the `lab` blind test, **which
has not been run**. What it settled:

- The grader is sent a skeleton with the question that asks for that file, whether
  or not the rubric refers to the document.
- `mcp="open"` with `student="skeleton"` is refused too: an assistant could read the
  whole file.
- A comment that is nearly a marker, such as `BEGIN SOLUTION:`, is an error. In
  labkit it was an ordinary line.
- Rubric conditions are published, and an item's `<notes>` are not. `open` text
  documents go in `RUBRIC.md`, since no other file was planned for them.
- The example's `lab.py` also makes the `plots` folder, which a student who copies
  the lab does not have.
- `lab.json` has the portal's address when `llmgrader_config.xml` has `<portal>`.

**Step 4 is built, except the upload.** The tool's tests run on Linux, Windows and Mac,
`lab-tool.yml` uploads to PyPI on a tag, and the student page and the commands in
`get_question` and `RUBRIC.md` are in. What it settled:

- **A file renamed only in its capitals** (`Plots` to `plots`) keeps its old name in git
  on Windows and Mac, and so on GitHub. `check` now compares with git's names too, and
  gives the `git mv` to run.
- The link has the folder's name as git has it, for the same reason.
- `llmgrader` does not depend on `llmgrader-lab` yet. It is not on PyPI, so depending on
  it would break every install. `lab_rules.py` stays a copy until then.

Left: Sundeep sets up the PyPI publisher and pushes the first tag
(`docs/developer/labtool.md`). Then decide whether the dependency is worth more than the
copy, which a test already holds equal.

## State of the draft

`lab_tool/` was written before step 1, so treat it as a proposal:

- `start` and `check` work. Its tests use real git repositories, with a local one
  standing in for GitHub.
- `rules.py` has the rules for paths and links, and runs no command, so that the
  portal can use it. `lab.json` is described in `lab_tool/README.md`.
- `check` prints a link to the branch, not to a commit, so a student can push again
  and grade the same link. The portal records the commit.

The example's plots and scores were checked by hand. **GPT-5.6 Terra graded them on
2026-12-28, three times each, and every score was as expected,** with the right reason
in the feedback. So it did for three more submissions, which are not in the test
repository: the starting file filled in, a notebook, and a program in another style.
Eight submissions, 24 calls, about $0.59. Claude Sonnet 5.6 graded `stale-plot`,
`wrong-method` and `notebook` once each, as expected (about $0.12). It also said plainly
that the plot in `wrong-method` cannot come from its code, which GPT did not. One item was not
steady: `kde_plot` gave the notebook 1 or 2, since its plots come from the wrong width
and still look about right. The rubric was then rewritten as a model for instructors: each
item says which file settles it, what earns each score and what is not judged. GPT-5.6
Terra then graded all eight three times each with it: every score was as expected, and
the notebook got 9 each time (24 calls, about $0.58). No example has a right method with
a missing score plot, so that 1 of 2 is untested.
