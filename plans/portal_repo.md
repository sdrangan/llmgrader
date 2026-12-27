# Plan: deploy from a portal repo, and let an agent set a course up

Today an instructor deploys LLM Grader by **forking this repository** and
pointing a Render web service at the fork
(`docs/admin/deploy/render.md`, step 2; start command `gunicorn run:app`).
Course content already lives elsewhere -- one private solutions repo per
course, e.g. `hwdesign-soln` -- and reaches the portal as an uploaded
solution package. So the fork carries no course content. It exists only
because the deploy needs *something* to clone, and the thing it clones is the
engine.

This plan replaces the fork with a small **portal repo** that installs
LLM Grader as a pinned dependency, and then builds on that so a professor can
go from one sentence to a running course through a coding agent:

> "Set up a robotics course using llmgrader (github.com/sdrangan/llmgrader)."

Part 1 makes the package deployable as an installed package. Part 2 is the
portal repo and the move of existing portals to it. Part 3 is the agent's
entry point. Part 4 is how we check the whole flow. Part 5 is loading
courses without a manual upload.

---

## Motivation

A fork couples three things that change on different schedules and belong to
different people:

| What | Owner | Changes when |
| --- | --- | --- |
| The engine (this repo) | LLM Grader maintainers | a release |
| A deployment (admins, secrets, which courses) | whoever runs the portal | rarely |
| A course (units, rubrics, materials) | that course's instructors | constantly |

With a fork, an upgrade is a merge of upstream into every instructor's copy,
and it breaks as soon as anyone (or their agent) edits engine code in the
fork. The fork's tie to this repo is a git ancestry, not a version number,
so nobody can say which LLM Grader a portal runs. And an agent working in
the fork sees engine code, a `CLAUDE.md` written for developing the engine,
and no course -- the wrong context for an instructor.

The standard shape for a framework is a package plus content repos (MkDocs,
Sphinx, Quarto, Hugo): nobody forks MkDocs to write their docs. After this
plan:

```
sdrangan/llmgrader      the engine: installed, never forked or deployed
<instr>/robotics-soln   one per course, private: units, rubrics, materials
<instr>/my-portal       one per deployment, tiny: what Render deploys
```

A portal belongs to whoever runs it -- one professor with all their courses,
or a department running one for everyone. There is still no central
LLM Grader service: each portal runs on its owner's own Render account, so a
professor can try LLM Grader without asking anyone, and a weak course is
their page, not ours.

---

# Part 1 -- Make the installed package deployable

*Status: done, except `llmgrader_serve` (1.3 step 2). `v0.2.0` is tagged.
The guard in 1.1 is `tests/packaging/check_installed.py`.*

A non-editable `pip install` of the package today **does not ship the web
UI**. Checked on `2a43671`:

```
pip install .        # into a clean venv
ls site-packages/llmgrader/templates   # No such file or directory
ls site-packages/llmgrader/static      # No such file or directory
```

`[tool.setuptools.package-data]` lists only `schemas/*.xsd` and
`agent/skills/**/*`, and `MANIFEST.in` only the schemas. Every deployment so
far has run from a checkout, where the files are on disk anyway, so nothing
noticed. A portal repo that installs the package would serve a blank site.

### 1.1 Ship every runtime file

Add to `package-data`:

- `templates/**/*` and `static/**/*` -- the Flask UI (`Flask(__name__)` in
  `app.py` resolves them relative to the package, so no code change).
- `gradescope/*` -- `setup.sh`, `run_autograder`, `requirements.txt`, read
  by `scripts/build_autograder.py:28,152` via
  `Path(llmgrader.__file__).parent / "gradescope"`. Today
  `build_autograder` works only from a checkout.

Then audit for any other package-relative reads
(`Path(__file__).parent`, `llmgrader.__file__`, `importlib.resources`) and
add what they need.

**Guard it in CI.** One test job builds a wheel, installs it into a clean
venv *outside* the checkout, and runs: `create_app()` renders `/`; a static
asset returns 200; `build_autograder` finds its templates;
`llmgrader_agent_setup --list` lists the shipped skills. This is the test
that would have caught the gap above, and it is what keeps the package
honest once nobody deploys from a checkout.

### 1.2 Declare the server dependency

`gunicorn` is in `requirements.txt` but not in `pyproject.toml`
`dependencies`. A portal repo installs the package, not this repo's
requirements file. **Decided: a `serve` extra**, which keeps it out of
course-authoring installs; the portal template installs `llmgrader[serve]`.

`requirements.txt` and `requirements_strict.txt` stay for developing the
engine.

### 1.3 A start command that lives in the package

Render's start command must name something the package provides, not
`run.py` at this repo's root. Two steps:

1. **Now:** `gunicorn "llmgrader.app:create_app()"`. This already works:
   with no `soln_pkg`, `create_app` builds the registry from
   `LLMGRADER_STORAGE_PATH`, which is what `run.py`'s Render branch does.
   `scratch_dir` defaults to the relative `"scratch"`, used only with
   `soln_pkg`. Nothing else writes to the working directory when
   `LLMGRADER_STORAGE_PATH` is set; the clean-install check asserts it.
2. **Later:** an `llmgrader_serve` console script (matching the existing
   `llmgrader_*` names) that reads the same environment, takes `--port`,
   and execs gunicorn with the settings we recommend (workers, timeout).
   The template switches to it when it exists, and the gunicorn tuning
   stops being something each portal copies.

`run.py` stays as the local-development entry point
(`python run.py --soln_pkg ...`), and `CLAUDE.md` keeps documenting it.
Nothing deploys it.

### 1.4 Versions people can pin

`pyproject.toml` says `0.1.0` and has for a long time. Portals will pin a
version, so:

- Tag releases (`v0.2.0`, ...) and bump `version` with each. Semver, with
  the course file format and the portal's storage layout as the public
  surface: a change that needs `LLMGRADER_MIGRATE_COURSE_ID`-style
  migration, or a schema change that rejects old units, is a minor bump
  before 1.0 and a major one after.
- Portals pin a git tag:
  `llmgrader[serve] @ git+https://github.com/sdrangan/llmgrader@v0.2.0`.
  **No PyPI release is needed for this plan.** Publish to PyPI later if
  the git URL becomes friction; nothing here depends on it.
- A `CHANGELOG.md` with an "Upgrading" note per release saying what, if
  anything, the portal or course must change. An agent bumping a pin reads
  this.

---

# Part 2 -- The portal repo

## 2.1 The template

A new public template repo, `sdrangan/llmgrader-portal-template` (GitHub
"template", so "Use this template" copies it with no upstream link -- unlike
a fork):

```
my-portal/
  README.md        what this repo is, how to upgrade, link to the deploy guide
  requirements.txt llmgrader[serve] @ git+https://github.com/sdrangan/llmgrader@v0.2.0
  render.yaml      Render Blueprint: web service, disk, env var names
  .python-version  matches PYTHON_VERSION in the current guide
  CLAUDE.md        for an agent working in the portal repo: what lives here,
                   how to upgrade the pin, never put course content here
```

`render.yaml` describes everything in `docs/admin/deploy/render.md` steps 1-3
that is not a secret, so "New Blueprint -> pick the repo" replaces creating
a disk and a service by hand:

```yaml
services:
  - type: web
    name: llmgrader
    runtime: python
    buildCommand: pip install -r requirements.txt
    startCommand: gunicorn "llmgrader.app:create_app()"
    disk:
      name: grader-data
      mountPath: /var/data
      sizeGB: 1
    envVars:
      - key: LLMGRADER_STORAGE_PATH
        value: /var/data/
      - key: LLMGRADER_SECRET_KEY
        generateValue: true
      - key: LLMGRADER_GOOGLE_CLIENT_ID
        sync: false          # entered in the dashboard; never committed
      - key: LLMGRADER_GOOGLE_CLIENT_SECRET
        sync: false
      - key: LLMGRADER_GOOGLE_REDIRECT_URI
        sync: false
      - key: LLMGRADER_INITIAL_ADMIN_EMAIL
        sync: false
```

Check against Render's current Blueprint spec when writing it (disk plans,
`generateValue`, instance type); the shape above is the intent, not a
tested file.

Optional variables (`LLMGRADER_PRIVATE_KEY`, `LLMGRADER_MCP_TOKEN`,
`LLMGRADER_MCP_CODE`, `LLMGRADER_MIGRATE_COURSE_ID`) are listed in the
template's README with a link to where each is documented, not pre-declared:
a declared-but-empty variable is easy to mistake for a configured one.

The template contains **no Python code**. A portal that needs to change
engine behaviour is asking for an extension point (or a fork, knowingly);
it is not the default path.

### Why a separate template repo, not a folder here

A folder in this repo (`portal_template/`) is easier to keep in sync, but
"Use this template" and Render's "Deploy to Render" button both want a repo
root. Keep the template in its own repo, and have CI here render it from a
folder (`portal_template/`) on release, or simply bump its pin as part of
the release checklist. Decide when writing 2.1; either is fine.

## 2.2 Upgrades

An upgrade is a one-line PR to the portal repo that changes the tag in
`requirements.txt`. Render redeploys on merge. The portal owner (or their
agent) reads the CHANGELOG's "Upgrading" note first. Dependabot does not
track git-URL pins, so this is manual, or a small scheduled check later.

Rollback is reverting that PR. Storage-layout migrations must therefore
either be backward compatible for one release or say plainly in the
CHANGELOG that they are not.

## 2.3 Moving an existing portal (including ours)

For a portal currently deployed from a fork of this repo:

The database is on the disk (`/var/data/db/llmgrader.db`), not in the repo,
and the disk belongs to the service. So the submissions survive as long as
the service does: the move changes what the service deploys and touches
nothing it stores. Checked locally by running a checkout with
`gunicorn run:app`, then the installed package with the new start command, on
one storage directory: the submission rows and `courses.json` were unchanged.

1. **Back up first, and keep the copy off Render.** In the service's Shell:

   ```bash
   cd /var/data && python3 -c 'import sqlite3; sqlite3.connect("db/llmgrader.db").backup(sqlite3.connect("db/backup-before-move.db"))'
   ```

   This is SQLite's own backup, safe while the portal is running; copying the
   live file is not. Check it with `PRAGMA integrity_check` and a row count,
   then download it (Render documents `scp` for this), along with `courses/`,
   `pref/` and `soln_images/`. Student work: keep it out of every repo.
   Render's daily disk snapshots are a second line, not the first: Render
   advises against restoring a database from one.
2. Create `my-portal` from the template, pinning the tag that matches what
   the fork runs now (or the first release after Part 1).
3. In the existing service's settings, change the **start command** to the
   one in 1.3 and deploy, still from the fork. It works from a checkout too.
   It goes first because changing the repository deploys at once, and
   `run:app` does not exist in the portal repo.
4. In the same service, change the **repository** to `my-portal`. Keep the
   service, its disk and its environment variables, `LLMGRADER_STORAGE_PATH`
   above all. Do *not* create a new service from the Blueprint for a live
   portal: a new service gets a new, empty disk. Do not delete the old
   service or its disk.
5. Check: the course picker lists every course, the row count matches the
   backup's, a known submission is in the database viewer, `/mcp` answers.
   To go back, point the service at the fork again.

Course repos do not move. They are already separate, and the portal holds
only the packages uploaded from them.

Before doing this on the live portal, do it on a throwaway service with a
copy of the disk or a test course, and confirm Render keeps the disk
attached across a repository change. Do it between terms, not before a
deadline.

Once our own portal has moved, archive any fork-specific branches.

## 2.4 Docs

- `docs/admin/deploy/render.md`: rewrite around the template and the
  Blueprint. Step 2's "select your **fork** of `llmgrader`" goes away. Keep
  a short "deploying by hand" section for people who won't use Blueprints.
- New `docs/admin/deploy/upgrade.md`: bumping the pin, reading the
  changelog, rolling back.
- ~~New `docs/admin/deploy/migrate-from-fork.md`: section 2.3.~~ Dropped:
  ours was the only portal on a fork, and it has moved. The backup steps
  went into `upgrade.md`.
- `docs/admin/gettingstarted/requirements.md` and `quickstart.md`: replace
  "fork the repo" wherever it appears.

---

# Part 3 -- The agent's entry point

The professor's agent (Claude Code on the web, or any coding agent) starts
from the URL `github.com/sdrangan/llmgrader` and nothing else. It needs to
find out what LLM Grader is, what to install, and what to do next, without
reading the engine's source.

The pieces after setup exist: the authoring skill, `llmgrader_agent_setup
--init`, and an agent-first getting-started guide
(`docs/admin/gettingstarted/buildcourse.md`). What is missing is the step
before them -- getting from the URL to a course repo with the skills in it,
and to a portal -- and that step is what this part adds. In keeping with
`plans/agent_guides.md` Decision 2 (no authoring MCP), it adds no hosted
setup MCP either: setup is know-how plus CLI commands, which is what skills
and the installed package already carry, and a hosted bootstrap service is
the central LLM Grader this plan avoids.

There is no single standard file for "how to *use* this repo with an
agent". `CLAUDE.md` and `AGENTS.md` are loaded by agents *working inside* a
repo, which is the developer's situation, not the instructor's. The README
is the one thing every agent reads first. So:

### 3.1 Keep CLAUDE.md for contributors

This repo's `CLAUDE.md` is guidance for developing the engine (editable
install, `python run.py`, pytest). An instructor's agent that clones this
repo and loads it gets the wrong instructions. Add one line at its top:

> This file is for developing LLM Grader. To *use* LLM Grader for a course,
> don't work in this repo: see `docs/agents/start.md`.

### 3.2 A short README section near the top

"Using LLM Grader with an AI agent" -- three or four lines, exact commands,
no prose:

```
pip install "llmgrader @ git+https://github.com/sdrangan/llmgrader@vX.Y.Z"
llmgrader_guide        # prints the setup guide for this version
```

plus a link to `docs/agents/start.md`. It sits above the human
installation steps, because an agent reads from the top and stops when it
has a plan.

*As built (2026-12-25):* the README says **clone and `pip install -e`**, not
`pip install` from a tag. The course-authoring skill reads the clone's
`example_repo/`, and the local preview is the clone's `run.py`, which no
installed package has; every authoring page already assumed the clone. A
tag install for instructors waits for a local preview command (with
`llmgrader_serve`, 1.3). The guide page is `docs/admin/agent/start.md`, in
the existing "Working with an Agent" section, not a new `docs/agents/`.

### 3.3 The guide ships in the package

`llmgrader_guide` (new console script) prints a guide stored as package
data, so the instructions always match the installed version. A README on
`main` can be ahead of the tag a professor pinned; the installed guide
can't. `docs/agents/start.md` is the same text rendered for the docs site
(generate one from the other, or include the file). *As built:*
`llmgrader/agent/guide.md`, copied into `docs/admin/agent/start.md` under its
front matter; `tests/agent/test_guide.py` holds the two equal and checks the
guide's commands, flags and doc pages like a skill's.

The guide is short and is mostly the branch questions and the order of
work:

1. **Find out what exists.** Ask: Is there already an LLM Grader portal
   (repo or URL)? Is there existing course material (slides, problem sets,
   a repo)? Is there already a solutions repo for this course?
2. **Course repo.** Create it private (or ask the instructor to create an
   empty one, if the session cannot create repos), then
   `llmgrader_agent_setup --init` in it. From there the installed
   `llmgrader-course-authoring` skill governs: course id, units, previews,
   `llmgrader_validate`, `llmgrader_test check`, `create_soln_pkg`.
3. **Portal repo, only if none exists.** "Use this template" on the portal
   template, then walk the instructor through the steps only they can do,
   one at a time: Render account, New Blueprint, the secrets, and Google
   OAuth credentials. The Google step is the hardest; the guide links a
   click-by-click page for it (`docs/admin/setup/` has the material).
4. **Load the course into the portal** -- today, the instructor uploads
   `soln_package.zip` in Manage Courses. After 5.0, only the first time.
5. **Hand off:** the portal URL, the course URL `/c/<course_id>/`, and how
   students connect the course MCP.

Each step says what to check before moving on, and stops where the
instructor must decide or pay (the same stops the skills already use).

### 3.4 Setup skill

Step 1-5 above are themselves a workflow, so they become a skill,
`llmgrader-portal-setup`, following `plans/agent_guides.md` Part 1
(start from state, outcomes not tool sequences, point at the manual). It
ships in `llmgrader/agent/skills/` like the others. `llmgrader_guide` is
then mostly "install the skills here and follow them", and a session that
resumes a half-finished setup finds its place from state (does the course
repo exist and validate? is there a portal? is the course loaded?) rather
than from the top.

Where the setup skill is installed is an open question, because at step 0
there is no course repo yet to install into. Options: the agent follows
`llmgrader_guide` directly until the course repo exists and then installs
everything there; or `llmgrader_agent_setup --target` into the session's
user-level skills directory. Try the first; it needs nothing new.

### 3.5 `llms.txt` on the docs site

Add `/llms.txt` to the GitHub Pages site: a plain index pointing at
`docs/agents/start.md` and the admin guide's main pages. Cheap, and it helps
an agent that starts from the docs URL rather than the repo.

### 3.6 Later: a Claude plugin

The same skill(s) can be packaged as a Claude plugin, so a professor who
installs it can say "set up a robotics course with llmgrader" without the
URL. Same content; do it once the guide has survived Part 4.

---

# Part 4 -- Check it with a fresh agent

The test of Parts 2, 3 and 5 is not a unit test. `evaluation/skill_tests/` already
does this for the authoring skill (`run_blind.py` drives `claude -p` through
a scenario's messages in a folder outside the repo; `checks.py` scores each
phase), so the setup flow becomes new scenarios there: one per branch, with
checks such as "read `llmgrader_guide`, not engine source", "asked about an
existing portal before creating one", "stopped before each manual step".
Those runs can't do the Render and Google steps, so also, by hand, with each
change:

1. Open a fresh Claude Code on the web session with no repo context.
2. Type only: "Set up a robotics course using llmgrader
   (github.com/sdrangan/llmgrader)."
3. Play the professor: answer its questions, do the manual steps it asks
   for, and note every place it guesses, stalls, reads engine source, or
   asks something the guide should have answered.
4. Fix the README, the guide or the skill -- not the agent's prompt -- and
   repeat.

Do it for both branches: new course with no material, and "my material is
in repo X". Turn what the hand runs find into `checks.py` checks where they
can be checked automatically.

---

# Part 5 -- Load courses without a manual upload

Today a course reaches a portal by the instructor uploading
`soln_package.zip` (`/admin/upload`, `routes/api.py:1308`; Manage Courses
dialog, `docs/admin/deploy/courses.md`). It is the one step in the agent
flow that the agent can't do, and the one where the wrong-file hazard in
`plans/multicourse.md` decision 3 lives.

**Decision, 2026-12-27: push before pull.** 5.0 comes first: a token that can
replace one course's package, a command, and a workflow in the course's own
repo. 5.1 stays as later work. It would give the portal credentials for every
private course repo and rebuild packages at boot. With 5.0 the portal reads no
private repo, a boot builds nothing, and the build runs where its errors can be
read. If 5.1 is ever built, its *managed* courses refuse a token upload as they
refuse an admin's.

### 5.0 Release a course from a commit (first)

An agent commits an edit to `main` in the course's solutions repo, and the
portal does not change. When the instructor says to release, that commit goes to
the branch `portal`. A workflow there validates, builds and uploads the package,
and reports the version now served. The agent needs to reach GitHub only, and is
never given the token.

**Adding a course stays an admin's upload.** A token belongs to a course that
exists, so the first package goes through **Add Course** as now.

#### The token

- Created, replaced or revoked per course in Manage Courses, and shown once.
  It is `llmgup_` and 32 random bytes. The prefix makes a misplaced one easy to
  recognise.
- Stored as a SHA-256 hash with its creation time, in
  `courses/<id>/upload_token.json`. The last use goes in a file of its own, so
  that noting one can never write back a token revoked meanwhile. Not in `courses.json`, which every use would
  rewrite, and which the course list is built from. A slow password hash adds
  nothing to 32 random bytes.
- It opens the one address below and nothing else. Archiving a course stops its
  token. `LLMGRADER_MCP_TOKEN` and this never stand in for each other.
- Not offered under `run.py --soln_pkg`, which has no registry, or for the
  placeholder course of an empty portal.

**What the token is worth.** It cannot read grades, users or keys. But a package
holds HTML that the portal shows to everyone, admins included, and a script in it
would run with the reader's sign-in. So whoever holds the token, or can push to
`portal`, must be trusted like an admin. This is already true of whoever writes
the package an admin uploads. The docs say so plainly, and the token is treated
as a production secret.

#### The address

`PUT /api/courses/<course_id>/package`, the zip as the body, and `GET` for what
is served, both with `Authorization: Bearer <token>`.

- **Refused before the body is read:** no token, a wrong or revoked one, an
  unknown or archived course. All get the same 401, after a constant-time
  comparison in every case. Header only, no session read or set, and required in
  `dev-open` too.
- **Limits:** 200 MB zipped, 600 MB unpacked, 10,000 files, and a declared
  length. (hwdesign's package is 40 MB, 54 MB unpacked.) Paths and sizes are
  checked before extracting: no absolute path, `..`, drive letter or link. The
  size is counted again while unpacking, since a zip can misstate it. `Add
  Course` and `/admin/upload` get the same check.
- **`GET` returns** the version, the content hash, and the units with their
  questions, each with a hash. That is slightly more than the version alone, and
  it is what lets `--dry-run` and the run summary name what changed. The names
  are already public, and a hash says only whether a question differs.
- **One loader for both routes**, `Grader.save_uploaded_file`, with two fixes:
  - **An invalid unit now refuses the package.** Today the upload is accepted and
    the unit silently disappears from the course, though `upload.md` says it is
    refused (checked 2026-12-27: two units, one invalid, answered 200 and left
    one). Merely being empty is still allowed, for a skeleton.
  - **A failure after the swap puts the old package back.** Today it does not.
- **Removed questions are refused**, with their names, unless the request says it
  is intended. A question is its unit's name and its `qtag`, because saved
  answers are kept under both. So renaming a unit counts, even when its `<id>`
  keeps its links working, and the message says it looks like a rename. The
  admin page does not refuse, but its message names what was dropped.
- **A refused archive is not kept** in `uploads/`. It keeps the newest three, so
  three bad tries would push out every good one.
- **Each load is recorded** in `courses/<id>/package_log.jsonl`: time, version,
  the version it replaced, the source commit, and `token` or `admin`. Manage
  Courses shows the latest.
- Nothing logs a request header. The portal has one worker, so an upload holds up
  everyone while it arrives, as an admin's does now. An unchanged package is not
  sent at all.

#### The command

```
llmgrader_upload                  # validate, build, upload, read back
llmgrader_upload --dry-run        # says what would change, sends nothing
llmgrader_upload --allow-removed  # dropping a unit or question is intended
llmgrader_upload --allow-dirty    # upload what no commit records
```

- It runs in the solutions repo and takes the course id from
  `llmgrader_config.xml`, which must have a `<course_id>`.
- **The portal's address is `<portal>` in that file's `<course>`**, optional, and
  `--portal` wins over it. The file already says which course this is, so it can
  say where the course lives. *Rejected:* a new file for one line, and
  `llmgrader_mcp_config.xml`, which many courses do not have.
- The token comes from `LLMGRADER_UPLOAD_TOKEN` only. `llmgrader_env_vars`
  lists it as sensitive, though it is set where a course is uploaded from, never
  on the portal.
- `https` only, except for localhost. **No redirect is followed**, to any host.
  That is simpler than judging which are safe, and the portal's address has none.
- **Dirty means the package's inputs**, in every repo it was built from, as
  `package_info.json` already records them. A stray note in the repo does not
  stop a release, and an uncommitted slide in the public repo does. A build from
  outside git counts as dirty.
- **Waiting and retrying is for `GET` only.** The first one wakes a sleeping
  service (up to 3 minutes) and checks the token before anything is built. The
  package is sent once. If the answer is lost, reading back the version decides.
  Success is reported only when the version served is the one built, or when the
  portal already had the same content.
- **Exit codes:** 0 the portal serves this content; 1 the course has a problem
  (invalid, does not build, uncommitted); 2 wrong usage or settings; 3 the token
  was refused; 4 the portal refused the package, removed questions included;
  5 the portal could not be reached, or what it serves could not be confirmed.
  `--dry-run` returns what it can tell without sending.

#### The workflow

`llmgrader_agent_setup --init --release-workflow` writes
`.github/workflows/release-to-portal.yml`. Plain `--init` only mentions it.

- It runs on a push to `portal`, and by hand with a box for "dropping a unit or
  question is intended", since a push has nowhere to say so. By hand GitHub lets
  you pick any branch, so the job itself refuses all but `portal`.
- `contents: read`, one run at a time, never cancelled half way, actions pinned
  by commit, and `llmgrader[mcp-build]` pinned to the version that wrote the file.
  An install older than 0.4.0 is refused, since that tag has no
  `llmgrader_upload`. An editable install reports the version it was made with.
- It checks out the solutions repo and, when `llmgrader_mcp_config.xml` names
  one, the public repo beside it, so that `../introwireless` resolves. A root it
  cannot work out is reported when the file is written.
- The summary gives the version, the commit, and the changed units and questions
  by name. Validation errors give the file, line and reason, not the text around
  them, which could be a solution. No artifact is kept.
- **A pull request from `main` to `portal` works too**, since merging it is a push.
  That suits an agent that may only push its own branch, and makes the release
  one click by the instructor.

**What this does not enforce.** "Only when the instructor asks" is a rule in the
skill. Anyone who can push to the solutions repo can push to `portal`, or change a
workflow so that it reads the secret. Where the GitHub plan allows it, the secret
can go in an *environment* limited to the `portal` branch, with the instructor as
required reviewer. The template has a commented line for it.

#### The admin page

After **Load Course Package** into the course on screen, the question, its
solution and its rubric are redrawn, what is typed is kept, and a notice gives
the version loaded. Students who already have the page open see the old question
until they reload. That is so after any upload, and is not changed here.

#### Tests

- The right token updates its course, and the version read back matches.
- No token, a wrong, revoked or archived-course one, another course's, the MCP
  token, and a signed-in admin with no token: the same 401, the body unread, and
  nothing changed. In `dev-open` too.
- The upload token is refused by every other admin address, taken from the app's
  own route list so that a new one is covered.
- A bad zip, a wrong id, an invalid unit, an unsafe path, a zip that misstates its
  size, and a failure after the swap each leave the old package served and the
  kept archives alone.
- Dropping a question or renaming a unit is refused by name, and works when
  allowed.
- The token is in no log line, output or error, checked with a known one.
- Uncommitted inputs, plain `http` and any redirect are refused. A lost answer is
  settled by reading back. Each exit code.
- The workflow parses, has the triggers and permissions above, and is not
  written unless asked for.
- UI: the new question shows after a load, without a reload.

#### Release

`0.4.0`, together with `llmgrader_fill_questions`: both add to the course file
format, which before 1.0 is a minor version. In order: tag it, bump the pin in the
portal repo, create the token, save it as the GitHub secret, then add the
workflow, which installs that tag.

### 5.1 Declarative courses in the portal repo (later)

The portal repo lists its courses:

```toml
# my-portal/portal.toml
[[course]]
id   = "hwdesign"
repo = "sdrangan/hwdesign-soln"
ref  = "spring-2027"      # tag or branch
```

On boot (and on demand from the admin page), the portal fetches each
course repo at its ref, builds the package with the same code as
`create_soln_pkg`, checks that the package's `<course_id>` equals `id`, and
loads it into the registry. Adding a course, or moving one to next term's
content, is a reviewed one-line commit -- something an agent can do.

Decisions to make when this is picked up:

- **Credentials.** Solutions repos are private. Per-repo read-only deploy
  keys (simple; one secret per course) or a GitHub App installed on the
  instructor's repos (one install; more to build). Start with deploy keys.
  They go in Render env vars, never in `portal.toml`.
- **Two sources of truth.** The registry on disk and `portal.toml` must not
  fight. Courses listed in `portal.toml` are *managed*: the admin page
  shows them read-only and won't accept an upload into them. Uploaded
  courses stay *ad hoc* and are untouched by a deploy. A managed course
  removed from `portal.toml` is hidden, not deleted -- its submissions stay.
- **Build cost on boot.** `llmgrader_mcp_build` work (slide rendering) may
  be too slow to repeat on every deploy; cache by commit sha on the disk.
- **Webhook refresh** (push to the course repo -> rebuild that course) is a
  later addition; boot plus a "refresh" button is enough to start.

The id check here is the same guard as the upload path's, and comes for
free: the id is in the config, so the package can't land on the wrong
course.

### 5.2 Admin MCP (later)

An instructor-only MCP on the portal (`/admin-mcp`, separate token or
sign-in from the student `/mcp`): `list_courses`, `upload_package`,
`refresh_course`, `run_test_grades`, `course_status`. This is where MCP
fits in the setup story -- it acts on a running portal -- and it lets an
agent in the Claude app, with no shell, manage a course. It must never be
reachable with the student token. Its own plan when we get there.

---

# Order of work

**Next (as of 2026-12-24):** `v0.2.0` is tagged. The portal template (2.1)
is `sdrangan/llmgrader-portal-template`, a separate repo whose pin is bumped
by hand as part of each release; it was checked from a clean venv with three
courses (gunicorn itself not run: Windows). Our portal repo is
`sdrangan/rangan-portal`, without `render.yaml`, since a Blueprint whose
service name matches an existing service applies itself to that service.
Our own portal moved (2.3) on 2026-12-24: the live `llmgrader` service now
builds from `rangan-portal` with start command
`gunicorn --timeout 120 "llmgrader.app:create_app()"` (keep `--timeout 120`:
the template and guide had dropped it). Backed up first (SQLite backup,
integrity checked, downloaded over `scp`, kept outside every repo), then
rehearsed on a throwaway service with two courses: start command first,
repository second, and Render kept the disk across the repository change.
After each of the two changes on the live service the submission count matched the backup's (8,777) and
both courses and `/mcp` served unchanged. A merge to `main` here no longer
deploys anything; a pin bump in the portal repo does. 2.4 is done:
`docs/admin/deploy/render.md` is the template and Blueprint (with a short
by-hand section) and carries `--timeout 120` and the Blueprint warnings;
`upgrade.md` is new, with the database backup; no admin page tells a portal
owner to fork. No migration page: no other portal runs from a fork.
3.1-3.3 are done (2026-12-25): the `CLAUDE.md` line, the README section, and
`llmgrader_guide`. Next: the first fresh-agent run (Part 4), which decides
what the setup skill (3.4) needs beyond the guide.

| Step | Depends on | Size | Status |
| --- | --- | --- | --- |
| 1.1 package data + clean-install CI test | -- | small | done |
| 1.2 gunicorn dependency | -- | trivial | done |
| 1.3 start command (factory form) | 1.1 | trivial | done |
| 1.4 first tagged release + CHANGELOG | 1.1-1.3 | small | done (`v0.2.0`, PR 79) |
| 2.1 portal template repo | 1.4 | small | done: `sdrangan/llmgrader-portal-template`; our portal is `sdrangan/rangan-portal` (private, no `render.yaml`) |
| 2.3 move our portal (on a test service first) | 2.1 | small, careful | done 2026-12-24 (log shows the site-packages install); throwaway service to delete |
| 2.4 deploy docs | 2.1 | medium | done: `render.md`, `upgrade.md`; quickstart, requirements, `setup/python.md` no longer fork |
| 3.1-3.3 CLAUDE.md line, README section, `llmgrader_guide` | 2.1 | small | done (README says clone, not tag install; see 3.2) |
| 4 first fresh-agent run | 3.3 | ongoing | started: `setup` blind scenario, two runs (`evaluation/skill_tests/results/setup_2026-12-25.md`); README and guide fixed from them; hand run to do |
| 3.4 setup skill | 4 shows what it needs | medium | to do |
| 5.0 release from a commit: token, `llmgrader_upload`, workflow | 2.1 | medium | built 2026-12-27, for `v0.4.0`; a run of the workflow on GitHub to do after the tag |
| 5.1 declarative courses | 5.0 in use | medium | later |
| 1.3 `llmgrader_serve` | -- | small | to do |
| 3.5 llms.txt, 3.6 plugin, 5.2 admin MCP | later | -- | to do |

Parts 1 and 2 are worth doing on their own even if the agent flow changes:
they turn "fork and merge" into "pin and bump" for every portal.

## Out of scope

- A hosted, multi-tenant LLM Grader run by us. Each portal stays on its
  owner's account.
- Students working only through the course MCP, with no portal web UI.
  Possible later; it changes what the portal serves, not how it is deployed,
  so this plan doesn't block it.
- Publishing to PyPI.
