---
title: Answers from Students' Own Files
parent: How Students Will Work
nav_order: 2
has_children: false
---

# Answers from Students' Own Files

Students can answer a unit in files on their own computer, in any editor, instead of typing on the portal's page. It works
for typed questions, [labs](./labs.md) and projects, in any mix. What students do is in
[Do a Unit by Hand](../../student/local.md).

Nothing changes in your unit. You publish one small file, `responses.xml`, and students start from it.

Before the first one, you need [a public course repo](../students/classrepo.md) and the course on your [portal](../deploy/), which has to be
[newer than release 0.9.0](../students/).

## Ask the agent

> Publish unit 1 so that students can answer it in their own files.

## Where it stops for you

1. **Before publishing**: it shows the files that it would write, and what stays private.
2. **At the commit and push** in the public repo, which are yours.

## Publish a unit

**1. Once, for the course.** `llmgrader_config.xml` needs the course's permanent id and the portal's address, since
the students' files name them:

```xml
<course>
  <course_id>mycourse</course_id>
  ...
  <portal>https://your-portal.example.com</portal>
</course>
```

Add `llmgrader-lab>=0.8` to the `requirements.txt` of your public course repo. It is the students' tool.

**2. For each unit,** in your private solutions repository:

```bash
llmgrader_publish_lab units/one/problems --dry-run   # list what would be written
llmgrader_publish_lab units/one/problems
```

Add `--public ../mycourse` if you have no [course MCP](../students/classrepo.md#doing-it-by-hand). This writes
`units/one/problems/responses.xml` in your clone of the
[public repository](./labs.md#publishing-the-lab), at the path that the unit has in the private one. If two units share a
folder, each gets a folder of its own, named after its file. Then commit and push it.

**3. Load the course on the portal** before students start: they get the questions from there.

## What is published

For a unit without labs, only this:

```xml
<responses portal="https://your-portal.example.com" course="mycourse" unit="Unit 1">
  <question qtag="Derivative">
    <response_file>derivative.md</response_file>
  </question>
  <question qtag="Project proposal">   <!-- optional -->
    <link></link>
  </question>
</responses>
```

It has the questions' names, and **no question text, solution, rubric or note**. A lab in the unit adds its starting files and
`RUBRIC.md`, [as before](./labs.md#publishing-the-lab).

Publish again after you add, remove or rename a question. `--check` tells you if the public copy is out of date. When
students run `start` again, new questions are added to their file, and what they wrote stays.

## A starter repository for agents

With a small public repository that students copy, they can do a whole unit by talking to an agent. See
[A Starter Repository for Students](./starter.md).

## Good to know

- **Students need no GitHub account** for typed answers, or for a lab that allows `folder` or `zip`. Tell them **not to push answers to
  a public repository**, where classmates could read them. The tool warns them.
- **Grades are the same** as from the page, with the same prompt, and appear in Analytics in the same way.
- **Turn on [signing](../setup/gskeys.md)** if the unit goes to Gradescope. The grades are kept in the student's own
  folder, and the portal then refuses any that were changed.
- **Students choose the grade that counts.** A new grade replaces the last one in `grades/`, and `copy_grades` puts the one
  that they choose in `grades_final/`, which makes the zip. So a worse second try costs no points.
- **The tool brings a skill for AI agents,** and you can [guide it](../students/guidelines.md) for each lab or unit. It tutors, sets up files, has work graded and explains the feedback. It has no rules
  about what AI may be used for: say yours in the course's own instructions.

The example course has a unit with one question of each kind:
[`example_repo/mixed`](https://github.com/sdrangan/llmgrader/tree/main/example_repo/mixed).
