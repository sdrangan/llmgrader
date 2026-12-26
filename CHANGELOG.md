# Changelog

Versions follow semver, where the public surface is the course file format
and the portal's storage layout. Before 1.0, a change to either is a minor
version. Read "Upgrading" for every version between yours and the new one.

## Unreleased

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
