# llmgrader-lab

For students in a course that grades labs with
[LLM Grader](https://github.com/sdrangan/llmgrader). Two commands: one copies a lab's starting files into
your repository, and one checks that your work is ready to submit.

It needs Python 3.10 or later and [Git](https://git-scm.com/). Your course may install it for you.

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

If `llmgrader_lab` is not found, use `python -m llmgrader_lab`. A longer guide is
[Doing a Lab](https://sdrangan.github.io/llmgrader/docs/student/lab.html).

## For instructors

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

`llmgrader_lab.rules` holds the rules for paths and links. The portal uses the same module.
