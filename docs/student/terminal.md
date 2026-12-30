---
title: Grading from the Terminal
parent: Student Guide
nav_order: 5.5
has_children: false
---

# Grading from the Terminal

You can have a [lab](./lab.md) or a [project](./projects.md) graded without opening the portal's
page. One command checks your work, sends it to the portal, waits, and prints the feedback:

```bash
pip install --upgrade llmgrader-lab
llmgrader_lab grade labs/kde
```

It is the same grader as on the page, and it costs the same. **The command asks before each paid
grade,** and doesn't grade work again that has not changed.

## Once: set your API key

The command reads your key from the environment, and never from an option or a file. Use the one
that you have: `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`. See [API Keys and Models](./openai.md) for
how to get one.

| | For this terminal | For good |
|---|---|---|
| Windows (PowerShell) | `$env:OPENAI_API_KEY = "..."` | **Settings → Edit environment variables for your account** |
| Mac, Linux | `export OPENAI_API_KEY="..."` | Add that line to `~/.zshrc` or `~/.bashrc` |

Restart VS Code after a change. Its terminals keep the keys that were set when it started.

The key goes to your course's portal with your own request, as it does from the page. The command
names the portal before it asks. It never prints or saves the key.

## A lab

```bash
llmgrader_lab grade labs/kde                       # all of it
llmgrader_lab grade labs/kde --part 1              # one part
llmgrader_lab grade labs/kde --feedback feedback.html
```

It first does what [`check --submit`](./lab.md#4-keep-a-run-and-push-it) does. If something is
missing, not pushed or out of date, it says so and stops, and you pay for nothing.

- **From GitHub:** commit and push first.
- **From your computer,** if the lab takes uploads: it sends only the files that the lab asks for. If
  your folder is on GitHub too, add `--upload`.
- **From a private repository,** if the lab allows one: [make a token](./private.md#make-a-token),
  and set it as `LLMGRADER_GITHUB_TOKEN`. The command does not use a `GITHUB_TOKEN` that you may
  have for other things. That one often opens all of your repositories.

## A project

Run it in your project's repository, with the address of the question on the portal:

```bash
llmgrader_lab grade --question https://PORTAL/c/COURSE/q/UNIT/QUESTION --feedback feedback.html
```

Your course's instructions may give you the address. To find it yourself, open the question on the
portal and copy its link. Nothing is uploaded: the command sends the link to your repository, and the
grader reads what it needs there. Add `--message "..."` to say something with it.

- The repository has to be public, and your work committed and pushed.
- **Wait about 5 minutes after a push.** GitHub can give the grader older files until then. The
  command warns you.
- Only OpenAI models can read a repository today.

## While it runs

A grade can take a few minutes. A line shows the time and what the grader is doing, such as
"Checking rubric item 3 of 8". If the course allows it, you also see Claude's thinking.

You can stop with Ctrl+C. The portal goes on, and **the same command within an hour picks up that
grade**. You don't pay twice.

## Hand it in

**A grade on the portal is not a submission.** For Gradescope, add `--create_submission`:

```bash
llmgrader_lab grade labs/kde --create_submission
```

This writes `submission.zip`, which you upload to the assignment on Gradescope. After a grade it is
free, as long as nothing changed. The zip has every grade that the command got for this unit, so you
can grade part 1 today and part 2 tomorrow. A part without a grade counts as 0, and the command asks
first.

**Some units also have questions that you answer on the portal's page.** The command has no grades for
those, so it refuses to make a zip. Submit such a unit from the [dashboard](./dashboard.md). Grades
from the page and from the terminal don't mix: make the zip where you have all of them.

## Ask your AI agent

`llmgrader_lab start` adds a skill to your repository for agents such as Claude Code. For a project,
run `llmgrader_lab agent_setup` there once. Then you can say:

> Submit this for grading and give me the feedback.

The agent checks your work, asks before it commits or pushes anything, grades once, and explains the
feedback. It doesn't change your work unless you ask. Your request is the yes to that one paid grade.

**Never paste an API key or a token into the chat.** Set it as above. The agent doesn't need to see it.

## All options

| Option | Meaning |
|---|---|
| `--part` | One part, by its number or name |
| `--feedback FILE` | Also write the feedback as a page, such as `feedback.html` |
| `--create_submission [FILE]` | Also write the zip for Gradescope. The name is `submission.zip` if you give none |
| `--dry-run` | Say what would be graded, with which model, and stop. Free |
| `--model` | `simple`, `standard` or `complex`, or a model's id. Without it, the question's own |
| `--timeout` | Seconds that one grade may take. Without it, 120, or 300 for a project |
| `--regrade` | Grade again, and pay again, even if nothing changed |
| `--upload` | Send the files of a lab that is also on GitHub |
| `--question`, `--message` | For a project |
| `--yes` | Don't ask before a paid grade |

Your grades are kept in the lab's folder, in `.llmgrader/`, which Git ignores. Delete it, and the next
run grades everything again.

## If something goes wrong

| What you see | What to do |
|---|---|
| `OPENAI_API_KEY is not set`, but you set it | Open a new terminal, or restart VS Code |
| `It took longer than 120 seconds` | Run it again with a larger `--timeout`, as it says |
| `does not say where the portal is` | Your instructor published the lab without its address. Submit it on the portal |
| `No zip can be made here` | Submit this unit from the [dashboard](./dashboard.md) |
| `cannot read a repository here yet` | Leave out `--model`, or choose an OpenAI model |
