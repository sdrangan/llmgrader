# Changelog

Versions follow semver, where the public surface is the course file format
and the portal's storage layout. Before 1.0, a change to either is a minor
version. Read "Upgrading" for every version between yours and the new one.

## Unreleased

- **Saving an API key works from any agent** (`llmgrader-lab` 0.12.0). `set_key` opens a small window that stays in front, on Windows, a Mac and Linux, and a
  rejected key can be pasted again. In Claude Code on Windows it opened nothing, and hung. Where no window can open, it asks in the terminal, and
  `--terminal` asks there always. If Windows has a key that the agent's shell did not get, as with GitHub Copilot, the window has a button to use it.
- **Projects in private repositories.** `<tool>repository</tool>` lets the model read the files that it needs from the student's GitHub repository, public or
  private, with OpenAI or Claude. For a private one, the student saves a token in Preferences. Upgrade the portal before you load a package that uses it. In a question
  that used `web_search` for this, change the tool, and take out the grading notes about searching and URLs. See
  [the `<tool>` element](docs/admin/buildcourse/unitxml.md#-tool-element-optional). Run `llmgrader_agent_setup` for the new authoring skill.
- For a lab in a private repository, or uploaded, OpenAI is asked not to store the request.
- **Labs in steps are easier to debug** (`llmgrader-lab` 0.11.1). `Next` names the check that was not run, in place of the next piece. A step that only ran says `[ran]`, and `[ok]` is for a
  check that passed. The starter has a `.vscode/launch.json`, so that F5 runs a lab up to a step, and `start` adds it to a work repo that has none. The students' skill runs a step, looks at a few values,
  and then runs the check. If your own pages show a lab's output, change `[ok]` to `[ran]` on the lines that are not checks.
- **The course connector for Copilot and Codex.** The starter has it in `.vscode/mcp.json` and `.codex/config.toml`, and not only in `.mcp.json` for Claude Code. Run
  `llmgrader_publish_starter` again to get them.
- **Any agent, and a virtual environment** (`llmgrader-lab` 0.11.0). The students' skill works with Claude Code, GitHub Copilot and Codex: `start` and the starter
  put it in `.claude/skills` and `.agents/skills`, and the starter has an `AGENTS.md`. On a student's computer, the agent installs into `../.venv`, beside the repos, and
  never into the system Python. In the cloud it uses the Python that is there. Claude Code no longer asks before a lab's free steps or the course connector. The tool and `lab_build.py`
  take no shortened options.
- **A solution on an open slide is a worked example.** The course MCP lets the assistant show it freely, and the same solution from the portal. A search says which of its hits are
  solutions to hold back.
- **Guidelines for any agent.** The guide and the authoring skill say how to write `agent_guidelines.md` so that it fits every agent.
- **Upgrading a starter:** run `llmgrader_publish_starter` again with `llmgrader-lab` 0.11, and move your own rules from `CLAUDE.md` to `AGENTS.md`. Students who already have a copy keep their old
  `.claude/settings.json`. Run `llmgrader_agent_setup` for the new authoring skill.
- **Fixes from the first lab converted to steps** (`llmgrader-lab` 0.10.1). `check` says when the lab's files are not the portal's version, in place of "tell
  your instructor". A step that made no plot says to return the figure, and a waiting step names only the step that sets the variable.
  `llmgrader_publish_lab` warns of files that students still get and the lab no longer publishes. `llmgrader_validate` takes a folder.
- **The student guide on labs starts from the student's own files and an agent.** [Do a Lab](docs/student/lab.md) is rewritten, and
  [Do a Lab in Steps](docs/student/labsteps.md) and [A Lab Graded from GitHub](docs/student/labgithub.md) are new. All guides and both skills now say
  **course repo** for the public repository that students read, and **work repo** for a student's own. `llmgrader-lab` 0.10.0 has the skill.
  A lab's `RUBRIC.md` says so too: publish your labs again to update theirs.
- **[Build a Lab in Steps](docs/admin/buildcourse/labsteps.md)** is a new page for instructors: what to ask the agent, what it makes, and what to check.
  The authoring skill follows it: run `llmgrader_agent_setup` to get it.
- The example lab `labs/kde` takes a folder, a zip or a link to GitHub. It took only a link.
- **Labs in steps** (`llmgrader-lab` 0.10.0). Your build file lists small steps, with checks between them, and a student runs up to any
  of them with `python lab_build.py --through STEP`. A unit asks for it with `<checks src="checks.py" steps="lab_build.py">`.
  An `InstructionStep` says what the student has to do, and each run ends with the next one. A
  failed check holds back only what uses its variables, and an edit puts out of date only the questions and parts that it can change. A
  `GradeStep` has the portal grade a question or a part, only with `--grade STEP`, and asks before it is paid. `llmgrader_publish_lab`
  runs every step on your solution. See "A lab in steps" in the Lab Format page, and `example_repo/labs/kde_steps`. Labs without
  steps work as before. To use it, the portal needs this version, and students need `llmgrader-lab>=0.10`. Run `llmgrader_agent_setup`
  to get the authoring skill that knows it.
- **Fixed in the student's tool:** `grade --part` on uploaded files left out code that only another part lists, even if the checks ran
  on it. The portal then called the results out of date.
- **`agent_guidelines.md`,** an optional file in the public course repo, says how the students' agent should help with a lab, a unit or the whole
  course. The students' skill reads it there from `llmgrader-lab` 0.8.2, and `start` does not copy it. The course-authoring skill writes one:
  run `llmgrader_agent_setup` to get it. The students' skill also shows what a question is about before it asks it.
- **`llmgrader-lab` 0.8.1.** In a cloud session, the students' skill looks for work on the branches of earlier sessions, and offers to put it on `main`, where the
  next session starts. It says once that it saves to the private repository, and pushes nothing to a public one. It gives only slide links that a tool
  returned, and never guesses a due date. `grade --dry-run` says if there is an API key even when nothing is answered yet.
  Before the form for a key opens, the skill says where to get one, and that the form may call it a token.
- A lab's `RUBRIC.md` and the course MCP's `get_question` name `copy_grades`, the step between grading and the zip. Publish
  your labs again to update theirs.
- **The course-authoring skill sets up students' own files**: the public course repo, publishing a unit, and the
  template that students copy. Run `llmgrader_agent_setup` in a course repository to get it. The admin guide has a new
  section, How Students Will Work.
- **Claude's thinking is in the Feedback panel.** It appears there while the model grades, in place of the
  last feedback, and is a closed "Show thinking" section afterwards. It was under the answer.
- **A question can show it to students.** `<show_thinking>true</show_thinking>` in the unit XML; off by
  default. A student sees only the thinking on their own answer, and it is still never stored. It can quote the
  solution and the rubric, so `llmgrader_validate` warns about each question that has it on.
- **A question can hide its rubric until it is graded,** with `<rubrics student="after_grading">`. The page's data,
  the course MCP and a lab's `RUBRIC.md` then leave it out, and a practice estimate is refused. Feedback still shows
  each item's label, points and result. Without the attribute, nothing changes. `llmgrader-lab` needs no update.
- **Students can upload their files.** `<submission sources="folder, zip, github">` says where the
  files may come from: a folder or a zip on the student's computer, or a public GitHub repository.
  The first is the one that the page recommends. The browser sends only the files that the
  question needs, and shows them first. All sources are read, limited, graded and scored alike.
  `type="github"`, or no attribute, means what it always did.
- **An upload is not kept.** The database has each file's name, size and SHA-256, and not its
  text. The feedback says "uploaded" where it names the commit of a GitHub submission.
- **Students can keep their repository private.** With the source `private-github`, a student makes a
  fine-grained token for that one repository and saves it in Preferences, under Private
  repositories, with a button to test it. The token stays in the browser. It is sent only with the
  student's own request, for the repository of exactly that name, and goes only to GitHub. The portal keeps
  neither the token nor the files, and never caches them.
- **The Gradescope download has the uploaded files,** in `files/<question>/`, so that a person can look at
  them. The student's browser keeps those of the last grade. `llmgrader_test run --gradescope` does the same.
  The autograder does not change.
- `llmgrader_validate` reports `<submission>` together with `<tool>web_search</tool>` as an error. A portal
  still loads such a unit.
- The authoring skill chooses between a typed answer, a file submission and an open project, asks where the
  files may come from, and has an example of each. It never changes an existing question's sources unasked.
- An admin can use any source on any file submission. A signed-in admin's try is marked `is_test`,
  and the ready-made Analytics queries leave it out. One of them lists only these.
- `llmgrader-lab` 0.4.0: `check` needs no Git for a lab that can be uploaded, and says which folder
  to choose. `--upload` leaves out the Git checks for a folder that is on GitHub.
- `llmgrader-lab` 0.5.0: `check` does not call a private repository a mistake if the lab allows one.
- `RUBRIC.md` and the MCP's `get_question` say how each lab can be submitted.
- **Students can answer any question in files on their own computer.** `llmgrader-lab` 0.6.0 has a new command,
  `llmgrader_work`. `start` makes a folder from the course's, with the questions as a page and a file for each answer;
  `check` says what is missing; `grade` has the portal grade typed answers, labs and projects, and shows the
  feedback; and `submit` makes the zip for Gradescope. `responses.xml` in the folder says what answers each question. Keys
  come from the environment only, and an answer that did not change is not graded twice. It replaces `llmgrader_lab`.
- **`llmgrader_publish_lab` publishes any unit,** and not only a lab. It writes `responses.xml`, which replaces `lab.json`.
- **A skill for the students' AI agents,** `llmgrader-work`. `start` copies it into the student's folder. It helps with
  the work, and has it graded when asked.
- **`llmgrader-lab` 0.7.0 keeps the grade that a student chooses.** `grade` writes to `grades/`, where the next grade replaces it.
  `copy_grades` copies it to `grades_final/`, and `submit` makes `grades_final/submission.zip` from there. Grades of 0.6.0 are moved
  to `grades/` by themselves.
- **`llmgrader_work set_key`** saves a student's API key once for their computer. An agent can start it: the student types the key in a
  window of its own. A saved key comes before an environment variable.
- **Students can do a whole unit with Claude.** `llmgrader_publish_starter` writes a small public repository that each student copies into a
  private one. It has the students' skill, settings and the course's address, and no question, solution or rubric.
- **The portal takes a student's key from a header,** `X-LLMGrader-OpenAI-Key` or `X-LLMGrader-Anthropic-Key`, for a cloud session, which can add
  a key to its requests but not show it. A key in the request itself comes first. `/api/models` lists in `header_keys` whose came.
- **`llmgrader-lab` 0.8.0** uses such a key, and has `llmgrader_work units`, which lists a course's units. Its skill goes from "I would like
  to start the unit 1 problems" to the zip.
- **The portal signs each grade.** For a unit with `<digitalsign>`, it makes the submission only from grades that it signed itself.
  Before, it signed whatever scores the browser sent. The route `/api/sign` is gone.
- `example_repo/mixed` has one question of each kind.

### Upgrading

- Nothing to change in an existing course's files.
- Upgrade the portal before you load a package that uses `sources`, `<show_thinking>` or `<rubrics student=...>`: an
  older portal cannot load a unit that has one of them.
- The `submissions` table gets three columns by itself: `submission_source`, `submission_files`
  and `is_test`. In a query of your own, leave out tests with `is_test IS NOT 1`.
- **To allow more sources in a course:** add `sources` to each `<submission>`, with the one that you
  recommend first; change any text that tells students to push; list `llmgrader-lab>=0.7` in the course's
  `requirements.txt`; and run `llmgrader_publish_lab` again.
- **To give students a starter repository:** upgrade the portal first, then see `docs/admin/buildcourse/starter.md`.
- If `llmgrader_validate` now reports a question with both a file list and `web_search`, remove one of the two.
  Until then, `llmgrader_upload` refuses the course.
- **For answers in students' own files:** put `<portal>` and `<course_id>` in `llmgrader_config.xml`, list
  `llmgrader-lab>=0.7` in the course's `requirements.txt`, and run `llmgrader_publish_lab` for each unit. Publish
  labs again too, and delete their old `lab.json`: the new tool doesn't read it.
- **Upgrade between assignments if a unit has `<digitalsign>`.** A grade from before has no signature, and the student has to press
  Grade again before they can submit it.
- To hide the rubric of a lab that is already published, run `llmgrader_publish_lab` again. The old `RUBRIC.md` stays in
  the public repository's history.
- Run `llmgrader_agent_setup` in the course to get the new authoring skill.
- The portal now needs Flask 3.1 or later.
- Before students upload, change the portal's start command, or one slow upload holds up every page:
  `gunicorn --workers 1 --worker-class gthread --threads 8 --timeout 120 "llmgrader.app:create_app()"`. Keep it at one worker.

## 0.9.0

- The guide explains what a lab is, follows the KDE lab from the question to the grade, and
  says what checks are for and what the grader decides. The format is on a page of its own,
  `docs/admin/buildcourse/labformat.md`.
- **Labs that are one question with several parts.** `part="1"` on a `<check>`, and
  `part="2, 3"` on a `<file>`, name the parts that use it. Grading one part then asks only
  for that part's files, and the grader sees which part each result belongs to. With
  `llmgrader-lab` 0.3.0, `check --part 1` shows only part 1's checks, and `check` groups them
  by part. One run and one results file still cover the whole lab.
- **Documents from the public course repository.** `<document repo="course" src="docs/a.md,
  docs/b.md">` reads the lab's pages when the package is built, without their front matter,
  and `package_info.json` records the commit. No copy to keep in the private repository.
- `get_question` and `RUBRIC.md` leave `--part` out of the commands when the lab has only one
  question.
- `llmgrader_publish_lab` also stops if every check of one part of a question passes on the
  starting files.
- The student guide describes both kinds of lab in parts.

### Upgrading

- Nothing to change for a lab with a question for each part.
- Upgrade the portal before you load a package that uses `part` on a `<file>` or `<check>`,
  or `repo="course"`: an older portal cannot load a unit that has them.
- If a workflow releases your course, change the version that it installs, in
  `.github/workflows/release-to-portal.yml`, to `v0.9.0`, after the portal has it.
- For a lab that is one question with parts, list `llmgrader-lab>=0.3` in the course's
  `requirements.txt`, and tell students to run `pip install --upgrade llmgrader-lab`. An
  older one still works, and shows every check.
- Run `llmgrader_publish_lab` again for a lab with checks and one question, for the shorter
  commands in `RUBRIC.md`.
- Run `llmgrader_agent_setup` in the course repository for the new skill text.

## 0.8.0

- **`llmgrader-lab` 0.2.0: labs in parts, with checks that run.** `check --part 1`
  runs checks that the lab's author wrote on the student's code. `copy_results`
  copies a run that the student wants to submit from `results/` to
  `results_final/`, and `check --submit` says whether it is still up to date. A lab
  without parts works as before. See `lab_tool/README.md`.
- **The portal reads what the checks found.** `<checks>` in a question names the
  author's checks, and `<check ref="..."/>` in a condition or note points to one.
  Before anything is paid for, the student is told if the results are missing or
  out of date, and can grade anyway. The grader is told that the results are a
  report from the student's computer, and reads the code for itself. A question
  without `<checks>` gets the same prompt as before.
- **`llmgrader_publish_lab` publishes labs in parts.** It writes the lab's `checks.py`
  and a `.gitignore`, and stops if a check fails on your own solution, or if they all
  pass on the students' starting files. `--run-checks` only tries them. A lab with
  checks needs `llmgrader-lab` 0.2 where you publish.
- The example lab, `example_repo/labs/kde`, is now in three parts with checks, and has
  three more submissions.

### Upgrading

- 0.7.0 was not tagged, so read its notes below too.
- Nothing to change on the portal. Upgrade it before students get a lab with
  `<checks>`: an older portal cannot load a unit that has them.
- For a lab with checks, list `llmgrader-lab>=0.2` in the course's `requirements.txt`,
  and tell students who have 0.1 to run `pip install --upgrade llmgrader-lab`.
- Run `llmgrader_agent_setup` in the course repository for the new skill text.
- Rebuild a course's package only if you add `<checks>` to it.

## 0.7.0

Not tagged. Its changes are released in 0.8.0.

- **Labs graded from a student's GitHub repository.** A question with a
  `<submission>` lists the files that students must have in a folder, and is
  answered with a link to it. The portal reads those files at the latest commit,
  says which are missing before anything is paid for, and grades text, code,
  notebooks and plots. The commit is stored with the grade. See
  `docs/admin/buildcourse/labs.md`.
- **Reference documents.** A unit's `<documents>` lists plots, numbers and code
  for the grader, and `<doc ref="..."/>` in a rubric, solution or note points to
  one. They are packaged in a folder that is never served.
- **`mcp` levels.** A document, and now a question's `<solution>`, can be `open`,
  `tutor` or `private`. The course MCP gives `open` documents with `get_question`
  and `tutor` ones with `get_solution`, and withholds what is `private`,
  `get_grading_prompt` included, which says what it left out. A document defaults
  to `private` and a solution to `tutor`, as before.
- `llmgrader_test` grades a folder with `<submission_dir>`, `llmgrader_answer`
  skips labs, and `llmgrader_validate` checks documents and references.
- **Starting files for a lab.** `student="skeleton"` on a document gives students
  the solution with its marked parts taken out, and `student="full"` the whole
  file. The markers are `BEGIN SOLUTION`, `BEGIN TODO`, `BEGIN STUB` and
  `END SOLUTION`, in code, Markdown and notebooks. The grader sees what students
  were given, and awards nothing for it.
- **`llmgrader_publish_lab`** writes a lab's starting files, its list of files to
  submit, its rubric and its `open` images into the public course repository. It
  stops if a file is unaccounted for or a solution's line would be published.
- **`llmgrader-lab`, a small tool for students**, on PyPI: `llmgrader_lab start`
  copies a lab into the student's repository, and `llmgrader_lab check` says what is
  missing and prints the link to submit. `get_question` and `RUBRIC.md` give its
  commands, and the student guide has a page, Doing a Lab.
- Example: `example_repo/labs/kde`.
- **The question page says what the grader is doing.** With a Claude model, the
  line under the answer goes from "Thinking" to "Writing the feedback" to
  "Checking rubric item 2 of 5" as the reply is written, and a lab says when its
  files are being read. An administrator also sees a summary of Claude's
  thinking. It can quote the solution, so the portal does not request it for
  anyone else, and never stores it. OpenAI models show "Thinking" throughout, as
  before. Prompts, scores and timeouts are unchanged.
- **Fixed: text over the answer.** With a long question, the answer box covered
  the status line below it. The question now scrolls instead.

### Upgrading

- Nothing to change on the portal. For labs it must be able to reach `github.com`
  and `raw.githubusercontent.com`. The new version also installs Pillow, and the
  submissions table gains a `submission_commit` column by itself.
- Run `llmgrader_agent_setup --init` in the course repository for the new skill
  text and the two free `llmgrader_publish_lab` commands.
- Before releasing a lab, list `llmgrader-lab` in the course's `requirements.txt`,
  and build the package again: `get_question` gives students the command to
  install it.

## 0.6.0

- **Lectures written as HTML pages.** The course MCP reads reveal.js decks from
  the public repository `<code>` names: each slide's title, text, equations,
  notes and `data-describe`, with a link to the live slide. `read_material`
  takes a permanent `slide_id` as well as `page`, and outlines and search hits
  give it. A deck names its unit in `<meta name="llmgrader:unit">`. One whose
  unit is not in `llmgrader_config.xml` is skipped and reported, and does not
  stop the build. See `docs/admin/mcp/html.md`.
- **Slides and questions name each other.** `read_material` gives the questions
  a slide's `data-question` names, and `get_question` gives the slides about a
  question and `portal_url`, its page on the portal. A reference that matches
  no question is reported by the build and does not stop it.
- **A `data-kind="solution"` slide carries the instruction `get_solution`
  does**, in an otherwise open deck, and a question slide says it is for
  students to work out.
- Items and `materials.xml` can name a unit by its `<id>`. A material unit's id
  may not be the `<id>` of another unit.
- A docs page's link to an `.html` file in the repository is no longer reported
  as a broken reference.

### Upgrading

- HTML decks need `LLMGRADER_MCP_CODE` set. The MCP usage database gains a
  `slide_id` column by itself. claude.ai keeps its list of tools, so reconnect
  the course once to get `slide_id`.

## 0.5.1

- **Fixed: grades were filed under the default course.** On a portal with
  several courses, every submission was recorded with the default course's id
  and package version, so Analytics showed it under the wrong course. The
  question, rubric and grade were always the right course's.

### Upgrading

- Nothing to change on the portal. Submissions already recorded keep the wrong
  `course_id`; the unit name shows which course they belong to.

## 0.5.0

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

### Upgrading

- Nothing to change on the portal, and no database change. Installing the new
  version also installs the `anthropic` package.

## 0.4.0

- **Release a course by pushing a commit**: an admin creates an upload token for
  one course in Manage Courses, and the new `llmgrader_upload` validates,
  builds, uploads and checks what the portal serves.
  `llmgrader_agent_setup --init --release-workflow` writes a GitHub workflow
  that runs it on a push to the branch `portal`. The token replaces that
  course's package and reads its version, and nothing else. See
  `docs/admin/buildcourse/release.md`.
- `<course>` may end with `<portal>`, the address `llmgrader_upload` uses.
- **A package with an invalid unit is now refused.** It used to load without
  that unit, which disappeared from the course.
- After Load Course Package, the question, solution and rubric on screen are
  redrawn, with a notice of the version loaded and of any question the new
  package drops. Before, the dialog closed and the old ones stayed.
- Every upload checks the archive's paths, links and unpacked size before
  extracting. The limits are 200 MB, or 600 MB unpacked. A load that fails after
  the swap puts the old package back, and a refused archive no longer pushes a
  good one out of the three that are kept.
- Manage Courses says when each package was loaded, from which commit and how.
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

- Nothing to change on the portal, and no database change.
- If a course has a unit that fails validation, its next upload is refused until
  the unit is fixed. Run `llmgrader_validate` in the course's folder first.
- A portal on an earlier release refuses a package whose config has `<portal>`.
- To use the release workflow: upgrade the portal, reinstall `llmgrader` where
  you author the course, then follow `docs/admin/buildcourse/release.md`.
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
