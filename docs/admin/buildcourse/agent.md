---
title:  Authoring with an Agent
parent: Building a Course Package
nav_order: 0.5
has_children: false
---

# Authoring with an Agent

An agent with LLM Grader's course-authoring skill can write and revise
questions, solutions, rubrics and grading notes, keep the course config in
step, check everything after each edit, and build the package. You decide
what each question asks and what earns credit. The rest of this section
describes the format and the commands, and that's also what the agent
follows.

Set up the agent and install the skills first: see
[Set Up the Agent](../gettingstarted/agent.md).

## Ask the agent

Write what you want the way you'd describe it to a TA. For example:

> Create a skeleton LLM Grader course for my robotics class, Spring 2027.
> I'll fill the units in one at a time.

> Write unit 3 from homework/hw3.pdf and homework/hw3_soln.pdf.

> Add a partial-credit question to unit 2 on the setup time of a two-stage
> pipeline: 10 points, parts (a) and (b).

> In fsm.xml, the rubric for 3(b) gives credit for a single-cycle answer.
> Fix it.

> Add the figure in units/unit04/figs/timing.png to question 2's solution.

> Check the whole course and build the package.

The agent starts by checking the course as it stands (`llmgrader_validate`
and `git status`). In a folder with no course yet, it starts one instead. It
models a new question on a similar one in your course and validates after
every edit. It doesn't commit or push unless you ask.
[Start Your Course](../gettingstarted/buildcourse.md) walks through the first
prompts, with what the agent comes back with at each one.

## Where it stops for you

0. **Before creating a course.** It proposes the course's name, semester,
   course id and units, and writes nothing until you confirm. The course id
   is permanent ([The Course Id](./pkgconfig.md#the-course-id)), so check
   that one. The units start empty, and each one appears on the portal once
   it has a question.
1. **Before writing a new question.** For a whole unit from your homework,
   it proposes every problem at once, in a table. It proposes what the question asks,
   the parts and points, binary or partial credit, the model tier, and
   which existing question it's modeling it on. You correct it before any
   XML is written.
2. **After drafting or editing.** It shows the question, the solution and
   the rubric (in full, or as a diff), confirms they validate, and points
   out what it wasn't sure of. You read the rubric.
3. **Before changing a question students may have answered.** That means
   renaming a question, changing its points or parts, or changing what earns
   credit in a unit that's already uploaded. It says what changes for
   students who already submitted.
4. **Before anything that costs money.** Testing a rubric against answers
   means real grading calls. It stops, gives you the dry-run count and cost,
   and points you to [Testing Your Grading](./gradetests.md) and
   [Testing with AI Answers](./aitest.md).
5. **When the package is built.** It gives you the path of
   `soln_package.zip`, lists the units that changed, and gives you a way to
   preview them. You upload it.

## What to check yourself

- **The rubric awards the evidence you mean.** The grader anchors on each
  item's short label (`display_text`). A label that describes something the
  right answer happens to have also gets awarded to wrong answers that have
  it. Read the labels as a grader would.
- **The question can be answered from its text alone**, and the solution
  shows every step the rubric checks.
- **The preview looks right:** math, figures, part labels. The agent can't
  see a rendered page.
- **Nothing else rides along in the package.** `create_soln_pkg` packages
  every unit as it is on disk, so half-finished work in another unit ships
  too. The agent checks `git status` and asks, but it's your call.

## Doing it by hand

The commands the agent runs are all available to you:

| Task | Command | Page |
| --- | --- | --- |
| Check a unit, or the whole course | `llmgrader_validate [unit.xml]` | below |
| Preview a unit as HTML | `create_qfile --input unit.xml --soln` | [Creating HTML Files](./htmlnotes.md) |
| Check grading tests against their unit | `llmgrader_test check tests/*.xml` | [Testing Your Grading](./gradetests.md) |
| Build the package | `create_soln_pkg --config llmgrader_config.xml` | [Uploading the Package](./upload.md) |

### Checking with `llmgrader_validate`

```
llmgrader_validate units/unit02_fsm/prob/fsm.xml   # one unit
llmgrader_validate                                  # ./llmgrader_config.xml and every unit it lists
```

It runs the same schema and rubric checks the portal and `create_soln_pkg`
run, and reports each problem with its file and line. On top of those it
checks that:

- every `<img>` resolves to a file. A `/pkg_assets/...` path resolves
  through the config's `<assets>`;
- no image carries a `/c/<course>/` prefix, which the portal adds itself;
- the unit is listed in the config. A unit that isn't is left out of the
  package, which gets a warning.

It calls no model and writes nothing, so it's free to run after every edit.
The exit code is 0 when there are no errors, and 1 otherwise. With
`--strict`, warnings count as errors too.
