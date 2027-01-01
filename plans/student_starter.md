# Plan: do a whole unit from Claude, starting from a starter repository

**Status: built (2026-12-30), in `llmgrader-lab` 0.7.0 and 0.8.0. Still to do: make the public `introwireless-work-template`, the class's set-up pages, and the checks by hand below.** It builds on `local_answers.md` (`llmgrader_work`, 0.6.0). Sundeep's
idea: a student opens Claude in their own `introwireless-work`, says "I would like to start the unit 1 problems", and goes from
there to a graded submission without leaving Claude.

## Where it works

| Where | Official grading | What it needs |
|---|---|---|
| Claude Code on a repository, on the student's computer | yes | The starter |
| Claude Code on a plain folder | yes. Typed answers need no Git | The starter, downloaded as a zip |
| Claude Code in the cloud | yes | The starter, a key the session cannot read, and grades that are committed |
| Claude chat | no. Tutoring and practice estimates, by the course connector | Nothing new |

Chat stays as it is. We found no documented way for a student to keep a key or files there, and grading through the
connector was decided against in `mcp_grading.md`.

Tried on 2026-12-30, from a cloud session against the live portal: `start`, `check` and `grade --dry-run` work once the
portal's address is allowed. **Not tried: a real grade, `submit`, and a plain folder.**

## 1. The starter repository

A public repository, `introwireless-work-template`, that each student copies into a private one, `introwireless-work`. **It is never forked.** A fork of a
public repository cannot be made private, and it stays linked to ours.

| How a student copies it | Result |
|---|---|
| **Use this template → Create a new repository → Private**, on GitHub | Their own private repository, with no link to ours. Needs no terminal, so it suits the cloud too |
| Clone it, and push it to an empty private repository of their own | The same, with our commits in its history |
| **Code → Download ZIP** | A plain folder |

The guide shows the first. The second, for students who prefer a terminal:

```bash
git clone https://github.com/sdrangan/introwireless-work-template.git introwireless-work
cd introwireless-work
git remote set-url origin https://github.com/<your-username>/introwireless-work.git
git push -u origin main
```

### What is in it

| File | What it is for |
|---|---|
| `CLAUDE.md` | A few lines: which course this is, where its repository and portal are, and to use the skill |
| `.claude/skills/llmgrader-work/` | The skill, so that the first message works. Today it arrives only with the first `start` |
| `.claude/settings.json` | Allows the free commands without asking, and denies reading the saved keys |
| `.mcp.json` | The course connector: slides, rubrics and practice estimates |
| `README.md`, `.gitignore` | For the student |

**A student's copy never gets our later changes,** so whatever can change stays out of it. Questions come from the course
repository and the portal, and `start` already updates the skill. `CLAUDE.md` stays short for the same reason.

`llmgrader_publish_starter`, run in the private solutions repository, writes these files into a clone of the starter from
`llmgrader_config.xml`. `--check` says if it is out of date. Any course can then have one.

### The first message

"I would like to start the unit 1 problems." The skill has Claude:

1. Install `llmgrader-lab`, if the command is not there.
2. Clone the course's public repository beside the student's, or update it.
3. Find the unit with `llmgrader_work units`, which reads the name in each `responses.xml` ("Unit 1: Free Space Propagation" is in
   `units/free-space/problems`), and run `start`.
4. Say which questions are required, and offer the first.

**"Before we grade, what is your view?"** gets its own section in the skill. Claude uses `get_grading_prompt` and `score_grade`
if the connector is there, and calls the result a practice estimate. It is free, apart from the student's Claude plan.

## 2. Grades: the last one, and the one that counts

Today a new grade replaces the last one, in `.llmgrader/` and in `feedback.html`. A student who tries again and does worse has
lost the better grade, and it was paid for. In the cloud both are lost with the machine, since Git ignores them.

So a unit gets two folders, as a lab has `results/` and `results_final/`:

```
units/free-space/problems/
  responses.xml
  questions.html
  power-in-a-beam.md
  grades/               the last grade of each question. Written by `grade`
    .gitignore          ignores this folder
    feedback.html
    grades.json         signed by the portal
  grades_final/         the grades to hand in. Only `copy_grades` and `submit` write here
    feedback.html
    grades.json
    submission.zip      written by `submit`
```

`grades_final/` is beside `grades/` and not in it, since Git ignores everything in there.

| Command | What changes |
|---|---|
| `grade` | Writes only to `grades/` |
| `copy_grades [folder] [question ...]` | New, and free. Copies the last grade of each question named, or of all, with the files that were graded |
| `submit` | Makes the zip from `grades_final/` only |

- **`copy_grades` asks before it replaces a final grade with a lower one.**
- **`submit` stops if a required question has a grade that was never copied,** and names it. Otherwise it would silently
  count as 0. `--yes` goes on without it.
- **The skill offers to copy after each grade, and in a cloud session to commit and push too.** It says why: the machine is temporary.
- **`grades_final/` has the student's answers and feedback,** so the warning about public repositories covers it, for labs as well.
- **Git keeps `grades_final/` byte for byte,** with a `.gitignore` and a `.gitattributes` of its own. An older unit's `.gitignore` names the zip,
  and Windows would change line endings.
- **A final grade is not paid for again** in a new clone, where `grades/` is empty.
- `.llmgrader/` goes away. Its copy of the unit moves to `grades/`, and the first run moves grades that are there.
- The signature does not change, so an edited final grade is still refused.

## 3. Keys

### On the student's computer: `llmgrader_work set_key`

The student types the key once, hidden, in a window of their own, and it is there in every later session. Claude starts the
command and never sees the key.

- An agent's shell has no keyboard, so the command opens a small window (tkinter), or a terminal window if Python has no tkinter. Where it
  can open neither, it prints the one line for the student to run.
- GitHub Copilot takes the key variables out of its agent's shell. On Windows the window offers the key that is set there, and nothing uses it unless
  the student presses the button.
- It is saved in `~/.llmgrader/`, outside every repository, in a file that only the student's account can read.
- A saved key is used before an environment variable, and `grade` says which one it uses.
- `set_key --remove` deletes it.

**Why a file and not a user environment variable,** which survives in the same way:

| | Environment variable | File |
|---|---|---|
| VS Code that is already open | Keeps the old key until a restart. It has cost us a run of failed grades | Sees the new one at once |
| `ANTHROPIC_API_KEY` | Claude Code reads it too, and can bill the student's own chats to it | Only our tool reads it |
| Windows, Mac and Linux | Three different ways | One |

Either is plain text that the student's own programs can read. **This changes a rule in the guide, that the tool reads keys from the
environment only.** The variables go on working.

### In the cloud: the portal takes the key from a header

Claude's cloud can keep a key outside the session and add it to requests for one site, as a **network secret**. It can only add a
header, and our key goes in the body of the request. So the portal also takes `X-LLMGrader-OpenAI-Key` and
`X-LLMGrader-Anthropic-Key` when it starts a grade.

- The student saves the key once, on a form that Claude opens, for the portal's host. That also allows the host, which is
  otherwise blocked.
- The secret is for the portal's host and not for OpenAI's or Anthropic's, since the portal is what calls them.
- The tool cannot see a key that is added later. So `/api/models` answers which of the two headers came with the request,
  as yes or no. `grade` then picks the right company and does not say that a key is missing.
- A key in the body wins. The portal never logs, stores or repeats a header's key, as with the body's.
- **The key is in the student's own environment.** One that is shared with others would share the key, and the skill says so.

## Decisions

| | Question | Recommended |
|---|---|---|
| 1 | A starter that is copied, and not forked | **Agreed** |
| 2 | `grades/` and `grades_final/` | **Agreed**, side by side |
| 3 | Which copy does the guide show first? | "Use this template": one step, and the same result as a clone and a push |
| 4 | Where `set_key` saves a key | A file in the home folder. **Built so** |
| 5 | May a lower grade replace a final one? | Yes, after asking. **Built so** |

## Steps

| | What | Ships alone? |
|---|---|---|
| 1 | Tool 0.7.0: the two folders, `copy_grades`, `submit` from the final grades, `set_key` | yes |
| 2 | Portal: keys from headers, and `/api/models` saying which came | yes |
| 3 | The skill: first message and cloud set-up. The practice view, `set_key`, and copying and committing grades came with step 1 | with 4 |
| 4 | `llmgrader_publish_starter`, then the public `introwireless-work-template`, and the class's set-up pages | after 1 to 3 |

## Tests

Free, with a fake model behind the real portal:

- A second grade leaves `grades_final/` byte for byte the same.
- `submit` stops on a grade that was not copied, and uses the final one when the last one differs.
- A new clone of the student's repository, without `grades/`, makes the same zip.
- Grades in an old `.llmgrader/` are moved, and not paid for again.
- `git status` never lists `grades/`, and always lists a new final grade.
- No key is in any output, log, saved grade, zip or error, from the file or from a header.
- A header's key is used only without one in the body, and only for its own company.
- The starter has no solution, note or rubric.

By hand, before students use it:

- One paid grade and a `submit` of the starter's first unit, on a computer, in a plain folder and in the cloud.
- `set_key` started by Claude on Windows and on a Mac.
- In the cloud: whether the form's key reaches the portal, and whether `.mcp.json` connects.
- A blind run of the skill, from "I would like to start the unit 1 problems" to the zip.
