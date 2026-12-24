---
title:  Installing the Python Package
parent: Setting Up LLM Grader
nav_order: 1
has_children: false
---

# Installing the Python Package

LLM Grader is packaged as a normal Python project. The package contains:

- the Flask web application used by the grading portal
- the XML/schema assets needed by the app
- command-line utilities for course-package creation and autograder packaging
- the agent skills that `llmgrader_agent_setup` installs into a course repo

## Which Install Do You Need?

How you get LLM Grader depends on what you are doing. None of them involves
forking the `llmgrader` repository.

| You want to | Do this |
| --- | --- |
| Author a course, run it on your laptop | Clone `llmgrader` and install it: [below](#clone-and-install) |
| Develop LLM Grader itself | The same, with an editable install; see the [developer's guide](../../developer/) |
| Run a public portal | Nothing on your machine. A portal repo made from a template pins a release, and Render installs it: see [Deploying on Render](../deploy/render.md) |

A clone gives you the example course and `run.py`, the local launcher. A
deployed portal never uses either: Render installs the release named in the
portal repo's `requirements.txt`.

## Create and Activate a Virtual Environment

A virtual environment is an isolated Python workspace for one project. It lets
you install this project's packages without affecting other Python projects or
your system-wide Python installation. Install Python 3.12 or a nearby
compatible version first.

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks script execution, you can either activate from `cmd.exe`
instead, or temporarily allow scripts in your user scope.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Once the environment is active, your shell prompt usually shows the venv name.

## Clone and Install

Clone the main repository directly -- no fork:

```bash
git clone https://github.com/sdrangan/llmgrader.git
cd llmgrader
```

Create and activate the virtual environment inside it, as above, then choose
an installation mode.

### Editable Installation (recommended)

```bash
pip install -e .
```

The `-e` flag means editable mode. Your environment points at the working
copy, so a `git pull` takes effect without reinstalling. This is the usual
choice for authoring, and the only sensible one for developing LLM Grader.

### Standard Installation

```bash
pip install .
```

This copies an installed version of the package into your environment. If you
later pull or change the source tree, you will need to run the install command
again.

### Optional extras

- `pip install -e ".[exams]"` adds what the
  [scanned-exam pipeline](../gsexams/) needs.
- `pip install -e ".[serve]"` adds gunicorn, the production server. You need it
  only to try the portal's start command locally; `run.py` does not use it.

## Verifying the Installation

After installation, these quick checks are useful:

```bash
python -c "import llmgrader; print('ok')"
python run.py --help
```

If both commands work, the package is installed correctly enough to continue.

## When to Reinstall

You usually need to reinstall only in these cases:

- you used `pip install .` and then changed or pulled source files
- you changed package metadata or dependencies
- you switched to a fresh virtual environment

If you used `pip install -e .`, normal Python source edits do not require a
reinstall.

## Troubleshooting

- If `python` points to the wrong interpreter, verify the virtual environment is
  activated.
- If the app starts but login or grading features fail, make sure you have also
  configured the required environment variables and API keys.
