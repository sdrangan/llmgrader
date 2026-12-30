---
name: llmgrader-course-authoring
description: Start an LLM Grader course and write its content -- the course skeleton and llmgrader_config.xml, unit XML questions, solutions, rubrics and grading notes -- then validate, build the solution package and preview it. Use when the instructor asks to create, start or set up a new LLM Grader course or a skeleton of one; to write a unit from their homework and solutions; to write, draft, add, fix or revise a question, part, rubric item or grading note; to make a question or lab answered with files, uploaded or from GitHub; to add a unit or image to the course; to let students answer in their own files or with an agent, make the template repository they copy, or write guidelines for the students' agent (agent_guidelines.md); to check or validate unit XML; to build, rebuild or preview the course package; or to release, publish or upload the course to the portal.
---

# Authoring LLM Grader course content

A course is a repository holding `llmgrader_config.xml` and the unit XML
files it lists. Each unit holds questions, and each question holds its text,
a reference solution, optional parts, a rubric and grading notes. The portal
grades a student's answer against the solution and rubric with a model.
`create_soln_pkg` builds the package. The instructor uploads it, or asks you to
release it, if the course is set up for that.

You draft, edit, validate and build. The instructor decides what a question
asks, what earns credit, and when content goes to students.

The phase files cite the manual by its path in the LLM Grader repository,
such as `docs/admin/buildcourse/rubrics.md#avoiding-double-counting`. The same
page is published as
`https://sdrangan.github.io/llmgrader/docs/admin/buildcourse/rubrics.html#avoiding-double-counting`.
The schema is `llmgrader/schemas/unit.xsd` in the LLM Grader package. Every
command has `--help`.

## Where things are

Find them; don't assume a layout.

- **The course root** is the directory holding `llmgrader_config.xml`. Run
  commands from it.
- **Units** are the files under `<units>` in the config. Read the config to
  find a unit by name rather than searching the tree, since a unit not listed
  there is not in the course.
- **Grading tests** are `<unit_test>` files, usually in a `tests/` folder
  beside the unit.
- **Images** are served from `/pkg_assets/...`, which the config's `<assets>`
  maps to files in the repository.
- **If the course has its own `CLAUDE.md`**, it describes the course's
  conventions. Follow it where it is more specific than this skill.

## Start from the state

**No `llmgrader_config.xml` yet** (here or in a folder above) means a new
course. Go to [course.md](course.md).

Otherwise, before any change, run, from the course root:

```
llmgrader_validate --quiet
git status --short
```

The first checks the config and every unit it lists, which takes a few
seconds. The second shows what is already being edited. Report an error
that's already there before changing anything, so the instructor knows it
wasn't yours. Don't fix an unrelated error without asking.

Then go to the phase:

| The instructor wants | Phase |
| --- | --- |
| A new course, or a skeleton of one | [course.md](course.md) |
| A unit written from their homework and solutions | [question.md](question.md#filling-a-unit-from-existing-material) |
| A new question, or a change to a question, solution, rubric or grading notes | [question.md](question.md) |
| A question that students answer with files, or a change to where the files may come from | [files.md](files.md) |
| A lab: files, with starting files, checks, reference documents or parts | [lab.md](lab.md) |
| Students to answer in their own files, or with an agent; the class's public repository; the template that students copy | [students.md](students.md) |
| Guidelines for the students' agent, on how to help with a lab or unit | [guidelines.md](guidelines.md) |
| A new unit, an image, a config change, a package build, a local preview | [package.md](package.md) |
| A question or its solution on the course's HTML slides | [package.md](package.md#questions-on-html-slides) |
| Grading tests, or to know how a rubric really grades (paid grading calls) | The `llmgrader-grading-tests` skill |

## Rules

- **Edit only the course repository.** LLM Grader's own code, schemas and
  docs are read-only here, even when they are open in the same workspace.
- **When the course needs something LLM Grader doesn't do** (running code,
  say), tell the instructor plainly, offer the supported way round it, and
  offer to draft a feature request for the LLM Grader repository. Don't
  change LLM Grader from here: a new feature is made in a session working
  in that repository. Opening the issue publishes it, so that waits for
  their go-ahead.
- **Never use student work.** Don't copy a student's answer, submission or
  feedback into a question, a grading note, a test case or this
  conversation. Write test answers and examples yourself.
- **Validate after every edit:** `llmgrader_validate <unit file>`. It is
  free, and it catches schema errors, rubric mistakes and broken image paths
  with line numbers. Don't call an edit done while it reports an error.
- **Never change `<course_id>`.** It ties the course to its submissions, its
  storage and every student's saved work. Renaming a course is not
  supported, and a package with a different id is refused on upload.
- **Leave `git commit` and `git push` to the instructor** unless they ask
  for them. Show what changed with `git diff`.

## Stops

A stop is a point where you report and wait for the instructor's explicit
go-ahead. A go-ahead covers what it was given for, and nothing larger.

0. **Before creating a course.** Say its name, semester, `<course_id>` and
   units. The course id is permanent, so the instructor confirms it
   ([course.md](course.md)).
1. **Before drafting a new question or rewriting one.** Say what it will
   ask, its parts and points, binary or partial credit, the model tier, and
   which existing question you're modeling it on. The instructor owns the
   content, so get it right before writing XML.
2. **After drafting or editing a question.** Show the question text, the
   solution and the rubric as a diff or in full, say that it validates, and
   point out anything you weren't sure of. The instructor reads the rubric:
   whether an item awards the right evidence is their judgment.
3. **Before changing a question students may already have answered.**
   Renaming a `qtag`, changing points or parts, or changing what earns
   credit in a unit that is already in the uploaded package. Say what
   changes for students who already submitted.
4. **Before anything that costs money.** Paid grading (`llmgrader_test
   run`, `llmgrader_answer`) is how a rubric is tested against answers. The
   `llmgrader-grading-tests` skill covers it, with a dry run and a stop
   before each run. Don't start one from here.
5. **Before anything that reaches students.** Building the package is
   free and local, so stop with the built file's path. In a course set up
   for it, you may release to the portal, but only when the instructor asks
   for a release ([release.md](release.md)). Otherwise uploading is theirs,
   in a browser, and so is uploading an autograder to Gradescope. Never ask
   for the portal's upload token. Adding a solution to the public slides, publishing a lab or a unit
   ([lab.md](lab.md)), writing the students' template ([students.md](students.md)) or guidelines for their agent ([guidelines.md](guidelines.md)) counts too: it stays in that repository's git history.

Every stop is one of three kinds: before money is spent, before students
see something, or at a judgment that's the instructor's. If you reach such a
point and it isn't listed, stop there too.
