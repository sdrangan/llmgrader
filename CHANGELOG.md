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

- Students can grade with Claude models, using their own Claude API key from
  Preferences. A course that names a tier (`simple`, `standard`, `complex`)
  follows the student's provider; one that names a model id always gets that
  model. The shared key offers no Claude model until an admin saves a Claude
  key and allows one. Claude can't grade questions with `web_search` yet. Adds
  the `anthropic` package as a dependency.
- `llmgrader_test run`, `llmgrader_answer` and `llmgrader_exam grade` take
  Claude models, with the key in `ANTHROPIC_API_KEY`. A run that uses both
  providers needs both variables; a missing one stops it before any call.
- Opening Preferences no longer changes the current question's model, and a
  question with no `preferred_model` no longer keeps the previous question's.
- On a new portal, Admin Preferences shows the token limit's period as
  "unlimited", which is how it already behaved. It was blank before.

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
