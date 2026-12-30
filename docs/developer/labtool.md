---
title: The student's lab tool
parent: Developer Guide
nav_order: 5
has_children: false
---

# The Student's Lab Tool

`lab_tool/` is `llmgrader-lab`, a package of its own with the command that
students run, `llmgrader_work`: `start`, `check`, `copy_results`, `grade`, `copy_grades`, `submit`, `set_key` and `agent_setup`. See
[Do a Unit by Hand](../student/local.md) and [Do a Lab](../student/lab.md) for what they do. It has no dependencies, since
students install it in every course.

The rules for paths, links and file types are in
`lab_tool/src/llmgrader_lab/rules.py`. **The portal uses a copy**,
`llmgrader/services/lab_rules.py`, and a test fails if the two differ. Edit the
first, then copy it over the second.

The tool is a client of the portal, and uses the routes that the page uses: `/unit`, `/api/models`, `/grade/jobs` and
`/api/submission`. **A change to one of these has to keep the versions of the tool that students already have
working.** `tests/services/test_work_tool.py` publishes a unit, and runs the tool on it against the real app and the
real autograder.

`steps.py` runs a lab in steps, from the author's build file. The plan is
[`plans/lab_steps.md`](../../plans/lab_steps.md). `check` runs it through `runner.run_steps` and `parts.run_steps`, for
a unit whose `<checks>` has `steps=`. An `InstructionStep` runs nothing and has no `Outcome`, so no record knows of it; `Lab.to_do` finds the one to
show under `Next`. A `GradeStep` calls `grade.from_step`, and only for `--grade`.

`llmgrader_publish_lab` runs a lab in steps with `parts.run_steps`, once on the solution and once on the starting files. `Run.steps` and
`Run.grades` are for it alone, and are not in the saved record. `example_repo/labs/kde_steps` is the example. After a change to its
`checks.py`, `lab_build.py` or submissions, run its `tests/make_results.py`.

The students' skill is `lab_tool/src/llmgrader_lab/skills/llmgrader-work/SKILL.md`.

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
