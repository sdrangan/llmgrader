# llmgrader-lab

For students in a course that grades labs with
[LLM Grader](https://github.com/sdrangan/llmgrader). It copies a lab's starting files into
your repository, runs the lab's own checks on your code, tells you whether your work is ready to submit, and has
the course's portal grade it.

It needs Python 3.10 or later, and [Git](https://git-scm.com/) for a lab that you submit from GitHub. Your course may install it for you.

```bash
pip install llmgrader-lab
```

## Start a lab

From your own repository, name the lab's folder in your copy of the course repository:

```bash
llmgrader_lab start ../course/labs/kde
```

This makes `labs/kde`. To put it somewhere else, add a folder: `llmgrader_lab start ../course/labs/kde .`

You can run it again to get a newer rubric. It never overwrites your work.

## Check it

After you commit and push:

```bash
llmgrader_lab check labs/kde
```

It checks that every file is there, committed and pushed, and that the repository is public. Then it prints
the link to paste into the portal. It does not check that your answers are right.

The names have to match exactly, capitals included. Windows and Macs ignore capitals, but GitHub does not, so
`check` compares with the names that Git has.

## A lab that you upload

Some labs let you upload your folder, or a zip of it, instead of a link. Then you need no Git and no GitHub:
`check` looks only at the files, and says what to choose on the portal. If your folder is on GitHub, it gives you
the link. Add `--upload` to upload the folder anyway.

Some labs also take a link to a private repository. The portal then needs a token for it, which you make once:
[Private Repositories](https://sdrangan.github.io/llmgrader/docs/student/private.html). This tool never asks for the
token.

## A lab with checks

Some labs come in parts, with checks that run your code. Your code writes its plots to `results/`. Run the
checks as often as you like, on one part or on all of them:

```bash
llmgrader_lab check labs/kde --part 1
```

When you want to keep a run, copy it to `results_final/`. Then commit and push, and get the link:

```bash
llmgrader_lab copy_results labs/kde --part 1
llmgrader_lab check labs/kde --part 1 --submit
```

Git ignores `results/`. The portal grades `results_final/`, so nothing is submitted until you copy it. If you
change your code after that, `--submit` says that the results are out of date: run `check` and `copy_results`
again. You can submit a run in which some checks failed.

You can check part 1 before you write part 2. If your code stops at a part that is not finished, the checks use
what it had done by then.

## Have it graded

```bash
llmgrader_lab grade labs/kde --feedback feedback.html
llmgrader_lab grade labs/kde --create_submission
```

This checks your work, has the course's portal grade it, and prints the feedback. The second line also writes
`submission.zip`, to upload to Gradescope. Grading uses your own API key, from `OPENAI_API_KEY` or
`ANTHROPIC_API_KEY`. The command asks first, and does not grade work again that has not changed.

For a project, run it in your repository with `--question` and the question's address on the portal.

`start` also adds a skill to your repository for AI agents such as Claude Code, so that you can say "Submit this for
grading and give me the feedback." For a project, `llmgrader_lab agent_setup` adds it. See
[Grading from the Terminal](https://sdrangan.github.io/llmgrader/docs/student/terminal.html).

If `llmgrader_lab` is not found, use `python -m llmgrader_lab`. A longer guide is
[Doing a Lab](https://sdrangan.github.io/llmgrader/docs/student/lab.html).

## For instructors

`"sources": ["folder", "zip", "github"]` in `lab.json` says how a lab can be submitted. Without it, only by a link
to GitHub. This needs version 0.4; an older one asks for GitHub.

A lab is a folder with a `lab.json`:

```json
{
  "format": 1,
  "lab": "kde",
  "title": "Lab: Density Estimation",
  "portal_url": "https://...",
  "files": [
    {"id": "code", "path": "lab.py", "alt": "lab.ipynb", "description": "All of the code"},
    {"id": "scatter", "path": "plots/scatter.png", "description": "The points"}
  ]
}
```

`start` copies everything else in the folder too. It replaces `lab.json` and `RUBRIC.md` each time, since those
are yours, and leaves any other file that is already there.

### Parts and checks

A lab with parts has `"format": 2`, and `parts` in place of `files`:

```json
"parts": [
  {"id": "points", "title": "Points",
   "files": [{"id": "code", "path": "lab.py"},
             {"id": "scatter", "path": "results_final/scatter.png"}],
   "checks": {"src": "checks.py", "function": "points", "time_limit": 120,
              "items": [{"id": "n-points", "description": "There are 500 training points"}]}}
]
```

```python
# checks.py
def points(checks):
    v = checks.run("lab.py")            # runs the program, and gives the variables it leaves
    checks.that("n-points", len(v["Xtr"]) == 500, f"there are {len(v['Xtr'])} points, not 500")
```

| Call | Passes when |
|---|---|
| `checks.that(id, ok, note)` | `ok` is true. The note says what is wrong, and is shown only when it fails |
| `checks.fraction(id, frac, note)` | `frac` is 1. Otherwise it says how far it got |
| `with checks.attempt(id):` | the block raises nothing |
| `checks.note(text)` | it adds a remark, and neither passes nor fails |

- An error in the student's code fails the checks that had not been reached, with the line it stopped at.
- `checks.py` runs in the student's Python, with the student's packages. **Students can read it,** so test a
  property, and not the answer itself.
- Round the numbers in a note. The last digits differ between computers.
- The checks have no points. The rubric does.

### One question with several parts

A lab can be one question that has parts of its own. Give the question's `labels`, and say which part each
file and check is for:

```json
"parts": [
  {"id": "kde", "title": "KDE", "labels": ["1", "2"],
   "files": [{"id": "code", "path": "lab.py"},
             {"id": "scatter", "path": "results_final/scatter.png", "parts": ["1"]},
             {"id": "width", "path": "results_final/width.png", "parts": ["2"]}],
   "checks": {"src": "checks.py", "function": "kde",
              "items": [{"id": "n-points", "description": "There are 500 training points", "part": "1"},
                        {"id": "best-width", "description": "The width is sensible", "part": "2"}]}}
]
```

Then `--part 1` means part 1 of the question. `check` still runs the program and every check once, and shows only
that part's. One record covers all of them, and `copy_results` copies the whole run. `check --part 1 --submit` looks
only at the files and checks of part 1. What names no part is for all of them. A lab without checks can have
`labels` and `parts` too, beside `files`. This needs version 0.3; an older one shows everything.

`llmgrader_lab.rules` holds the rules for paths and links. The portal uses the same module.
