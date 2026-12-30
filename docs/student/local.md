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

The tool reads your key from the environment, and never from an option or a file. Use the one that you have:
`OPENAI_API_KEY` or `ANTHROPIC_API_KEY`. See [API Keys and Models](./openai.md) for how to get one.

| | For this terminal | For good |
|---|---|---|
| Windows (PowerShell) | `$env:OPENAI_API_KEY = "..."` | **Settings → Edit environment variables for your account** |
| Mac, Linux | `export OPENAI_API_KEY="..."` | Add that line to `~/.zshrc` or `~/.bashrc` |

Restart VS Code after a change. Its terminals keep the keys that were set when it started.

The key goes to your course's portal with your own request, as it does from the page. The command names the
portal before it asks. It never prints or saves the key.

## Start a unit

Make a folder for your work beside the course's repository, and run `start` in it:

```
courses/
  mycourse/            the course repository: read it, don't change it
  mycourse-work/       yours
```

```bash
cd mycourse-work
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

The feedback is printed, and all of it is in `feedback.html` too. Anything that is not ready is left out, and you pay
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

## Hand it in

**A grade is not a submission.** When you are done:

```bash
llmgrader_work submit units/one/problems
```

This is free. It lists your score on each question, says what is not graded or has changed since its grade, and writes
`submission.zip`. **Upload that file to the assignment on Gradescope.** A required question without a grade counts as 0.

- **The portal signs each grade.** It refuses one that was changed, so don't edit the files in `.llmgrader/`, where your grades
  are kept.
- **Grades from the page and from your files don't mix.** Make the submission where you have all of them.

## Ask your AI agent

`start` adds a skill for agents such as Claude Code. Open yours in your work folder, and say things like:

> I am stuck on the derivative question. How do I start?

> Grade this and give me the feedback.

It helps you with the work, sets up `responses.xml`, and explains the feedback. It asks before it commits or pushes
anything, and grades once for each time that you ask. **Follow your course's rules on using AI.**

**Never paste an API key or a token into the chat.** Set it as above. The agent doesn't need to see it.

## If something goes wrong

| What you see | What to do |
|---|---|
| `llmgrader_work` is not recognized, or not found | Run `python -m llmgrader_lab` in its place |
| `has no responses.xml` | Name the unit's own folder, and run `git pull` in the course repository. Your course may not support this for that unit |
| `This is the course repository` | Go to your own folder, and run the command again |
| `this is not valid XML` | Look at the line that it names in `responses.xml` |
| `OPENAI_API_KEY is not set`, but you set it | Open a new terminal, or restart VS Code |
| `It took longer than 120 seconds` | Run it again with a larger `--timeout`, as it says |
| `cannot read a repository here yet` | Leave out the model, or choose an OpenAI model |
