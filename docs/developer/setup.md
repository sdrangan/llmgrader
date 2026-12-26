---
title: Set-Up
parent: Developer Guide
nav_order: 1
has_children: false
---

# Set-up for Developers

Most of the set-up instructions are identical to general users -- see [Getting Started](../admin/gettingstarted/).  We point out a few minor differences.


## Python installation

[Clone](../admin/gettingstarted/workspace.md#setting-it-up-by-hand) the python package, as an
instructor does -- or, to send pull requests without write access, fork it
and clone your fork. A fork is for contributing to LLM Grader only; no portal
deploys from one. Then, you can follow all the remaining installation
instructions.
The one key difference is that you should install the python package in editable mode:  Specifically, use


```bash
pip install -e .
```

The `-e` flag means editable mode. Your environment points at the working copy
of the repository, so Python sees your local code changes immediately.

