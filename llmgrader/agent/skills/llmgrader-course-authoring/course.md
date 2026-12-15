# Starting a course

The goal is a course repository that validates: a config naming the course
and its planned units, a unit file for each unit, and the shared setup. Units
start empty. The instructor fills them one at a time ([question.md](question.md)),
and a unit appears on the portal once it has a question. Everything here is
free and local.

The manual is `docs/admin/gettingstarted/buildcourse.md` (this flow, step by
step) and `docs/admin/buildcourse/pkgconfig.md` (the config and the course id).

## 1. Check where you are

- **A config already exists** (`llmgrader_config.xml` in this folder or
  above): this is not a new course. Adding a unit is [package.md](package.md).
- **The tools are missing** (`llmgrader_validate --help` fails): LLM Grader
  isn't installed in this environment. It installs from a clone of
  `https://github.com/sdrangan/llmgrader`, beside the course folder, not
  inside it, with `pip install -e <that clone>` in a virtual environment. Say
  which environment you'll install into before installing.
- **Not a git repository**: say so. Run `git init` only if the instructor
  agrees. The course is meant to be its own repository.

## 2. Stop 0: agree on the course before writing it

Propose, in one message:

- **`<name>`**, what students see, and the **`<semester>`**, such as
  `Spring 2027`. Use the course number and title the instructor gave. If they
  gave none, ask for them. Don't make up a course number.
- **`<course_id>`**: lowercase letters, digits, `_` and `-`, at most 64
  characters, such as `robotics`. **It is permanent.** It ties the course to its
  submissions, its storage and every student's saved work, and it can't be
  renamed later. Leave the term out of it, so a corrected package re-uploaded
  mid-semester lands on the same course (`pkgconfig.md#the-course-id`).
- **The units**: a numbered list of names, as students will see them. If the
  instructor gave only a subject, propose a list and mark it as a proposal.
  Say how many there are.
- **The layout**: one folder per unit, `units/unitNN_<short>/<short>.xml`,
  unless the repository already has its own convention.

Wait for the instructor to confirm, especially the course id.

## 3. Set up the repository

From the course root:

```
llmgrader_agent_setup --init
```

It installs the skills into `.claude/skills/`, adds the build output to
`.gitignore`, and allows the free commands in `.claude/settings.json`. It is
safe to re-run, and it merges into files that already exist.

## 4. Write the config and the empty units

`llmgrader_config.xml` at the course root. `<course_id>` comes **first** in
`<course>`. The schema rejects it anywhere else.

```xml
<llmgrader>
  <course>
    <course_id>robotics</course_id>
    <name>Robotics</name>                 <!-- the instructor's own number and title -->
    <semester>Spring 2027</semester>
  </course>

  <units>
    <unit>
      <name>Unit 1: Rigid-Body Motion</name>
      <source>units/unit01_rigid/rigid.xml</source>
      <destination>unit01_rigid.xml</destination>
    </unit>
    <!-- one <unit> per planned unit, in the order students see them -->
  </units>
</llmgrader>
```

`<title>` and `<instructors>`, after `<semester>`, set the portal banner
(`pkgconfig.md#the-page-banner`). Add them if the instructor gave them.

Each unit file starts empty:

```xml
<unit id="rigid" title="Unit 1: Rigid-Body Motion" version="1.0">
</unit>
```

The `id` is short, unique in the course, and unrelated to `<course_id>`.

## 5. Validate

```
llmgrader_validate
```

Each empty unit gives a warning, "no questions yet". That is expected:
report it in one line, not once per unit. Any `ERROR` is yours to fix.

If the instructor described course conventions, such as where their homework
PDFs are or how they number questions, offer to write them into a
`CLAUDE.md` at the course root. Later sessions read it.

## 6. Report

- The course id and name, and the number of units.
- The files written (`git status --short`).
- That the course validates, and that each unit stays off the portal until
  it has a question.
- The next step in the instructor's terms: "Tell me which unit to fill first,
  and where its homework and solutions are." That's [question.md](question.md).

Don't commit unless asked. The package would build now, but the portal
would show nothing. So building and previewing come after the first unit
has a question ([package.md](package.md)).
