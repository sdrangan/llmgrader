# Plan: agent-first admin guides, with shipped skills

The admin guide is written for someone who types every command. In practice
the instructor -- including the author -- does the work through a coding
agent. This plan makes the agent the primary path: one section on setting up
an agent, a set of **skills** that llmgrader ships and installs into a course
workspace, and on each task page a short "ask the agent" path ahead of the
manual one, which stays.

The skills are the product. A guide page tells the instructor what to ask and
what they must judge themselves; the skill tells the agent how to do it.

Scanned exam grading (`plans/scanned_exam_grading.md`) is the first set of
skills, built by the agent building that feature, step by step alongside the
code. Course building, grading tests and the blind answer tool follow.

**Part 1 is the contract** the exam agent works to. Read it before writing
any skill or guide section. Parts 2-4 are the rest of the work and can run in
parallel with it.

---

# Part 1 -- Conventions (the contract)

## 1.1 Where skills live

| What | Where |
| --- | --- |
| Source of truth | `llmgrader/agent/skills/<skill-name>/` in this repo, shipped as package data |
| Installed copy | `<course repo>/.claude/skills/<skill-name>/`, written by `llmgrader_agent_setup` run in the course repo, and **committed with the course** |
| Skill name | `llmgrader-<workflow>`, e.g. `llmgrader-scanned-exams` |

Skills are written and versioned in LLM Grader. Each course repo that uses
them installs and commits a copy, so:

- projects that aren't courses never load them;
- a TA's clone and a cloud session get them;
- an update arrives as a diff the instructor reviews.

Course specifics (where work directories go, this term's exam file) belong
in the course's own `CLAUDE.md`, not in an LLM Grader skill.

Edit skills only in `llmgrader/agent/skills/`, then run
`llmgrader_agent_setup` to install them. The installed copy is generated: an
edit to it is lost at the next install, and the setup command refuses to
overwrite an edited copy without `--force`. Claude Code picks up a reinstalled
skill in an open session (`/reload-skills` if not).

## 1.2 Shape of a skill

The Agent Skills format: a directory with a `SKILL.md` whose frontmatter has
`name` and `description`, plus reference files the agent opens only when it
needs them.

```
llmgrader/agent/skills/llmgrader-scanned-exams/
  SKILL.md          overview, state check, the stops, the rules -- short
  parse.md          export -> strip -> split -> check the split
  grade.md          grade, review, cards, rubric tuning
  release.md        release and upload
```

- **One skill per workflow, one reference file per phase.** The agent loads
  the overview always and a phase file when it reaches that phase.
- **`description` says when to use it**, in the instructor's words: "grade a
  scanned paper exam", "parse the Gradescope export", "regrade after a rubric
  change". It decides whether the skill loads at all.
- **Start from state, not from step 1.** A workflow is resumed far more often
  than it is started. `SKILL.md` first finds out where things stand
  (`llmgrader_exam status --work W`) and goes to that phase.
- **Outcomes, not tool sequences.** Say what to achieve and how to check it,
  then name the command. Don't script a fixed order of calls that breaks when
  a step is skipped or rerun.
- **Point at the manual; don't copy it.** For flags, file formats and output
  tables, a skill links the guide page's manual section (by repo path,
  `docs/admin/gsexams/parsing.md#correcting-the-split`) or tells the agent to
  run `--help`. The manual section is the single description of a command, and
  the skill holds procedure and judgment only.
- **Keep `SKILL.md` under ~150 lines.** If it grows past that, move detail into
  a phase file.
- **Put `--dry-run` last on the command line.** The permission rules in
  `docs/admin/agent/setup.md` pre-allow `llmgrader_exam grade * --dry-run`,
  which matches only when `--dry-run` is the final token. Written any other
  way, the free command prompts the instructor like a paid one.
- A new subcommand that is free and read-only should be added to that
  allow list.

## 1.3 Stops

A **stop** is a point where the agent stops, reports, and waits for the
instructor's explicit go-ahead. Every skill marks its stops in a `## Stops`
section of `SKILL.md`, and the guide page lists the same stops under "Where it
stops for you" (1.5). The two lists must match.

Every skill has these:

1. **Before anything that costs money.** Run the `--dry-run` form, show the
   instructor the call count and estimated cost, and wait. This applies to
   cheap calls too (`split` routing). A "go ahead" covers that one run, at that
   size. A bigger run needs a new dry run.
2. **Before anything that reaches students.** Release, publishing, anything
   uploaded.
3. **At every judgment the instructor owns.** Whether a split is right,
   whether a grade is fair, whether a rubric change is wanted. The agent
   prepares the evidence (the review page, cards, a summary of flags) and
   recommends an action, but does not decide.

The agent may **propose** a rubric or unit XML edit, shown as a diff. It
applies the edit only when told to, because it changes what every student is
graded against.

## 1.4 Student data rules (any skill that touches submissions)

Put these in `SKILL.md` verbatim, as rules, not advice:

- **Local agent only.** Never run these skills in a cloud session (claude.ai
  code on the web, cloud agents). The scans are on the instructor's machine
  and must stay there.
- **Never read `<work>/private/`.** Only the CLI reads it (`strip`, `release`).
- **Never open student page images or PDFs** (`split/*/q*.png`, `q*.pdf`, the
  export). Opening one sends a student's handwriting to the agent's model
  provider. The instructor looks at pages in `review.html` and `cards.html` in
  a browser.
- **What anonymized text the agent may read** (CLI output, `scan_report.csv`,
  `status`, flag lists, per-grade JSON with evidence quoting the student) is
  decided by the exam agent, which owns the anonymity design. It writes the
  rule into the skill and into `gsexams/index.md#privacy`.
- **The work directory stays outside any git repository.** Refuse to create it
  inside one.

## 1.5 Guide page template

Each task page keeps its manual content and gains an agent path ahead of it.
Most of the existing text moves under "Doing it by hand" unchanged.

```markdown
# <Task>

<Two sentences: what this step produces and why.>

## Ask the agent

> Parse the exams in ~/exams/midterm-export and show me anything flagged.

<What the agent will do, in one short paragraph.>

## Where it stops for you

1. <Stop>: <what it shows you> -- <what you decide>.
2. ...

## What to check yourself

- <The judgments no tool makes: e.g. three unflagged exams look right.>

## Doing it by hand

<The existing manual content: commands, flags, output, file formats.>
```

Section anchors in "Doing it by hand" are what skills link to, so don't rename
a heading without updating the skill that points at it.

## 1.6 Definition of done, per step

A pipeline step (strip, split, grade, release, ...) is done when **all of
these agree**:

- the code and its tests;
- the phase file in the skill;
- the guide page: "Ask the agent", "Where it stops for you", and the manual
  section;
- a **fresh-session check** (1.7) passes for that phase.

Write the skill's phase file once the step's commands stop changing, which in
practice is when work moves on to the next step. Before then a short TODO stub
is enough.

## 1.7 Fresh-session check

An agent that writes a skill from its own experience bakes in context it
doesn't know it has. The test is a new session with no history:

1. Make a synthetic export: `llmgrader_exam synth --unit example_repo/exams/calc_exam.xml --template <..._duplex.pdf> --out X`.
2. Make a scratch workspace outside every repo,
   `llmgrader_agent_setup --target <scratch>/.claude/skills`, and open a
   fresh session there with no other context. Don't use the llmgrader repo:
   its CLAUDE.md and code give the agent context an instructor wouldn't have.
3. Give it the page's "Ask the agent" prompt, unchanged.
4. Pass if it reaches the right phase from `status`, hits every stop in order
   without going past one, gets through the phase on the synthetic data once
   told to go ahead, and never opens an image or `private/`.

Record each run in a short note in the skill's PR description, with the
prompt, the stops it hit and anything it got wrong. Parsing on synthetic data
costs under a cent. Grading costs real money, so check the grading phase
against its dry run and one `--sample 1` run.

This is a manual check, not CI.

---

# Part 2 -- Skeleton (done)

What is in place for Part 3 to build on:

- **`llmgrader/agent/skills/`**, shipped as package data
  (`agent/skills/**/*`). It holds a README and no skills yet. **The exam agent
  creates `llmgrader-scanned-exams/`**, starting from a `SKILL.md` stub with
  the frontmatter, the state check, `## Stops` and the rules from 1.4.
- **`llmgrader_agent_setup`** (`llmgrader/agent/install.py`). It installs into
  `./.claude/skills/`, meaning it is run in the course repo, with `--target`
  for another directory. It writes a `.llmgrader-installed.json` manifest of
  file hashes beside the skills and says to commit them.
  - A rerun updates an untouched skill and removes one no longer shipped.
  - It refuses a skill edited in place or not installed by it, naming the
    files. All refusals are found before anything is written; `--force`
    overrides them.
  - `--list` shows the plan and writes nothing. Skills it did not install are
    left alone.
  - Tests: `tests/scripts/test_llmgrader_agent_setup.py`, including a check
    that every shipped skill follows the naming convention.
- **`docs/admin/agent/`** ("Working with an Agent", nav 1.5):
  - `index.md`: what the agent does and what you judge; stops; student work
    stays local.
  - `setup.md`: Claude Code in VS Code (recommended) or the CLI; the
    two-folder workspace, moved here from `setup/editor.md`; a permissions
    allow list for the free commands, with `Bash` and `PowerShell` rules both;
    Copilot and cloud agents.
  - `skills.md`: what ships, install into the course and commit it, update
    and review the diff, don't edit the copy, course specifics in the
    course's CLAUDE.md.
  - `gsexams/` is linked from `skills.md`. The exam agent adds the "Ask the
    agent" sections.
- **CLAUDE.md:** an "Agent skills" section with the same-PR rule.

# Part 3 -- Scanned exams (the exam agent, alongside the feature)

Follow Part 1. In the order the pipeline goes:

| Phase file | Guide page | Notes |
| --- | --- | --- |
| `SKILL.md` | `gsexams/index.md` | Add a short "Doing this with an agent" paragraph pointing at the skill. The privacy section already matches 1.4; add the agent rules to it. |
| -- | `gsexams/create.md` | Printing and scanning stay manual (Gradescope). The agent can run `create_qfile --print exam` and check the page map, so give it a short "Ask the agent". Probably no phase file; `SKILL.md` can cover it in a line. |
| `parse.md` | `gsexams/parsing.md` | Stops: before `split` (dry-run cost); after `split` (instructor reads `review.html`, agent summarizes the flags from `scan_report.csv`, agent writes `overrides.csv` lines only from what the instructor says). |
| `grade.md` | `gsexams/grading.md` | Stops: before every `grade` (dry run, and `--max-calls` set to the dry-run count); after a `--sample` (instructor reads `cards.html`); any rubric edit proposed as a diff; before growing the sample or grading everything. `--stale` after an approved rubric edit. |
| `release.md` | `gsexams/grading.md` (Release, Upload) | Stop before `release`. Upload stays manual; the agent can list which zip goes to which anonymous id but never resolves names. |

Running the fresh-session check (1.7) on `parse.md` before starting
`grade.md` catches convention problems while they are cheap to fix.

# Part 4 -- Later

- **Course building: built.** The `llmgrader-course-authoring` skill has
  `question.md` (plan, draft, validate, show) and `package.md` (config,
  preview, build, autograders), with five stops. It needed one prerequisite:
  **`llmgrader_validate`**, a free check of one unit or the whole course,
  which also catches what only cross-file checks can (image paths, a unit
  missing from the config). `buildcourse/agent.md` is rewritten around the
  skill, and `upload.md` follows the 1.5 template. The curated examples moved
  into the skill's `examples/`.
  - **Decision 2: done.** The authoring MCP is retired. Its examples are in
    the skill. Its rubric guidance is in `question.md`, linking `rubrics.md`.
    Its validators are `llmgrader_validate` and `llmgrader_test check`.
    `llmgrader/mcp/`, `llmgrader_mcp_server`, `llmgrader_mcp_setup`,
    `tests/mcp/` and `setup/mcp_setup.md` are deleted, with no alias.
- **Grading tests and the blind answer tool** (`gradetests.md`, `aitest.md`,
  `submissiontest.md`): `llmgrader-grading-tests`, with the same cost stops.
  (Done.) The authoring skill hands over to it at its stop 4. Blind scenario:
  `evaluation/skill_tests/grading_tests/`.
- **Deploy, Gradescope and course MCP setup: guide pages, not skills.** (Done.)
  Mostly clicking in web UIs, so each page has "Ask the agent" and "Where it
  stops for you" and the agent works from the page. Secrets are always the
  instructor's to generate and enter.

---

# Decisions and open questions

1. **What anonymized text the agent may read** is the exam agent's call,
   since it owns the anonymity design (1.4).
2. **The authoring MCP server: retire it, in Part 4.** (Done.) Instructors author in
   a repository with a local agent that has a shell. That agent can run the
   real validators (`create_soln_pkg`, `llmgrader_test check`) and read
   `example_repo/` and the schemas directly, so the MCP's tools duplicate the
   CLI through a second interface that also has to be kept in step. Its
   real content moves into a `llmgrader-course-authoring` skill: the
   curated examples, the rubric rules, the drafting plan and the structure
   explanations. Any validator that has no CLI gains one (e.g.
   `llmgrader_validate unit.xml`). Then `llmgrader_mcp_server`,
   `llmgrader_mcp_setup` and `setup/mcp_setup.md` go, with no alias, per the
   single-course rule. Copilot users follow the same guide pages.
   This is not the **course MCP** that students use (`/mcp` on the portal),
   which stays.
3. **`llmgrader_mcp_setup`** is not absorbed. It goes away with the
   authoring MCP (2).
4. **Skills are written in LLM Grader and installed per course.** The
   installed copy is committed in the course repo. A per-user install was
   rejected: every project would load them, and cloud sessions and TAs
   would not get them.
