---
title: Answering in Your Own Editor
parent: Student Guide
nav_order: 3.2
has_children: false
---

# Answering in Your Own Editor

You don't have to type your answers on the portal's page. If your course supports it, you can write them in
files on your own computer, in any editor, and have them graded from there. It works for typed questions,
[labs](./lab.md) and [projects](./projects.md):

```bash
llmgrader_work start ../mycourse/units/one/problems     # make your folder
# write your answers
llmgrader_work grade units/one/problems                 # get your grades and feedback
llmgrader_work copy_grades units/one/problems           # keep them as the ones that count
llmgrader_work submit units/one/problems                # make the zip for Gradescope
```

It is the same grader as on the page, and it costs the same. **The command asks before each paid grade,** and
doesn't grade an answer again that has not changed.

## Once: install it and set your API key

You need Python 3.10 or later, and a copy of your course's repository. Your course may have installed the tool
already:

```bash
pip install --upgrade llmgrader-lab
```

You need a key from OpenAI or Anthropic. See [API Keys and Models](./openai.md) for how to get one. Then save it, once for
this computer:

```bash
llmgrader_work set_key
```

Paste the key, and press Enter. Nothing is shown while you type. The key is saved in the folder `.llmgrader` in your home folder, outside
your repositories, and it is there in every later session. To save another key, run the command again.
`llmgrader_work set_key --remove` deletes it.

**Or use an environment variable,** `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`. A saved key comes first.

| | For this terminal | For good |
|---|---|---|
| Windows (PowerShell) | `$env:OPENAI_API_KEY = "..."` | **Settings → Edit environment variables for your account** |
| Mac, Linux | `export OPENAI_API_KEY="..."` | Add that line to `~/.zshrc` or `~/.bashrc` |

Restart VS Code after you change a variable. Its terminals keep the ones that were set when it started. Claude Code also reads
`ANTHROPIC_API_KEY`, and can charge your chats to it. A key saved with `set_key` is used only for grading.

The key goes to your course's portal with your own request, as it does from the page. The command names the
portal before it asks. It never prints the key, or puts it in your work folder.

## Start a unit

Make a folder for your work beside the course's repository, and run `start` in it:

```
courses/
  mycourse/            the course repository: read it, don't change it
  mycourse-work/       yours
```

```bash
cd mycourse-work
llmgrader_work units ../mycourse                      # the units, and where each one is
llmgrader_work start ../mycourse/units/one/problems
```

This makes `units/one/problems` with:

| File | What it is |
|---|---|
| `questions.html` | The questions. Open it in your browser, beside your editor |
| `derivative.md`, ... | An empty file for each typed answer |
| `responses.xml` | Which file, folder or link answers each question |
| A lab's files | Its starting files, and `RUBRIC.md` |

Run the same command again if the course changes. It adds what is new, and **never overwrites your work**.

{: .warning }
**Don't put your answers in a public repository.** Your classmates could read them there. You need no Git for
typed answers. If you use GitHub, make the repository private. The tool warns you if it is public.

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
[runs them](./lab.md#3-check-your-code).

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
`grades_final/submission.zip`. **Upload that file to the assignment on Gradescope.** A required question without a grade counts as 0.
The command stops if you have a grade that you did not copy.

- **The portal signs each grade.** It refuses one that was changed, so don't edit the files in `grades_final/`.
- **Grades from the page and from your files don't mix.** Make the submission where you have all of them.

## Ask your AI agent

`start` adds a skill for agents such as Claude Code. Open yours in your work folder, and say things like:

> I would like to start the unit 1 problems.

> I am stuck on the derivative question. How do I start?

> Grade this and give me the feedback.

It helps you with the work, sets up `responses.xml`, and explains the feedback. It asks before it commits or pushes
anything, and grades once for each time that you ask. **Follow your course's rules on using AI.**

[Doing a Unit with Claude](./claude.md) goes through a whole unit, on your computer or in the cloud.

**Never paste an API key or a token into the chat.** Ask the agent to run `set_key`: it opens a window where you paste the key, and
the agent doesn't see it.

## If something goes wrong

| What you see | What to do |
|---|---|
| `llmgrader_work` is not recognized, or not found | Run `python -m llmgrader_lab` in its place |
| `has no responses.xml` | Name the unit's own folder, and run `git pull` in the course repository. Your course may not support this for that unit |
| `This is the course repository` | Go to your own folder, and run the command again |
| `this is not valid XML` | Look at the line that it names in `responses.xml` |
| `OPENAI_API_KEY is not set` | Run `llmgrader_work set_key`. If you did set the variable, open a new terminal, or restart VS Code |
| `set_key` opens no window | Open a terminal, and run the command that it prints |
| `have a grade that is not in grades_final` | Run `llmgrader_work copy_grades`, then `submit` again |
| `It took longer than 120 seconds` | Run it again with a larger `--timeout`, as it says |
| `cannot read a repository here yet` | Leave out the model, or choose an OpenAI model |
