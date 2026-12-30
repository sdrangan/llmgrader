---
title: Your Workspace
parent: Getting Started
nav_order: 4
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
├── my-portal/     later, to put it online: what Render runs -- a private git repository
└── robotics-class/   later, for labs or students' own files -- a public git repository
```

You start with the first two.

## Why separate folders

They change on different schedules and belong to different people.

- **`llmgrader/`** is the engine, a clone of
  [github.com/sdrangan/llmgrader](https://github.com/sdrangan/llmgrader). You
  never edit it: you `git pull` it to get a new version. The agent reads it
  for the complete example course in `example_repo/` and the schemas, and the
  local preview runs from it. It is a plain clone, not a fork.
- **`robotics/`** is your course, and the only thing you and the agent write
  in. It is its own **private** repository, because it holds the solutions.
  The skills and the agent's permissions are committed in it
  ([Working with the Agent](./agent.md#llm-graders-skills)), so a TA or a cloud
  session that clones it works the same way you do. One repository per
  course.
- **`my-portal/`** appears only when you put a course in front of students. It
  is a tiny repository made from a template that pins an LLM Grader release;
  Render deploys it. One portal serves all your courses. See
  [Putting It Online](../deploy/).
- **`robotics-class/`** appears only if students get files from you: a lab's
  starting files, or a unit to answer in their own editor. It is **public**, so it
  can't be the one with your solutions. If the class already has a public
  repository, that is the one. See
  [The Public Class Repo](../students/classrepo.md).

The agent never creates a GitHub repository, or anything else on your
accounts, without asking first.

## One Python environment

LLM Grader is installed into a Python virtual environment, from the clone
(`pip install -e`, so a `git pull` takes effect without reinstalling). Its
commands -- `llmgrader_validate`, `create_soln_pkg`, `llmgrader_agent_setup`
and the rest -- run in that environment. The agent tells you which
environment it is installing into before it installs. Ask it to note the
environment's path in the course's `CLAUDE.md`, so later sessions use the
same one.

## Work in the course folder

After setup, start each session in the **course folder** (`robotics`): in
the desktop app, pick it from the menu under the message box; in a
terminal, run `claude` there. That's where the work is, and where the
skills and permissions are. The skills carry their own examples, so the
agent doesn't need `llmgrader` open beside it. To let it read the example
course and schemas too, add `llmgrader` as a second folder of the session
(`claude --add-dir ../llmgrader` in a terminal).

> **Treat `llmgrader` as read-only.** If the course needs something LLM
> Grader doesn't do, the agent says so and offers to draft a feature
> request; the change itself is made in a session working in the
> `llmgrader` repository, not from the course. That keeps `git pull`
> painless.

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

Check the install with `llmgrader_validate --help`. Then start a session in
the course folder, as above, and ask the agent for the skeleton: step 2 of
[Start Your Course](./buildcourse.md#2-create-the-skeleton).

## Updating LLM Grader

```bash
cd llmgrader && git pull
cd ../robotics && llmgrader_agent_setup     # update the course's skills to match
```

Review and commit the skills' diff in the course repository. A portal is
updated separately, by changing the release it pins: see
[Upgrading a Portal](../deploy/upgrade.md).

Next: [Developing Your Course](../buildcourse/).
