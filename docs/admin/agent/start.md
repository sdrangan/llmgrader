---
title: The Agent's Setup Guide
nav_exclude: true
has_children: false
---

<!-- Generated from llmgrader/agent/guide.md, which `llmgrader_guide` prints.
     Edit that file and copy it here; tests/agent/test_guide.py holds them equal. -->

# Setting up LLM Grader with an agent

This guide is for a coding agent asked to set up a course on LLM Grader, for
example: "Set up a robotics course using llmgrader
(github.com/sdrangan/llmgrader)." It is the version installed with this copy
of LLM Grader; `llmgrader_guide` prints it.

**Do not work inside the `llmgrader` repository.** It is the engine, and
its `CLAUDE.md` is for developing it. The instructor's work happens in two
repositories of their own: a private **course repo** (units, rubrics,
solutions) and, if they have no portal yet, a small **portal repo** (what
Render deploys). The `llmgrader` clone sits beside them, read-only: you read
its examples, schemas and docs, and never edit it.

```
repos/
  llmgrader/     the engine: read-only, updated with git pull
  robotics/      the course repo: units, rubrics, solutions (private)
  my-portal/     the portal repo, only if they have no portal yet (private)
```

**Local first.** Everything up to step 4 runs on the instructor's own
machine and needs no Render, no Google setup and no portal: they build a
course, preview it in a local copy of the portal, and grade their own
answers. Most instructors should do that before deciding to deploy, and a
first session usually ends at step 4. Don't start on a portal (step 5) until
they ask for one.

Work through the steps in order, but start from what already exists: a
session that resumes a half-finished setup checks each step's "done when"
and skips what is done. Each step names where it **stops**: there you report
and wait for the instructor. Never run a command that costs money, creates
something on their accounts, or reaches students without their go-ahead.

**If a command is blocked or fails**, give the instructor the exact command
to run (or to allow) and wait. Don't write by hand the files a command would
have written -- `llmgrader_agent_setup --init`'s skills and settings, or a
course that `llmgrader_validate` has not checked -- and don't read LLM
Grader's source to work around it.

**If the course needs something LLM Grader doesn't do**, say so, offer the
supported way round it, and offer to draft a feature request for the LLM
Grader repository. Don't change LLM Grader from the course's session: a new
feature is made in a session working in that repository.

## 1. Find out what exists

Ask the instructor, in one message:

- Is there existing **course material**: problem sets and solutions, slides,
  a repo? Where?
- Is there already a **course repo** for LLM Grader?
- The course number, title and term.
- Is there already an LLM Grader **portal** for this course or their
  department (a URL, or a portal repo)? None is needed to start: say they
  can try the course locally first.

**Stop** until they answer. Don't guess a course number or invent a portal.

## 2. Install LLM Grader

**Check first.** If `llmgrader_guide --path` runs, LLM Grader is already
installed in this environment: skip the install. When that path is inside a
clone (`.../llmgrader/llmgrader/agent/guide.md`), that clone is the one to
use; read it, don't clone another.

Otherwise, clone it beside where the course will live, and install it
editable in a virtual environment:

```
git clone https://github.com/sdrangan/llmgrader.git
python -m venv .venv            # then activate it
pip install -e ./llmgrader
```

Say which environment you are installing into before you install, and use
one the instructor's editor terminal will also use. Keep it outside the
course repo, or make sure `.venv/` is ignored there. A clone, not a plain
`pip install`: the course-authoring skill reads its `example_repo/`, and the
local preview runs its `run.py`.

**Done when** `llmgrader_validate --help` and `llmgrader_guide` run.

## 3. Create the course repo

If there is none yet: a new, empty folder beside `llmgrader`, as its own git
repository (`git init <folder>`). **Stop** before creating a repository on GitHub: ask whether
they want one, and that it be private. Course solutions must never be
public. `gh repo create <name> --private` does it if `gh` is signed in;
otherwise ask them to create an empty private repo.

Then, in the course folder:

```
llmgrader_agent_setup --init
```

It installs the LLM Grader skills into `.claude/skills/`, ignores the build
output, and allows the free commands. From here the
**`llmgrader-course-authoring`** skill governs everything about the course:
the course id (permanent: it stops for the instructor), the units, filling a
unit from their homework, validation, the package and the preview. If your
agent does not load it on its own, read
`.claude/skills/llmgrader-course-authoring/SKILL.md` and follow it.

The manual for this step is `docs/admin/gettingstarted/buildcourse.md`.

**Done when** `llmgrader_validate` passes in the course folder and at least
one unit has a question.

## 4. Preview locally

The portal runs on the instructor's laptop from the `llmgrader` clone,
serving the course straight from its built package. Nothing is deployed and
no sign-in is needed.

1. Build the package in the course folder (the authoring skill's package
   step): `create_soln_pkg` writes `soln_package/`. For one unit's questions
   and solutions as a page, `create_qfile --input <unit file> --soln` is
   quicker.
2. Give the instructor the command, from the `llmgrader` folder, with the
   environment of step 2 active:

   ```
   python run.py --soln_pkg ../<course folder>/soln_package
   ```

   It is a server they start and stop (Ctrl+C). If you can run a background
   process and show a page beside the conversation (the Claude desktop
   app's browser pane), offer to start it and open it there instead, and
   stop it when they're done. They open `http://127.0.0.1:5000/`, pick the
   course, and add their OpenAI key under **File -> Preferences**
   themselves; never enter a key for them. Grading costs a fraction of a
   cent per question, on their key.
3. Suggest they answer **badly on purpose**: a right answer with a step
   missing, a right answer by another method, the classic mistake. When a
   score is wrong, they tell you what they answered and what they expected,
   and the authoring skill changes the rubric. Rebuild the package and
   restart the server to see a change.

**If they ask to see the example course** -- a finished course, before or
instead of their own -- it is already built in the clone: from the
`llmgrader` folder, `python run.py --soln_pkg example_repo/soln_package`.
Give them the command the same way, and point them at
`example_repo/unit1/calculus.xml` to see the question, solution and rubric
behind what they graded.

To see the admin pages locally too, they set `LLMGRADER_AUTH_MODE=dev-open`
before starting it (`docs/admin/deploy/local.md`). Never on a public
server.

**Done when** the instructor has graded their own answers locally. **Stop**
here: more units are the authoring skill again, and a portal is step 5, only
when they say they want students on it.

## 5. A portal, only when they want one and have none

If step 1 named a portal, skip this step: the course is added to it in
step 6. Never set up a second portal for an instructor who has one.

A portal is a small private repo made from the public template
`sdrangan/llmgrader-portal-template`, deployed on the instructor's own
Render account. **Stop** before creating it. Then:

```
gh repo create <portal-name> --private --template sdrangan/llmgrader-portal-template
```

or ask them to click **Use this template** on the template's GitHub page. It
is never a fork, and it holds no course content.

The rest happens in dashboards only the instructor can sign in to. Walk them
through it one step at a time, waiting after each:

1. A **Render** account, linked to GitHub. A disk needs a paid instance:
   say so before they pick one.
2. A **Google OAuth client**, for sign-in: `docs/admin/setup/oauth.md`.
   This is the hardest step; go slowly. The redirect URI is
   `https://<service-name>.onrender.com/auth/callback`, where the service
   name is the `name` in the portal repo's `render.yaml`.
3. **New -> Blueprint** in Render, picking the portal repo, and entering the
   values it asks for: `docs/admin/deploy/render.md`.

Never create a Blueprint for a portal that is already running: a new service
gets a new, empty disk. Never put secrets in either repo.

**Done when** the portal URL loads and the instructor can sign in as admin.

## 6. Load the course into the portal

Rebuild the package in the course folder (the authoring skill's package
step): `create_soln_pkg` writes `soln_package.zip`. The instructor uploads it in the
portal's **Manage Courses -> Add Course** (`docs/admin/buildcourse/upload.md`).
You cannot do this step: it needs their admin sign-in, and it puts the course
in front of students. **Stop** and give them the path of the zip.

**Done when** the course appears at `https://<portal>/c/<course_id>/`.

## 7. Hand off

Tell the instructor, in their terms:

- the portal URL, and the course URL, `/c/<course_id>/`, to give students;
- that students bring their own OpenAI or Claude key, entered in the portal;
- how to add the next unit: ask you to "write unit 2 from hw2.pdf and its
  solutions", in the course repo;
- optionally, other ways for students to work, in their own files or with an
  agent: `docs/admin/students/index.md`. The authoring skill does these;
- what to try before they announce it: `docs/admin/students/launch.md`;
- optionally, the course MCP, which lets students' own assistants read the
  course: `docs/admin/mcp/deploy.md`.

Commit in the course repo only when they ask.
