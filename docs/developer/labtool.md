---
title: The student's lab tool
parent: Developer Guide
nav_order: 5
has_children: false
---

# The Student's Lab Tool

`lab_tool/` is `llmgrader-lab`, a package of its own with the two commands that
students run: `llmgrader_lab start` and `llmgrader_lab check`. See
[Doing a Lab](../student/lab.md) for what they do. It has no dependencies, since
students install it in every course.

The rules for paths, links and file types are in
`lab_tool/src/llmgrader_lab/rules.py`. **The portal uses a copy**,
`llmgrader/services/lab_rules.py`, and a test fails if the two differ. Edit the
first, then copy it over the second.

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

A pushed tag builds the package, tests it and uploads it to PyPI. There is no token:
PyPI trusts uploads from that workflow file, in this repository.

**Once, before the first release.** The owner of the project does this:

1. On PyPI, open **Your account → Publishing**, and add a *pending publisher* for
   GitHub: project `llmgrader-lab`, owner `sdrangan`, repository `llmgrader`,
   workflow `lab-tool.yml`, environment `pypi`. The first upload creates the
   project.
2. On GitHub, open **Settings → Environments**, and create `pypi`. Add yourself as
   a required reviewer if each upload should wait for your approval.

**For each release:**

1. Raise `version` in `lab_tool/pyproject.toml` and `__version__` in
   `lab_tool/src/llmgrader_lab/__init__.py`, and merge that.
2. On `main`, tag it and push the tag:

   ```bash
   git tag lab-tool-v0.1.0
   git push origin lab-tool-v0.1.0
   ```

A version on PyPI cannot be replaced, only followed by a higher one. The workflow
stops if the tag and the version differ.

The name `llmgrader` on PyPI belongs to an unrelated project. **Never write
`pip install llmgrader`** in any documentation.
