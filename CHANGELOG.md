# Changelog

Versions follow semver, where the public surface is the course file format
and the portal's storage layout. Before 1.0, a change to either is a minor
version. Read "Upgrading" for every version between yours and the new one.

## Unreleased

- **Questions and solutions as static text on HTML slides**: the new
  `llmgrader_fill_questions`, run from the solutions repo, copies a question
  from the unit XML into a course's reveal.js decks, so a lecture does not
  depend on the portal. `--solution` adds one named solution on its own slide,
  `--remove-solution` takes it out, and `--check` fails when a slide is out of
  date. See `docs/admin/buildcourse/slides.md`.
- `<question>` may have `<slide_question>` and `<slide_solution>`, shorter
  versions for a slide. The portal, the MCP and the grader never load them.
- `create_soln_pkg` and `llmgrader_mcp_build` warn about slides that are out of
  date.
- `llmgrader-question.js` keeps a question already written into the page, and
  adds only its link and QR code.

### Upgrading

- A portal on an earlier release refuses a unit that uses `<slide_question>` or
  `<slide_solution>`. Upgrade the portal before uploading one.
- A course page that has a copy of `llmgrader-question.js` needs the new one
  only if it shows filled questions with no `data-question-link` element.

## 0.3.0

- New agent skill `llmgrader-grading-tests`: writing grading tests, running
  them, having a model answer a unit blind, and building a test submission
  for the autograder.
- `llmgrader_agent_setup --init` also pre-allows the free dry runs of
  `llmgrader_test run` and `llmgrader_answer`, and ignores `local_data/`,
  where `llmgrader_test` writes its reports.
- **A link can open one question**: `/c/<course>/q/<unit>/<question>`, for
  slides and QR codes. The browser's address follows the question on screen,
  and signing in returns to it. See `docs/admin/buildcourse/links.md`.
- A `<unit>` in `llmgrader_config.xml` may have a short `<id>` for those links.
- **A course's own web page can show a portal question**: its text, figures
  and points, with a link and a QR code. The page loads a copy of
  `static/js/llmgrader-question.js`, which reads the new public address
  `/c/<course>/api/question/<unit>/<question>`. See
  `docs/admin/buildcourse/links.md`.
- **Fixed: two tabs could erase a student's answers.** Each tab saved its own
  copy of all the course's answers, so an edit in an older tab removed what
  had been typed in a newer one. Tabs now share changes as they are made.

### Upgrading

- Run `llmgrader_agent_setup --init` in each course repository to get the new
  skill, permissions and `.gitignore` line. It adds to what is there.
- Portals should take this release for the two-tab fix. Courses need no change:
  links work without an `<id>`. A package that uses `<id>` needs a portal on
  this release, and so does a page that shows a question.
- Nothing changes in the portal's storage or environment variables. A page a
  student already has open keeps the old code until it is reloaded.

## 0.2.1

- `llmgrader_env_vars` also reports the course MCP variables
  (`LLMGRADER_MCP_ENABLED`, `LLMGRADER_MCP_TOKEN`, masked, and
  `LLMGRADER_MCP_CODE`).
- New `llmgrader_guide` prints the guide a coding agent follows to set a
  course up: course repo, a local preview, and only then a portal (from
  `llmgrader-portal-template`) and the first upload. The same text is `docs/admin/agent/start.md`. The README and
  `CLAUDE.md` now point an instructor's agent at it.
- **Security:** `/c/<course_id>/pkg_assets/` serves only declared assets.
  Before, it served any file in the course package, with no sign-in. That
  included every unit XML, with its solutions, rubrics and grading notes,
  plus `llmgrader_config.xml` and `package_info.json`. The bug has been
  there since `/pkg_assets` was added on 2026-04-14 (in `0.2.0` too). Now
  the route serves `<assets>` destinations from `llmgrader_config.xml`
  (folders or single files, any type) and the `<unit>_images/` folders
  `create_soln_pkg` writes. Any other path returns 404.

### Upgrading

- Every portal should take this release: before it, anyone who could guess a
  unit's file name could download its solutions. Courses need no change if
  their figures live in an `<assets>` destination or a unit's `images/`
  folder, as `create_soln_pkg` packages them. A file reached through
  `/pkg_assets/` from anywhere else now returns 404: add an `<assets>` entry
  for it. `llmgrader_validate` already flags an `<img>` that points at such a
  file.

## 0.2.0

- A plain `pip install` now includes the web UI and the Gradescope autograder
  templates. Before, a portal ran only from a checkout of this repository.
- New `serve` extra (`llmgrader[serve]`) installs gunicorn.
- The documented production start command is
  `gunicorn "llmgrader.app:create_app()"`.

### Upgrading

- `gunicorn run:app` still works from a checkout.
- Every earlier commit called itself `0.1.0`, so what an upgrade does depends
  on how old your checkout is. If your storage has no `courses/courses.json`,
  the first boot moves your package under `courses/<course_id>/`, and that id
  is permanent: set `LLMGRADER_MIGRATE_COURSE_ID` first (see "Naming your
  course on an upgrade" in `docs/admin/deploy/render.md`). Submissions are
  kept. Back up the database before upgrading.
