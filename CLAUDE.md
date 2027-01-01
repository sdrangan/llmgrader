# CLAUDE.md

> **This file is for developing LLM Grader.** To *use* LLM Grader for a
> course -- set one up, write units, deploy a portal -- don't work in this
> repo: run `llmgrader_guide` (after `pip install -e .`) or read
> `docs/admin/agent/start.md`, and work in the instructor's own course repo.

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Install in editable mode
pip install -e .

# Run dev server (http://127.0.0.1:5000, debug mode)
python run.py

# Run all tests (live model tests are deselected by default)
pytest

# The student's lab tool is a package of its own (plans/lab_documents.md)
cd lab_tool && pip install -e '.[test]' && pytest

# Run a single test
pytest tests/services/test_unit_parser.py::test_validate_unit_file_accepts_demo_unit

# Run the Playwright UI suite
pytest tests/ui/ --browser chromium

# Check a plain install outside the checkout (CI's installed-package job; needs [serve])
<clean venv>/bin/python -I tests/packaging/check_installed.py --checkout .

# Run the live model tests -- real OpenAI calls, ~$0.08 a run
LLMGRADER_RUN_LIVE_TESTS=1 OPENAI_API_KEY=... pytest tests/live -m live

# Check a course's grading tests against its units (free, no API key)
llmgrader_test check example_repo/unit1/tests/calculus_tests.xml

# Grade those cases for real (costs money; --dry-run prints the call count)
llmgrader_test run example_repo/unit1/tests/calculus_tests.xml --repeat 3 --html report.html

# Print every course material the MCP will serve, its units and where each came from
llmgrader_mcp_build --materials      # run beside llmgrader_mcp_config.xml

# Print a unit's <print> block as an exam (title page, answer pages, Page n of N)
create_qfile --input exams/midterm.xml --print exam --pdf      # --soln for the key

# Grade a scanned paper exam (plans/scanned_exam_grading.md); only `grade` costs money
llmgrader_exam synth --unit example_repo/exams/calc_exam.xml --template <..._duplex.pdf> --out X
llmgrader_exam strip --export X --unit <exam.xml> --template <..._duplex.pdf> --work W
llmgrader_exam split --work W [--exam 124 568]   # one cheap model call per exam; W/overrides.csv corrects it
llmgrader_exam grade --work W --dry-run
llmgrader_exam grade --work W --sample 3 --question 1 [--stale]   # nested sample; --stale: rubric changed since
llmgrader_exam card --work W --sample 3 --question 1   # cards.html: points lost first, pages embedded
llmgrader_exam tally --work W --sample 3 --question 1  # who lost each rubric item: counts and ids, no evidence
llmgrader_exam upload --work W --assignment <url> --dry-run   # Playwright; you log in; then --exam, all, --verify
llmgrader_exam download --work W --exam xed18e3   # a scan the export printed blank: Download Original, then strip
pytest tests/exams        # synthetic scans; no model calls

# Write questions from the unit XML into a course's HTML slides (free; run in the solutions repo)
llmgrader_fill_questions --check     # or: <deck> --solution <unit>/<question>, --dry-run

# Check a unit, or ./llmgrader_config.xml and every unit it lists (free; images and config listing too)
llmgrader_validate units/unit02_fsm/prob/fsm.xml

# Publish a unit: responses.xml for students' own files, and a lab's starting files, rubric and open images (free; run in the solutions repo)
llmgrader_publish_lab labs/kde --dry-run     # or --check; --public ../course without an MCP config
llmgrader_publish_lab labs/kde --run-checks  # try the lab's own checks: runs the solution (--python for its environment)
python example_repo/labs/kde/tests/make_results.py    # after a change to that lab's checks.py or submissions; labs/kde_steps has its own

# Write the starter repository that students copy, into your clone of it (free; run in the solutions repo)
llmgrader_publish_starter ../mycourse-work-template --dry-run     # or --check

# Validate, build and upload a course to its portal, and read the version back
# (run in the solutions repo; the token comes from LLMGRADER_UPLOAD_TOKEN only)
llmgrader_upload --dry-run

# Print the setup guide an instructor's agent follows (llmgrader/agent/guide.md = docs/admin/agent/start.md)
llmgrader_guide

# Install the agent skills into a course repo's .claude/skills (run there; --list changes nothing)
llmgrader_agent_setup
llmgrader_agent_setup --init    # also .gitignore and .claude/settings.json permissions: a new course
llmgrader_agent_setup --init --release-workflow   # and the workflow that releases on a push to `portal`

# Blind skill tests: a fresh Claude Code session on the guide's prompts (Claude usage, no OpenAI)
python evaluation/skill_tests/run_blind.py skeleton --arm skill --model sonnet

# Have a model answer a unit blind, as a rubric stress test (--dry-run is free)
llmgrader_answer example_repo/unit1/calculus.xml --dry-run --cost
llmgrader_answer example_repo/unit1/calculus.xml --out ai_answers.xml
```

## Architecture

LLM Grader is a Flask web application that grades engineering submissions using LLMs (OpenAI). It also serves a course MCP to students, and ships agent skills for instructors.

### Packaging

Portals run an **installed** package with `gunicorn
"llmgrader.app:create_app()"`, not a checkout (`plans/portal_repo.md`);
`run.py` is for local development. A new kind of non-Python file under
`llmgrader/` must be listed in `package-data` in `pyproject.toml`, or it works
here and is missing from every portal. Record what a release asks of portals
and courses under "Upgrading" in `CHANGELOG.md`.

**A push to `main` that passes CI ships** (`docs/developer/shipping.md`): the maintainer's
portal redeploys from `main`, and the lab tool goes to PyPI if its version is new. So raise
the lab tool's version in the change itself, and never make a separate release pull request
or ask for a tag. Tags are only for other people's portals.

### Grading flow

```
HTTP POST /grade  (APIController, routes/api.py)
  → spawns background thread
  → Grader.grade()  (services/grader.py)
      → UnitParser  – loads question/solution/rubric from XML course package
      → PromptBuilder – assembles LLM prompt with student answer + rubric
      → OpenAI or Claude API call (PROVIDER_CALLERS, by the model's provider)
      → parses GraderRawResult → GradeResult (Pydantic models)
  → client polls /grade/<job_id> until job state = completed
```

**Following a grade.** `_make_anthropic_caller` streams the reply, and
`Grader.grade` passes on two callbacks: `on_progress(stage, item)`, a stage of
`GRADE_STAGES` and a number, never the model's words; and `on_thinking(text)`,
Claude's summarized thinking, which can quote the solution, the rubric and a
lab's private documents. The API hands `grade` the second only when an admin
started the job or the question has `<show_thinking>` on (off by default, and
the validator warns), since without it the summary is never requested. A poll
gets it only if `may_see_thinking` says so: an admin, or, on such a question,
the session that started the job. Both
live on the job in memory: never in the submission row, a log or a file. The
browser keeps polling, because one held-open request stops the portal's only
worker. A stream's read timeout restarts at every event, so the caller holds
each request to `timeout` itself.

**A hidden rubric.** `<rubrics student="after_grading">` sets `rubric_student` on the question, which is absent
otherwise. `prompt.rubric_hidden` is the one test of it: `/unit` drops `RUBRIC_FIELDS` for a non-admin, `get_rubric`
returns `rubric_private`, `get_grading_prompt` and `score_grade` refuse, `lab_publish` writes only the points, and
`students_see_thinking` wins over `<show_thinking>`. The prompt gains `HIDDEN_RUBRIC_RULES` and nothing else.
`tests/services/test_hidden_rubric.py` fails for a course route or MCP tool that it does not list.

### Portal storage vs. course content

`llmgrader/services/portal_storage.py` holds `PortalStorage`: the half of the
old `Grader` that is global to a deployed portal rather than to a course -- the
SQLite path and its `DB_SCHEMA`/`init_db`/`temp_modify_db`/`insert_submission`,
the `admin-config.json` path, the `soln_images/` path, and the `FIELD_FORMAT`
display rules for a submission row. `Grader` keeps the course: units,
`course_info`, the solution package, the scratch directory and the grading
path, and holds a `PortalStorage` on `self.storage`.

`Grader` still exposes delegating shims (`db_path`, `get_admin_pref_path`,
`format_db_entry`, ...) because `routes/api.py`, `services/gradetests.py`,
`tools/replay_submissions.py` and several test modules reach through a grader
for them. They are labelled as shims in the source; new code should use
`grader.storage`.

**`PortalStorage` must not import `CourseRegistry`.** It knows nothing about
courses, which is what lets every course share one. The single place a course
id appears is `backfill_course_id(course_id)`, and it appears as an argument:
the registry calls down with the default it has settled on.

**Schema changes are idempotent by shape; data migrations are not.**
`init_db` and `temp_modify_db` are safe to re-run because every statement is
`IF NOT EXISTS` or guarded by `PRAGMA table_info`. A data migration such as
"stamp every NULL `course_id` with the default course" is right exactly once,
so it is recorded in the `portal_migrations` table and skipped afterwards.
`WHERE course_id IS NULL` alone would not do: a Grader built without a course
(`llmgrader_test`, the replay tool) writes NULL deliberately, and a later boot
must not adopt those rows. A database created fresh from `DB_SCHEMA` is marked
as needing no backfill at creation, since no row in it can predate the column.

Scratch ownership is decided in `claim_scratch_dir` (`grader.py`) and recorded
on `Grader.owns_scratch`: the first Grader to claim a directory clears it, later
ones sharing that path do not. Before the split, every `Grader.__init__`
rmtree'd unconditionally, so a second instance erased the first's staged
package. That set is process-global, so it guards several Graders in one
process and says nothing about a second gunicorn worker -- which is why the
scratch path itself carries the pid, below.

`submissions.course_id` is written by the grading path from `Grader.course_id`
and is nullable. The Analytics default query (`static/js/analytics.js`) filters
on it, reading the served course from `window.LLMGRADER_COURSE_ID`, which
`index.html` emits from `banner_context()` -- the view builds its query as it
opens and cannot wait on a round trip. `/admin/dbviewer/schema` reads columns
live from the database, so it picked the new column up unchanged.

### Course registry

`llmgrader/services/course_registry.py` holds `CourseRegistry`: which courses
this portal serves, where each one's files live, and one `Grader` per course --
all sharing the single `PortalStorage`, so the database is opened and migrated
once per process. Exactly one course is registered today; the registry is what
lets a second one arrive later without another storage-layout migration.

```
<storage>/
  db/ pref/ soln_images/      # global, PortalStorage's
  courses/
    courses.json              # the registry file
    <course_id>/
      soln_pkg/               # the extracted package that is served
      uploads/                # archives as uploaded, newest three kept
      scratch/pid-<pid>/      # per course *and* per process
```

**A course id is resolved once and then read.** `<course>` in
`llmgrader_config.xml` gains an optional `<course_id>`, pattern-constrained in
`llmgrader_config.xsd` because it becomes a directory name and later a URL path
segment. When it is absent the id comes from
`LLMGRADER_MIGRATE_COURSE_ID` if that is set, and otherwise is slugged from
`<name>` + `<semester>`. Either way it is written to `courses.json` at
registration with an `id_source` of `authored`, `env` or `derived`, and every
later boot reads it from there -- so an
instructor's typo fix in `<name>` cannot silently rename the course out from
under its submissions, its storage directory and its saved student state.

**Booting a pre-registry portal migrates it.** `<storage>/soln_pkg` with no
`courses.json` is moved under `courses/<id>/soln_pkg` and registered as the
default, with no admin action. That package predates `<course_id>` by
definition, which is exactly why the slug fallback exists.

`run.py --soln_pkg <dir>` is unchanged: it registers that directory as the sole
course, uses the scratch directory it is given verbatim, and writes no registry
file.

### Course management

Admin course routes are portal-wide and unprefixed: `GET/POST /api/admin/courses`
and `DELETE /api/admin/courses/<id>`, plus `/admin/upload` which now takes a
`course_id` form field naming the target.

**Add Course is an upload, never a form.** The server reads `<course>` out of
the archive and mints the id from it, so an admin never types an identity that
could disagree with the XML. A minted id that already belongs to a course is
refused, naming that course.

**Delete archives.** `deleted_at` on the registry entry; the package and every
submission row stay. `CourseRegistry.get()` hides archived courses by default,
which is what makes them stop routing. The last live course cannot be archived
-- there would be no default left. Hard deletion does not exist.

**Two independent guards on Load Course Package**, because they catch different
mistakes: the target selector catches the wrong course, and the id check in
`Grader.save_uploaded_file` catches the wrong *file* for the right course --
likelier, since every archive is called `soln_package.zip`. On mismatch the
upload is refused outright; renaming a course is a three-store migration
(`submissions.course_id`, the storage directory, `llmgrader_session:<id>` in
every student's browser) and is deliberately not built.

**Uploads validate before they swap.** `save_uploaded_file` extracts to a
staging directory and parses it there, then renames the live package aside and
moves the new one in. A corrupt archive, or one that unzips but will not parse,
leaves the course serving what it was already serving.

A unit that fails validation refuses the whole package (the parser alone would
skip it, and the unit would vanish); an empty unit does not. A load that fails
after the swap puts the old package back. Every route that takes an archive
unpacks it with `package_archive.extract_package`, never `extractall`.

**A placeholder course adopts its first package's id.** A portal that boots
empty registers a course with id `default` and `id_source="fallback"` so an
upload has somewhere to land. Since ids are never re-derived, that placeholder
would otherwise be permanent. `CourseRegistry.adopt_authored_id` re-registers it
under the package's own id and moves the directory -- safe because a portal with
no package cannot have graded anything, which is checked against
`count_submissions_for_course` rather than assumed.

### Releasing a course with its upload token

`plans/portal_repo.md`, 5.0. `GET`/`PUT /api/courses/<id>/package` is the one
address a course's upload token opens, and a token is the one thing that opens
it: not the session, not `dev-open`, not the MCP token. It is registered on the
app rather than a blueprint, so no `before_request` starts a session. Every
refusal is the same 401, an unknown course's included, and comes before the body
is read. Only a hash is stored (`services/upload_tokens.py`), and the last use
goes in its own file, so that noting one can never write back a token revoked
meanwhile. `package_log.jsonl` beside it records every load, by token or admin.

`services/package_contents.py` works out what a package changes, for both the
portal and `scripts/llmgrader_upload.py`: a question is its unit's name and
qtag, since saved answers are kept under both, so a renamed unit counts as
dropped. The command follows no redirect, sends the package once and settles a
lost answer by reading the version back; its exit codes are a contract with
workflows. The workflow template is `llmgrader/agent/workflows/`, filled in by
`agent/release_workflow.py`, which pins the installed version and refuses one
older than 0.4.0 -- an editable install reports the version it was made with.

### Course URLs

Course content is served only under `/c/<course_id>/` -- `/units`,
`/unit/<name>`, `/grade`, `/reload`, `/pkg_assets`, `/api/submission/<unit>`. Those routes
live on the `course` blueprint in `routes/api.py`; a `url_value_preprocessor`
lifts the id onto `g` and a `before_request` resolves it to a `Grader`, or 404s.
An unknown id is never a fall back to the default: serving the wrong course's
content is a wrong figure or a wrong question, not an error anyone notices.

**One question has an address**, `/c/<id>/q/<unit>/<question>`
(`plans/html_materials.md`, section 7). `services/question_refs.py` is the only
resolver of such references (a unit's `<id>` or name slug, a qtag slug) and
never guesses: an ambiguous or unknown one is an error the page shows. The
server passes the result in `window.LLMGRADER_OPEN_QUESTION`, and `/unit/<name>`
returns each question's `links`, so `app.js` builds no address itself.
`safe_next_path` guards `/auth/login?next=`.

**One route is for other sites**: `/c/<id>/api/question/<unit>/<question>`
(section 8 of the plan), read by `static/js/llmgrader-question.js`, which
courses copy into their own sites. Its fields are listed one by one, never
filtered from the question. It is cached and sends CORS `*`, so it must not
touch the session (`SESSIONLESS_ENDPOINTS`): a cached `Set-Cookie` would hand
one visitor's session to another. No other route gets CORS headers. The script
holds a minified QR library (MIT); keep its notice.

**Tabs share one `localStorage` entry**, saved whole. `getSessionData` first
takes in what other tabs saved (`refreshSessionState`), so go through it for
every change and never hold its result across an `await`.

`APIController.grader` is a property returning `g.grader` when a course is bound
and the registry default otherwise, so admin and analytics routes -- which stay
global and unprefixed, because the admin list, preferences and database are
portal-wide -- keep reaching portal storage through it.

`session["course_id"]` remembers the last course visited and decides where a
bare `/` redirects. It is never the authority for a request; that always comes
from the path.

`UnitParser` rewrites `/pkg_assets/...` in question and solution HTML to
`/c/<id>/pkg_assets/...` as it parses, after `_extract_solution_images` has
resolved the unprefixed form off disk. Course authors keep writing the
unprefixed form.

Student state in the browser is namespaced per course as separate keys --
`llmgrader_session:<course_id>`, `selectedUnit:<course_id>` -- with a migration
that adopts the legacy unprefixed key on first load and **leaves it in place**
for one release. Preferences (`selectedModel`, `gradeTimeout`,
`preferredProvider`, `openai_api_key`, `anthropic_api_key`) are deliberately not namespaced: they follow the user across
courses.

### Model registry

`llmgrader/services/models.py` is the single source of truth for the supported model slate. Every model id, price, capability flag and tier default lives there; the front end reads it through `GET /api/models`, and the grader, the CLI tools and the admin allow-list import from it. Add or retire a model by editing that file alone — see `docs/developer/models.md`.

Tiers (`simple`, `standard`, `complex`) name the **difficulty of the graded problem**, not the price of the model. `DEFAULT_MODEL_SIMPLE` / `_STANDARD` / `_COMPLEX` are derived from the `tier_default` flags; never hard-code a model id elsewhere. Course XML selects a model with `preferred_model`, which accepts a tier name (preferred, survives a slate refresh) or a concrete id.

The model decides its provider (`provider_for`), never the caller, and each provider has its own key (`PROVIDER_KEYS`) and its own default per tier. A CLI that grades or answers gets its keys from `api_keys_for` before its first call, one per provider in the run; a tool that calls OpenAI only must call `default_provider_only` instead, or it sends an OpenAI key to Anthropic. The browser resolves a tier to the student's own provider (`modelForQuestion` in `app.js`); a course-named model id is never swapped. What is left to do is in `plans/claude_provider.md`.

`GradeResult` is the canonical output: `points`, `max_points`, `feedback`, `full_explanation`, and per-rubric-item `rubric_eval` (evidence, point_awarded, result).

### Grading tests

`llmgrader/services/gradetests.py` is the single place the grading-test logic lives: parsing `<unit_test>` files, checking them against a unit, and running them through the real `Grader`. The `llmgrader_test` console script and both pytest suites (`tests/services/test_gradetests_static.py`, `tests/live/test_course_cases.py`) sit on it and add nothing of their own.

`run --gradescope` also lives there: it writes the submission zip a student would have downloaded, built from the graded cases instead of a portal session, so an uploaded autograder can be tested without answering questions by hand. The layout mirrors the page's download (`llmgrader/static/js/dashboard.js`) entry for entry — the autograder verifies its signature over the exact `results.json` bytes, so both text files are written as bytes rather than in text mode.

`results.json` carries `course_id` between `output` and `tests`. Key order is part of the signed bytes. One module writes the file, `services/submission_results.py`, for the portal's submission route and for the runner. The runner has no registry to ask, so it reads the id out of the package's `<course>` block — which is also why `_synthesize_package` carries the real course's identity into the stand-in package it builds around a loose unit file, rather than leaving a placeholder there. `gradescope/autograde.py` compares it against an optional `expected_course.txt` that `build_autograder --course-id` embeds; a submission with no `course_id` is accepted with a warning for one release. Everything the submission can be refused for (an ambiguous qtag, a missing `LLMGRADER_PRIVATE_KEY`, an unsafe target directory) is resolved in `plan_gradescope_submission` before any grading call.

Which assertion elements a case may carry depends on the question's `<partial_credit>` mode, which lives in a different file, so `unit_test.xsd` is deliberately permissive and `check` carries roughly half the validation. The runner redirects `LLMGRADER_STORAGE_PATH` to a temp tree -- `Grader.__init__` clears the scratch dir it owns and writes a submission row per grade -- and looks token counts up by the synthetic `session_id` it passes, never by newest row. See `docs/admin/buildcourse/gradetests.md` for the instructor-facing contract.

### Answering a unit blind

`llmgrader/services/answers.py` + the `llmgrader_answer` console script ask a
model to answer a unit's questions from the **question text alone** and write
the answers as a `<unit_test>` file that `llmgrader_test run` then grades. The
planner mirrors `gradetests._plan_run` and the runner mirrors `_execute_run`,
with the grading call swapped for a free-form sibling of
`grader._make_openai_caller` -- same client construction and same
`spec.supports_temperature` gate, but no `text.format` and no
`GraderRawResult`.

The property the tool rests on is that `build_answer_prompt` sees
`question_text`, the part labels and their points, and question images, and
nothing else: never `solution`, `solution_images`, `grading_notes`, `rubrics`
or `rubric_total`. A sentinel test guards each of those fields, because a leak
there leaves every number the tool prints meaningless while still looking
fine. Provenance goes in `<description>` and an XML comment -- `caseType` is a
closed `xs:all` shared with hand-written files, so `unit_test.xsd` does not
grow an attribute for it. Empty and refusing answers are emitted and marked,
never dropped; an unresolved question image is a loud warning naming `--pkg`
rather than the fatal error `run` raises, so an image-free unit works from a
loose unit file. See `docs/admin/buildcourse/aitest.md` and
`plans/answer_cli.md`.

### Scanned exams

`llmgrader/exams/` + the `llmgrader_exam` console script grade a paper exam
scanned into Gradescope and return the feedback through a separate Gradescope
*programming* assignment, since Gradescope cannot import into an Exam/Quiz
rubric (`plans/scanned_exam_grading.md`, `docs/admin/gsexams/`).
Steps, one module each: `strip` (cover stripper), `split` (the "LLM exam
parser" -- deterministic), `grade`, `review`, `release`; `align` matches pages
and `pagemap` says which template page is which question.

**Anonymity is structural.** Identities come only from the export's
`submission_metadata.yml`, into `<work>/private/roster_map.csv`; the cover
page is never read, and a scan whose cover cannot be *found* by alignment is
refused rather than written. Only `strip` and `release` read `private/`;
`grade` reads `split/` and nothing else.

**Pages are matched, not counted.** Students add paper, so `align` registers
each scanned page (deskew, then cross-correlation -- not phase correlation,
which lines up the handwriting on an answer page instead of its one printed
line) and scores it by the fraction of the template's print found on it,
footer excluded; dynamic programming over the exam's order separates the
look-alike answer pages, and a second pass moves sheets scanned out of order.
Thresholds were tuned on synthetic scans (`synthetic.py`, 150 dpi); below
~150 dpi small print blurs and answer pages flag as weak.

`grade` calls `Grader.grade` unchanged, with `SCAN_NOTE` as the student text
and the pages as student images, inside `gradetests.RunEnvironment`. Release
signs `results.json` with `LLMGRADER_PRIVATE_KEY` and adds `student` and
`exam` blocks; `autograde.py` switches to exam-feedback mode when
`exam_feedback.txt` exists (`build_autograder --exam-feedback`): signature
required, student matched against `submission_metadata.json`, identity blocks
stripped before Gradescope sees them. The card layout (`feedback.py`) is the
one chosen in Gradescope: HTML, no `<table>` (it renders as monospace), text
wrapped at 80, pages embedded as 1-bit PNG data URIs (a PDF only downloads;
grayscale made `results.json` too large and Gradescope showed broken images).

`upload` (`gsupload.py`) puts the zips on Gradescope with Playwright, since
Gradescope has no instructor upload API: a visible browser the instructor
logs in to, profile in `~/.llmgrader/gradescope-browser`. The selectors are
in one block at the top of the upload section, recorded with `--inspect`,
which scrambles every name to its shape. Pick the student by typing into the
selectize box and clicking the entry: setting its value in JavaScript skips
the dialog's handlers and Upload then posts nothing. Wait with Playwright
calls (`wait_for_url`, `wait_for_timeout`), never `time.sleep`: in the sync
API `page.url` only updates during a Playwright call. Output is anonymous
ids only.

`download` (`gsdownload.py`) is its counterpart on the exam assignment: the
bulk export is a printed web page and can print a page blank, so it opens
`/courses/<c>/assignments/<a>/submissions/<id>` directly and clicks
**Download Original**, a `<button>` that opens a tab on a short-lived S3
link; the tab's address is fetched through the browser's own session
(`context.request`) and the tab closed. A link or a direct download is
handled too. Event handlers must be plain functions: Playwright rejects a
builtin such as `list.append`. The original has none of the export's added pages, which is why
`strip` finds those per file (`strip.added_pages`: the pages at each end
with no image) rather than dropping a fixed count. `W/gradescope.json` holds
both assignments' URLs and is merged, never rewritten.

### Agent skills

The admin guide is agent-first (`plans/agent_guides.md`, `docs/admin/gettingstarted/`).
Skills ship in `llmgrader/agent/skills/<name>/` as package data, and
`llmgrader_agent_setup` (`llmgrader/agent/install.py`), run in a course
repo, copies them into its `.claude/skills/` to be committed there. That way
only course repos carry them, and TAs and cloud sessions get them with a
clone. The source is LLM Grader's; never edit the copy. The copy is
generated: a manifest of file hashes beside it lets a rerun update an
untouched skill, and makes it refuse one edited in place or not installed by
it. All refusals are found before anything is written.

Part 1 of the plan is the convention every skill follows: an overview plus
one file per phase, **stops** before paid calls, before anything that reaches
students and at the instructor's judgments, and the student-data rules. A
change to a CLI step updates its skill phase file and its guide page's
"Ask the agent" / "Where it stops for you" sections in the same PR, and the
skill links to the page's manual section rather than copying flags.

**The admin guide is ordered by what an instructor does next**: Getting
Started, Developing Your Course, Putting It Online, How Students Will Work,
Homework in Gradescope, Grading Scanned Exams, Course MCP, Reference. A page's section is its
`parent` in the front matter, not its folder (`buildcourse/upload.md` is
under Putting It Online, `buildcourse/local.md` under How Students Will Work,
`buildcourse/pkgconfig.md` under Reference): skills
and the setup guide cite pages by path, so move a page by its front matter.

**The getting-started guide assumes an agent.**
`docs/admin/gettingstarted/buildcourse.md` is a sequence of prompts (a
skeleton course, then a unit from the instructor's homework, then a
preview); the hand-written walkthrough is `docs/admin/buildcourse/byhand.md`.
A skeleton lists every planned unit as an empty `<unit>`: an empty unit is
a validation *warning* (`NO_QUESTIONS_WARNING`), and `UnitParser` skips it
without a banner, so students see a unit once it has a question.
`llmgrader_agent_setup --init` (`agent/init_course.py`) writes the parts
every course shares; the course itself, whose id is permanent, is the
skill's `course.md` phase with a stop before anything is written.
`FREE_COMMANDS` there is the permission list, and a test holds
`docs/admin/gettingstarted/agent.md`'s JSON block to it.

Skills are tested in two halves. `tests/agent/test_shipped_skills.py`
(free) checks that every command, flag (against the real `--help`), guide
page and section a skill names exists. `evaluation/skill_tests/` holds blind
runs: `run_blind.py` drives `claude -p` through a scenario's messages in a
folder outside the repo, and `checks.py` scores each phase (stopped before
writing, validates, no paid call -- a `--dry-run` is free -- no commit).
`tests/agent/test_skill_checks.py` runs those checks against each
scenario's reference answer, and holds the scenarios' first messages equal
to the guide's prompts.

`llmgrader-course-authoring` runs on `llmgrader_validate`
(`services/authoring_check.py`). It wraps `UnitParser.validate_unit_text` and
`validate_course_package_config`, and adds the cross-file checks a loose unit
cannot make: `<img>` paths resolve (`/pkg_assets/` through the config's
`<assets>`, or the legacy `images/` folder), and the unit is listed in the
config. The curated question examples live in that skill's `examples/`.
`llmgrader-grading-tests` takes over at that skill's stop 4: writing
`<unit_test>` cases, paid runs of `llmgrader_test` and `llmgrader_answer`,
diagnosing failures, and the `--gradescope` test submission.
There is no authoring MCP: it was retired for the authoring skill
(`plans/agent_guides.md`, Decision 2). The only MCP is the students'
course MCP under `llmgrader/coursemcp/`.

### Questions on HTML slides

`services/fill_questions.py` + `llmgrader_fill_questions` copy a question from
the unit XML into the public repo's reveal.js decks, between two comment
markers (`plans/html_materials.md`, section 8). `services/deck_html.py` finds
things in a deck and returns **offsets**: a deck is edited as text, never
written back from a parsed tree, so everything outside the markers keeps its
bytes, line endings included. The opening marker's hash is of the text written,
which tells a hand edit (refused without `--force`) from an out-of-date copy.

**Never publish more than was asked.** Only `question_text`, `solution` and
their `slide_` versions are read, comments are stripped, and a solution is added
only by `--solution`, never for a required question (a missing `<required>` is
required, as on the portal). `<slide_question>` and `<slide_solution>` are
deliberately **not loaded by `UnitParser`**, so no route, tool or prompt can
carry them; `tests/coursemcp/test_slide_versions.py` looks for both in each.
Both package builds call `stale_copies` and only warn.

### Package versions and MCP usage

`services/package_info.py`: `create_soln_pkg` writes `package_info.json`
(version = build date + head of a sha256 over the package's files, sorted by
path, the info file excluded) and records each source repo's commit, counting
uncommitted/untracked changes **only among the files the package is built
from**. A package without the file gets `computed.<hash>` at load.
`Grader.package_version` is stamped on `submissions.package_version`, returned
by the MCP's `list_courses` (and no other tool) and shown on Manage Courses.

`services/mcp_usage.py` (`McpUsageStore`) owns `<storage>/db/mcp_usage.db`,
a separate file so usage writes never contend with grading for SQLite's lock.
`coursemcp/usage.py` turns one request/response pair into rows;
`CourseMCPRunner` (`coursemcp/mount.py`) reads the body, collects the JSON
response, mints `Mcp-Session-Id` on `initialize` (the coarse client is the
id's prefix, since 2025 clients name themselves only in `initialize` and the
server keeps no state), and writes from the response iterable's `close()` --
so a test client must buffer (`buffered=True`) to see the row. A write never
fails a call. Every tool argument must be in `IDENTIFIER_ARGUMENTS` or
`REDACTED_ARGUMENTS`; a test fails otherwise, and an unlisted one is redacted
anyway. A material call's row carries `material` (the item id), `kind`,
`path`, `format`, `slide` (the page) and `slide_id` (an HTML deck's); `deck` and `demo` are no longer
written and stay only on old rows.

The Analytics routes take `db=grade|mcp` (default `grade`, anything else
refused) and open the file read-only. Presets live in `static/js/analytics.js`;
the UI suite runs each one, since nothing else parses them.

### Course materials in the MCP

One model for everything a course publishes besides its questions
(`plans/unified_materials.md`). `<materials>` in `llmgrader_mcp_config.xml`
declares **kinds** (the instructor's labels -- `slides`, `demo`, `lab` --
each with a description and a policy), **material units** (units with no
questions; `list_units` shows them with `unit_type` `material`), and
**items**: an id, a kind, one or more units, and parts. A part's **format**
follows from the file, never the kind: `slides` (.pptx + PDF export), `pdf`
(page by page), `page` (Markdown in a published docs tree), `text`
(everything else). Four tools read them all: `list_materials`,
`get_material`, `read_material`, `search_materials`. The eight slide and demo
tools they replaced are gone, with no aliases.

**Two sources, kept apart on purpose.** The **package** (`materials.py`):
explicit paths from any `<root>`, including the private repo, built into
`mcp_materials/` -- decks under `slides/<deck>/`, text under
`files/<item>/`. **No patterns there**: a new exam key must never be
published because nobody excluded it. The **mirror** (`code.py`): the public
repo `<code>` names, synced by the portal; `<items source="mirror"
path="labs/*" docs="docs/labs/*">` makes one item per matched folder name,
and the schema fixes `source` to `mirror`. A pattern name another item has
gets `-<kind>` (`fsm-demo` beside the `fsm` deck); a folder an explicit item
serves is skipped.

**HTML decks** (`plans/html_materials.md`, `docs/admin/mcp/html.md`) come from
the mirror only. `html_deck.read_deck` turns a reveal.js page, recognised by
its contents, into the slides of a package deck plus `slide_id`, `kind`,
`questions` and `figure`; it uses `services/deck_html.py`, parses and never
runs. `CodeSnapshot.decks` holds them, numbered as reveal.js shows them. A
deck's `<meta name="llmgrader:unit">` gives its item a unit unless the config
or `materials.xml` does (`catalog._place_decks`). **A deck with no unit in the
course is skipped and reported, never a build error**; any other item with no
unit still stops the build.

**A solution on an open slide is a worked example, shown freely**: only an item's
policy holds anything back, never a slide's `data-kind`. `get_solution` drops
its instruction too when `Catalog.solution_on_open_slide` finds such a slide. A
search carries `SEARCH_INSTRUCTION`, which names the hits it is about. A slide's
`data-question` references resolve against `questions.CourseQuestions` (all
units the MCP serves) through `services/question_refs.py`; `_link_questions`
stores the result in `Catalog.deck_pages`, and an unmatched one is only
reported. `get_question` takes its slides from the snapshot in hand and must
never wait for the mirror.

**Policies**, per kind: `open`; `tutor`, whose content always carries
`content.TUTOR_INSTRUCTION` -- the same text `get_solution` returns as
`instruction`; `private`, listed with `readable: false`, refused by the
other three tools, and never copied into the package at all.

**`catalog.py` is the one index the tools read.** `build_catalog(materials,
snapshot, resolver)` adds package items, mirror items and pattern items, then
the links `links.py` derives from slides and docs pages (a slide citing an
item's files gives it the deck item's units; a deck named like an item's
folder too; docs pages citing other items relate them), then refinements --
the config's `<item id>`, then the repo's `materials.xml`
(`llmgrader_materials.xsd`) -- and sets each item's policy last. Every unit
records its `via`. `catalog_for` caches by the identity of the `Materials`
and `CodeSnapshot` objects, which are replaced, never edited. Units resolve
through `materials.UnitResolver` (a name in any spacing, or a material
unit's id, or a portal unit's `<id>`), the same at build and serve.

**The build checks what the portal will serve.** `create_soln_pkg` and
`llmgrader_mcp_build` run `build_catalog` against a local checkout
(`<code root=...>`, tracked files only) and stop on what `catalog_problems`
returns: a refinement that matches nothing, an unknown unit or kind, a
missing path, an item with no unit. `llmgrader_mcp_build --materials` prints
the index with every unit's source. A manifest older than version 2 loads
its exam units and no materials.

**Search** ranks slides, PDF pages and docs sections (cut at headings) in one
`materials.TermIndex` (BM25, identifiers whole and by part, exact matches
first, 30% relative cutoff) and merges literal line hits from text files
(`code.find_lines`) at a fixed score by language, below the best ranked hit.

### Labs

`plans/lab_documents.md`. A question with a `<submission>` is answered with
files, by default from a link to a folder in a public GitHub repository. `services/lab_submission.py` reads
only the listed files, on the grade job's thread (never in a request: one worker),
at the commit it gets from git's own ref listing, since the API's rate limit is
shared by a class. It follows no redirect. Missing files end the job as
`incomplete`, before any paid call, unless the request says `allow_missing`.
`gradetests` reads a `<submission_dir>` through the same `read_files`.

`services/lab_documents.py` owns `<documents>` and the references. `<doc ref>`
also decides what is sent: the parser puts only the documents a question refers to
in its dict, contents included, so **`documents` must stay in
`STUDENT_EXCLUDED_FIELDS`**. In the MCP, `get_question` gives the `open` ones,
`get_solution` the `tutor` ones, and `content._for_assistant` takes what is
`private`, a `<solution mcp="private">` included, out of `get_grading_prompt`; the
sentinel test in `tests/services/test_labs.py` calls every tool and route. The build copies them to `unit_documents/`, which
`pkg_assets.py` refuses to serve. `Grader.grade` takes the files as `submission`;
a lab's images go last, each directly after its label. An ordinary question's
prompt is unchanged, byte for byte.

`services/lab_rules.py` is a copy of `lab_tool/src/llmgrader_lab/rules.py`, so
that the portal and the student's tool agree; edit the latter and copy it. A test
holds them equal. The tool goes to PyPI as `llmgrader-lab` from
`.github/workflows/lab-tool.yml` when a push to `main` has a new version (`docs/developer/labtool.md`);
its tests run on three systems, since only GitHub tells capitals apart. `check` compares
names with git's index, and not only the disk. Its commands for a lab are written once, in
`lab_documents.student_commands`, for `RUBRIC.md` and `get_question`.

**Uploads** (`plans/file_submissions.md`). `<submission sources="folder, zip, github, private-github">`; without
it, `github`. `static/js/file-submission.js` takes the files out of a folder or a zip, so the
portal never opens a zip, and posts a multipart form to the same `/grade/jobs`. `start_grade_job`
checks the source (the question's, or any for an admin) and every path (`check_paths`) before a job
exists. `read_upload` then goes through `read_files` and `read_results` like every source, so a
prompt is the same whichever was used; a new source is one more `read(path)`. **An upload's bytes
and text are never kept:** not in a file, not in the job after it starts, and not in `raw_prompt`,
which is built again from `Submission.without_contents()`. A signed-in admin's file submission has
`is_test = 1`, which Analytics leaves out (`NOT_A_TEST`). A message that says what to do next takes
its ending from `_then(source)`: never write "push" into one.

**Private repositories.** The student's tokens are in `localStorage` (`static/js/github-tokens.js`), one
for each repository, and match on the whole `owner/repo` only, in the browser and again in
`lab_submission.token_for`. A token arrives as `github_token`, only with the source `private-github`, and
leaves the job before anything else runs. **It is never in a message, a log, a prompt, a row or a file,**
so every error about one is a fixed text. `_token_headers` gives it to three hosts and refuses all others.
A request with a token neither reads nor fills the file cache. The raw host is asked first, and the contents
API only when that gives a 404: raw took a real fine-grained token on 2026-12-31, but GitHub does not document it. `Submission.private`
decides whether file text stays out of `raw_prompt`.

**Uploads in the Gradescope download.** `static/js/graded-files.js` keeps the last graded upload of each
question in IndexedDB, with the answer that names its hashes; `dashboard.js` adds it to the zip as
`files/<qtag>/` only while that is still the saved answer. `gradetests._uploaded_files` mirrors it.

**A file list with `web_search`** is a warning in `unit_problems`, so that a portal loads the unit, and an
error in `authoring_check`.

**Answers in the student's own files** (`plans/local_answers.md`, `docs/student/local.md`). `llmgrader_work`, in the
same package, answers typed questions, labs and projects from a folder with `responses.xml`: `units`, `start`, `check`,
`copy_results`, `grade`, `copy_grades`, `submit`, `set_key`. `responses.xml` (`responses.py`) is the student's: it says what answers each question,
is edited as text so that comments stay, and never holds a grade or a key. What a question takes, its files and its
checks come from the portal's `/unit`, with a copy in `grades/` for `check` offline. That JSON is sorted, so the
questions' order is in `qtags`. The tool is a client of the page's own routes, and students keep old versions of it, so
those must stay compatible; `tests/services/test_work_tool.py` runs it against the real app and autograder. Keys
come from `set_key`, which saves them in `~/.llmgrader/keys.json` (`keys.py`), then the environment. The GitHub token comes only from
the environment. None is ever an option, or in an output or the work folder; no redirect is followed. An agent's shell
has no terminal, so `set_key` opens a window (`key_window.py`, a process of its own), and the agent never sees the key. Never trust `isatty()` alone: it is true for
`NUL` on Windows. A key in the Windows registry is used only when the student presses its button.
`grades/` has the last grade of each question and is ignored by Git; `grades_final/` has those that count, is meant to be committed, and
is written only by `copy_grades` and `submit` (`grades.py`). Nothing is paid for twice: a grade is kept with a hash of what was graded, and a job's id as soon as it starts. Model
text is escaped before it is formatted. The students' skill, `skills/llmgrader-work`, ships in the tool, and `start` copies
it into their repository. It tutors, and never refuses a student who is stuck. The instructor's
`agent_guidelines.md`, in the public course repository, is the one file whose instructions it follows, and only on how to help; `start` never copies it.

**The starter and cloud sessions** (`plans/student_starter.md`). `services/starter.py` writes the public repository that students copy, never fork. A copy
gets no later change, so nothing that can go out of date goes in; `README.md`, `AGENTS.md` and `CLAUDE.md` are the instructor's after the first time. Every agent reads
`AGENTS.md`, and `CLAUDE.md` only includes it. The skill comes from the installed `llmgrader-lab`, into `.claude/skills` and `.agents/skills` (`skill.FOLDERS`), since Codex reads
only the second. The course connector is in three files, one for each agent (`starter.connectors`). The skill and the settings must agree on **one form of each command** (`starter.PLACES`): the environment beside the repos by its path, and the plain command in the
cloud, where there is no environment. No option of the tool or of `lab_build.py` can be shortened, or a rule about `--yes` or `--grade` would miss it. A cloud session of Claude can add a key only as a header, so `header_key` in `routes/api.py` reads
`ProviderKey.header`, after the body's key and only for the model's own company. `/api/models` returns `header_keys`, names of companies and never a key.
`keys.HEADERS` in the tool is a copy, and a test holds them equal.

**A student's whole repository** (`plans/private_projects.md`; steps 1 to 3 built, the student's tool not yet). `<tool>repository</tool>`:
the grade job opens the repository in the answer (`services/repository.py`) before any paid call, and the model asks for files in rounds
(`services/repository_tools.py`, with a loop in each caller). One deadline covers everything, and **no request to a model starts after it**,
so the SDKs' own retries are off there. What was sent is never edited, only added to: Claude's thinking is valid only so, and the cache
needs it. The files' text is in tool results alone, never in `raw_prompt`. `store` is false for these and for private labs.

**Signed grades.** With `<digitalsign>` and `LLMGRADER_PRIVATE_KEY`, a finished job's result has `signed`, a record of
the grade that the portal signed. `POST /c/<id>/api/submission/<unit>` takes a unit's grades, checks each record, works out the
scores and returns `results.json`, `results.txt` and the signature. The page and the tool only put them in a zip. **Never add a
route that signs text it is sent.** A record starts with a line that is not JSON, so it can't pass for a `results.json`.

**Parts and checks** (`plans/lab_checks.md`) are in the tool: `runner.py` runs the author's
checks and the student's code in one new process, and imports nothing but the standard library,
before the lab's folder is on the path; `parts.py` saves the outcome in `results/` and copies it
to `results_final/`, which alone is submitted. The saved record has no time, user or folder, so
the same outcome gives the same bytes. It is the student's file: evidence, never proof.
On the portal, `lab_submission.read_results` calls the record current, stale or missing before any
paid call. Only a current one is sent, fenced as the student's text, and no item is met by a result
alone. A lab's part is a question, named by its qtag's slug (`lab_documents.part_id`), or a part of
its one question: then `part=` on `<file>` and `<check>` holds labels. A run and its record always cover the whole question. `for_part` (portal) and `Part.only`
(tool) say what one part needs, and must agree. The build
copies `checks.py` to `unit_documents/<unit>/_checks/`, to compare its hash.

**A lab in steps** (`plans/lab_steps.md`, built) is `lab_tool/src/llmgrader_lab/steps.py`. A step is a method of the
student's ordinary class. `Lab` swaps each object's class for a watching subclass while a step runs, which is how it knows
what the step read and set, and what a failed check holds back. Never cache a variable between runs: only a step with
`needs` is skipped, by the dates of its files. It imports the standard library only; NumPy only if the lab already did.
`check` runs the same engine: `runner.run_steps` finds the lab through `steps.hosted`, and `parts.run_steps` writes every question's
record from one run. `uses` in a record says which files each check and plot came from, and `Results.out_of_date` goes by it. A
result with no entry may depend on anything. A lab without steps must keep giving the same bytes.
An `InstructionStep` is what the student does: it runs nothing and has no outcome, so it is never in a record. `Lab.to_do` picks the one shown as `Next`,
or the first step that `--through` did not reach. `[ran]` is only how a step that is not a check is printed: its state is still `ok`.
A `GradeStep` costs money, so it runs only for `--grade <step>`, which names one and runs nothing else; `check` must always skip it. It
imports `grade.py` when it runs and never sooner, since the runner loads `steps.py` in a Python that may lack the tool.
`lab_publish` runs it once on the solution, where every step has to work, and once on the starting files; `Run.steps` and `Run.grades` are for that
and never in the record. `example_repo/labs/kde_steps` is the example.
In the XML, `steps=` takes the place of `function=`. The version of the checks is a hash of both of the author's files (`rules.checks_hash`), so
use `lab_documents.checks_files`, never `checks["src"]` alone. The validator parses the build file and never runs it.

**`<document repo="course">`** is read from the clone that `<code root>` names, when the package is
built: front matter off, several files joined into one `.md`. The portal sees only the package. The
files are returned as build inputs, which is what records the course repository's commit.

**Skeletons and publishing.** `services/lab_skeleton.py` turns an annotated
solution into the students' file: hwdesign's `labkit` markers, plus notebooks,
whose outputs never survive. `llmgrader_publish_lab` publishes any unit: one without labs is just
`responses.xml`, in the folder that `lab_documents.published_folder` gives. `lab_documents.given_bytes` is what students get, and
`question["given_files"]` what the grader is told they got: also in
`STUDENT_EXCLUDED_FIELDS`. `services/lab_publish.py` works everything out and
checks it before it writes a byte: every file in the lab's folder is settled, no
marker is left, and no line of a solution block is in any output. It never
publishes `<solution>`, `<grading_notes>` or an item's `<notes>`. A document that
only students need (`_graded_documents` leaves it out) is not packaged.
A lab with `<checks>` is published only if they pass on the solution and not all on the
starting files, which needs `llmgrader-lab`. **`--dry-run` and `--check` must never run a
lab's code:** they are in `FREE_COMMANDS`, which an agent runs without asking.

### Practice grading in the MCP

`get_grading_prompt` and `score_grade` (`plans/mcp_grading.md`) let a
student's own AI grade an answer the portal's way. The prompt is
`Grader.build_task_prompt` plus `_build_message_content`'s image line, byte
for byte, with `content.STUDENT_ANSWER_PLACEHOLDER` where the answer goes;
the tool takes no answer, so the student's words never reach the server for
it. `score_grade` runs the AI's JSON through `GraderRawResult` and
`grade_post_process`, and turns a reply the portal would mark `error` into a
`ToolError`. Its `grade` is in `REDACTED_ARGUMENTS`. Neither tool calls a
model or writes a submission row -- the one Render worker must never wait on
OpenAI for an MCP call -- and every result is labelled a practice estimate.

### The mirror and its sync

The portal keeps a shallow, sparse, partial clone under
`<storage>/courses/<id>/code/mirror` of exactly the `includes` the build
derived from the mirror items and patterns (`materials.mirror_includes`),
only when `LLMGRADER_MCP_CODE` is set; without it, package items are served
alone. A sync builds an immutable `CodeSnapshot` -- every servable file as a
`SourceFile` with format `text` or `page`, and each PDF rendered once into
`code/pdf/<sha256>/` (`attach_pdfs`, PyMuPDF if present) -- so readers take
no lock and a sync swaps it in one assignment. A commit whose
`materials.xml` fails its schema is not served.

**No request waits on GitHub.** `CodeLibrary.warm()` runs on every `/mcp`
POST; a copy older than the TTL is refreshed on a background thread while the
call is answered from the copy in hand, and a failed sync keeps the last good
one. Only a course with no copy at all waits, for `FIRST_FETCH_WAIT_S`, and
then `list_materials` serves the package items with a `note`. Tests reach git
through `code.run_git` and `code.remote_url`, which they patch. See
`plans/demo_code_mcp.md` and `docs/admin/mcp/sources.md`.

Manage Courses shows each course's served commit and offers Update now
(`plans/demo_code_admin.md`). **Admin code endpoints never wait on git**:
`GET /api/admin/courses[/<id>/code]` answers from `CodeSync.overview()`, which
reads files only, and `.../code/check` and `.../code/update` start a thread
and return 202; a test holds them to one second while `run_git` hangs. A sync
writes `progress.json` (its stage) as it goes and deletes it at the end, and
`state.json` now carries the served commit's `committed_at` and `subject`.
`check_remote_in_background` and every successful sync write `remote.json`
(the branch head). Both are files beside `state.json`, not fields in it,
because `state.json` is rewritten whole at the end of a sync and a second
writer's fields would be lost, and files rather than memory so a poll that
reaches another worker sees them. `code_status` decides the status word for
the column and the dialog alike.

### Course content format

Courses are defined as **XML files** validated against `llmgrader/schemas/unit.xsd` (questions/solutions/rubrics) and `llmgrader/schemas/llmgrader_config.xsd` (course metadata and unit references). `UnitParser` handles schema validation, CDATA cleaning, and line-number mapping for error reporting.

Solution figures are sent to the grading model as data URIs, and a model rejects the whole request over one image it cannot read. So `UnitParser._extract_solution_images` sends only `MODEL_IMAGE_TYPES` (PNG, JPEG, GIF, WebP): an SVG still shows on the page but is left out of grading with a logged warning, and `create_soln_pkg` names each one at build time. Student images need no check; the browser re-encodes them as JPEG.

`PromptBuilder` selects from several prompt templates depending on grading mode: `partial_multi_all`, `partial_multi_single`, `partial_single`, and binary-credit equivalents.

### Authentication

Controlled by `LLMGRADER_AUTH_MODE` env var (`normal` = Google OAuth, `dev-open` = no auth). OAuth credentials: `LLMGRADER_GOOGLE_CLIENT_ID`, `LLMGRADER_GOOGLE_CLIENT_SECRET`, `LLMGRADER_GOOGLE_REDIRECT_URI`. Initial admin seeded via `LLMGRADER_INITIAL_ADMIN_EMAIL`. User/admin data stored in SQLite.

### Gradescope integration

`llmgrader/gradescope/autograde.py` reads a submission results JSON and writes the Gradescope-formatted output to `/autograder/results/results.json`. This runs outside the Flask app as a standalone script.
