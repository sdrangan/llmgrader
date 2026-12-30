---
title: The student's lab tool
parent: Developer Guide
nav_order: 5
has_children: false
---

# The Student's Lab Tool

`lab_tool/` is `llmgrader-lab`, a package of its own with the commands that
students run: `llmgrader_lab start`, `check`, `copy_results`, `grade` and `agent_setup`. See
[Doing a Lab](../student/lab.md) and [Grading from the Terminal](../student/terminal.md) for what they do. It has no dependencies, since
students install it in every course.

The rules for paths, links and file types are in
`lab_tool/src/llmgrader_lab/rules.py`. **The portal uses a copy**,
`llmgrader/services/lab_rules.py`, and a test fails if the two differ. Edit the
first, then copy it over the second.

`grade` is a client of the portal, and uses the routes that the page uses: `/api/question`, `/unit`, `/api/models`,
`/grade/jobs` and `/api/sign`. **A change to one of these, or to `buildQuestionResult` in `dashboard.js`, has to keep
the versions of the tool that students already have working.** `tests/services/test_lab_grade_cli.py` runs the tool
against the real app, and compares its `results.json` with the page's own code.

The students' skill is `lab_tool/src/llmgrader_lab/skills/llmgrader-submit/SKILL.md`.

## Testing it

```bash
cd lab_tool
pip install -e '.[test]'
pytest
```

The tests use real git repositories, with a local one standing in for GitHub.
[`lab-tool.yml`](../../.github/workflows/lab-tool.yml) runs them on Linux, Windows
and Mac for every pull request that changes the tool, whatever its base branch.
Windows and Macs ignore capitals in file names, and GitHub does not.

## Releasing it

A push to `main` tests the package, builds it, and uploads it to PyPI if its version is not there yet. There is no token:
PyPI trusts uploads from that workflow file, in this repository.

**Once, before the first release.** The owner of the project does this:

1. On PyPI, open **Your account → Publishing**, and add a *pending publisher* for
   GitHub: project `llmgrader-lab`, owner `sdrangan`, repository `llmgrader`,
   workflow `lab-tool.yml`, environment `pypi`. The first upload creates the
   project.
2. On GitHub, open **Settings → Environments**, and create `pypi`. With a
   required reviewer there, each upload waits for an approval.

**For each release,** raise `version` in `lab_tool/pyproject.toml` and `__version__` in
`lab_tool/src/llmgrader_lab/__init__.py`, and merge that. A change without a new version is
not uploaded.

A version on PyPI cannot be replaced, only followed by a higher one.

The name `llmgrader` on PyPI belongs to an unrelated project. **Never write
`pip install llmgrader`** in any documentation.
