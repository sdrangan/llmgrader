---
title: Do a Unit by Hand
parent: Student Guide
nav_order: 4
has_children: false
---

# Do a Unit by Hand

You write your answers in files, in any editor, and run a few commands. This works for typed questions, [labs](./lab.md) and
[projects](./projects.md). It is the same grader as on the portal's page, and it costs the same.

First [set up your repositories](./repo.md), once. Then, for each unit:

```bash
llmgrader_work start ../mycourse/units/one/problems     # make your folder
# write your answers
llmgrader_work check units/one/problems                 # see what is missing. Free
llmgrader_work grade units/one/problems                 # get your grades and feedback
llmgrader_work copy_grades units/one/problems           # keep them as the ones that count
llmgrader_work submit units/one/problems                # make the zip for Gradescope
```

An [agent](./claude.md) runs the same commands, on the same files, so you can change between the two whenever you like.

## An example

This is the question from [Do a Unit with an Agent](./claude.md#a-whole-unit). Run everything from the top of your work repo.
What the commands print is shortened here.
**1. Start the unit.** `units` shows what there is:

```
$ llmgrader_work units ../mycourse
Unit 1: Calculus Review
  ../mycourse/units/one/problems

$ llmgrader_work start ../mycourse/units/one/problems
  new       responses.xml
  new       warm-up.md
  new       derivative.md
  new       chain-rule.md
  questions questions.html
```

**2. Answer.** Open `questions.html` in your browser. The question *Derivative* goes in `derivative.md`:

```
Treat $y$ as a constant: $\partial z/\partial x = y^2$.
Treat $x$ as a constant: $\partial z/\partial y = 2y$.
```

**3. Have it graded.** It names the model, and asks before it spends anything:

```
$ llmgrader_work grade units/one/problems derivative
Derivative: 2 of 4 points

  The derivative in x is right. For the derivative in y, the constant factor x is
  missing: treat x as a number, and it stays in front.
```

**4. Improve it,** to `2xy`, and run the same command again: `Derivative: 4 of 4 points`.

**5. Keep the grade:**

```
$ llmgrader_work copy_grades units/one/problems derivative
  [ok]  Derivative: 4 of 4 points
```

**6. When all required questions are done,** make the file for Gradescope:

```
$ llmgrader_work submit units/one/problems
  [ok]  Derivative: 4 of 4
  [ok]  Chain rule: 4 of 4

For Gradescope: units/one/problems/grades_final/submission.zip
Nothing is handed in yet. Upload this file to the assignment on Gradescope.
```

The rest of this page explains each step.

## Start a unit

`start` makes the same folder in your work repo, with:

| File | What it is |
|---|---|
| `questions.html` | The questions. Open it in your browser, beside your editor |
| `derivative.md`, ... | An empty file for each typed answer |
| `responses.xml` | Which file, folder or link answers each question |
| A lab's files | Its starting files, and `RUBRIC.md` |

If the course changes, run `git pull` in the course repo, and the same command again. It adds what is new, and **never overwrites your work**.

## Write your answers

- **Write as you would on the page:** text, Markdown and math, such as `\(x^2\)` or `$x^2$`. A file can end in `.md`, `.txt` or `.tex`.
- **Add an image** by linking it: `![my sketch](sketch.png)`. It has to be a PNG, JPEG, GIF or WebP in this folder. An
  answer can have 5 images, each up to 3.5 MB.
- **If a question has parts,** answer all of them in the one file, and say which is which.

Most students never change `responses.xml`. This is what is in it:

```xml
<question qtag="Derivative">
  <response_file>derivative.md</response_file>
</question>
<question qtag="Project proposal">
  <link>https://github.com/you/project</link>
  <model>complex</model>
  <timeout>300</timeout>
</question>
```

- To use another file, change its name there.
- For a project, put the link to your repository in `<link>`. To say something with it, use a `<response_file>` that has the
  link in its text.
- `<model>` and `<timeout>` are optional. Without them, the course's own model is used.
- Write `&` as `&amp;`. **Never put a key or a token in this file.**

## Check, for free

```bash
llmgrader_work check units/one/problems
```

It says what is answered, what is missing, and what changed since its grade. For a lab with checks, it also
[runs them](./lab.md#step-4-check-it).

## Have it graded

```bash
llmgrader_work grade units/one/problems                  # everything that you have answered
llmgrader_work grade units/one/problems derivative       # one question, by its name or number
llmgrader_work grade units/one/problems derivative --part b
```

The feedback is printed, and all of it is in `grades/feedback.html` too. Anything that is not ready is left out, and you pay
nothing for it.

- **A grade can take a few minutes.** A line shows the time and what the grader is doing, such as "Checking
  rubric item 3 of 8".
- **You can stop with Ctrl+C.** The portal goes on, and the same command within an hour picks up that grade. You don't
  pay twice.
- **After a push to GitHub, wait about 5 minutes** before you have a project graded. GitHub can give the grader older
  files until then. The command warns you.
- **A project's repository has to be public,** and only OpenAI models can read one today.
- **For a lab from a private repository,** [make a token](./private.md#make-a-token), and set it as
  `LLMGRADER_GITHUB_TOKEN`. The command does not use a `GITHUB_TOKEN` that you may have for other things.

| Option | Meaning |
|---|---|
| `--dry-run` | Say what would be graded, with which model, and stop. Free |
| `--model` | `simple`, `standard` or `complex`, or a model's id |
| `--timeout` | Seconds that one grade may take. Without it, 120, or 300 for a project |
| `--part` | One part of the question that you name |
| `--regrade` | Grade again, and pay again, even if nothing changed |
| `--yes` | Don't ask before a paid grade |

## Keep the grades that count

You can have an answer graded as often as you like. **Each new grade replaces the last one,** so keep the one that you want:

```bash
llmgrader_work copy_grades units/one/problems              # every question that has a grade
llmgrader_work copy_grades units/one/problems derivative   # one question
```

| Folder | What is in it |
|---|---|
| `grades/` | The last grade of each question, with `feedback.html`. Git ignores it |
| `grades_final/` | The grades that count, with their own `feedback.html` and the zip |

A lower grade never replaces a higher one unless you say so.

If you use Git, **commit `grades_final/`, in a private repository.** It has your answers in it. If you work in the cloud, commit and push it
after each copy, since that computer is deleted later.

## Hand it in

**A grade is not a submission.** When you are done:

```bash
llmgrader_work submit units/one/problems
```

This is free. It lists your score on each question, says what is not graded or has changed since its grade, and writes
`grades_final/submission.zip`. **Upload that file to the assignment on [Gradescope](./dashboard.md#upload-the-file).** A required question without a grade counts as 0.
The command stops if you have a grade that you did not copy.

- **The portal signs each grade.** It refuses one that was changed, so don't edit the files in `grades_final/`.
- **Grades from the page and from your files don't mix.** Make the submission where you have all of them.

## Ask your AI agent

`start` adds a skill for agents such as Claude Code. Open yours in your work repo, and ask it to do any of this. See
[Do a Unit with an Agent](./claude.md).

## If something goes wrong

| What you see | What to do |
|---|---|
| `llmgrader_work` is not recognized, or not found | Run `python -m llmgrader_lab` in its place |
| `has no responses.xml` | Name the unit's own folder, and run `git pull` in the course repo. Your course may not support this for that unit |
| `This is the course repository` | Go to your work repo, and run the command again |
| `this is not valid XML` | Look at the line that it names in `responses.xml` |
| `OPENAI_API_KEY is not set` | Run `llmgrader_work set_key`. If you did set the variable, your agent may not get it, or VS Code needs a restart. A saved key works in both cases |
| `set_key` opens no window | Look behind your other windows. If there is none, open a terminal, and run `llmgrader_work set_key --terminal` |
| `have a grade that is not in grades_final` | Run `llmgrader_work copy_grades`, then `submit` again |
| `It took longer than 120 seconds` | Run it again with a larger `--timeout`, as it says |
| `cannot read a repository here yet` | Leave out the model, or choose an OpenAI model |
