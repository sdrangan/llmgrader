---
title: Your Workspace
parent: Getting Started
nav_order: 3
has_children: false
---

# Your Workspace

When you ask the agent to set up a course
([Start Your Course](./buildcourse.md)), it builds this layout in a folder of
your choosing. This page says what each part is and why it is separate, and
how to set it up by hand if you prefer.

```
repos/
├── llmgrader/     LLM Grader itself: read-only, updated with git pull
├── robotics/      your course: units, rubrics, solutions -- a private git repository
└── my-portal/     later, only if you deploy: what Render runs -- a private git repository
```

## Why three folders

They change on different schedules and belong to different people.

- **`llmgrader/`** is the engine, a clone of
  [github.com/sdrangan/llmgrader](https://github.com/sdrangan/llmgrader). You
  never edit it: you `git pull` it to get a new version. The agent reads it
  for the complete example course in `example_repo/` and the schemas, and the
  local preview runs from it. It is a plain clone, not a fork.
- **`robotics/`** is your course, and the only thing you and the agent write
  in. It is its own **private** repository, because it holds the solutions.
  The skills and the agent's permissions are committed in it
  ([Set Up the Agent](./agent.md#llm-graders-skills)), so a TA or a cloud
  session that clones it works the same way you do. One repository per
  course.
- **`my-portal/`** appears only when you put a course in front of students. It
  is a tiny repository made from a template that pins an LLM Grader release;
  Render deploys it. One portal serves all your courses. See
  [Deploying the App](../deploy/).

The agent never creates a GitHub repository, or anything else on your
accounts, without asking first.

## One Python environment

LLM Grader is installed into a Python virtual environment, from the clone
(`pip install -e`, so a `git pull` takes effect without reinstalling). Its
commands -- `llmgrader_validate`, `create_soln_pkg`, `llmgrader_agent_setup`
and the rest -- run in that environment. The agent tells you which
environment it is installing into before it installs. Make it the one VS
Code's terminal uses, so you and the agent run the same commands.

## Open it in VS Code

Once the course folder exists, open **both** folders in one VS Code window:

1. Open your course folder (`robotics`).
2. **File → Add Folder to Workspace...** and add `llmgrader`.
3. Optionally **File → Save Workspace As...**, so the pair reopens together.

Start the agent from the course folder, since that's where the work is and
where its skills are. Having `llmgrader` beside it lets the agent read real
working examples and the schemas, and lets you search both.

> **Treat `llmgrader` as read-only.** With both folders open, an agent may
> offer to change LLM Grader's own code when you only asked it to fix your
> course content. Unless you are working on the grader itself, say no. It
> keeps `git pull` painless.

From a terminal, `claude --add-dir ../llmgrader` run in the course folder
gives the same pairing.

## Setting it up by hand

The agent runs these for you. To do it yourself instead, from the folder that
will hold both:

```bash
git clone https://github.com/sdrangan/llmgrader.git
python -m venv .venv
source .venv/bin/activate              # Windows: .\.venv\Scripts\Activate.ps1
pip install -e ./llmgrader             # add [exams] to grade scanned exams

mkdir robotics && cd robotics
git init
llmgrader_agent_setup --init           # the skills, .gitignore, the agent's permissions
```

> **If PowerShell refuses to run the activation script** with a message about
> execution policies, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`
> and activate again. It applies only to the current window.

Check the install with `llmgrader_validate --help`. Then open the course in
VS Code as above, and ask the agent for the skeleton: step 2 of
[Start Your Course](./buildcourse.md#2-create-the-skeleton).

## Updating LLM Grader

```bash
cd llmgrader && git pull
cd ../robotics && llmgrader_agent_setup     # update the course's skills to match
```

Review and commit the skills' diff in the course repository. A portal is
updated separately, by changing the release it pins: see
[Upgrading a Portal](../deploy/upgrade.md).

Next: [Start Your Course](./buildcourse.md).
