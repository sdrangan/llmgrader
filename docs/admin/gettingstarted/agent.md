---
title: Set Up the Agent
parent: Getting Started
nav_order: 2
has_children: false
---

# Set Up the Agent

Everything in this guide is done through a coding agent. You say what you
want in plain words -- "set up a robotics course", "write unit 1 from
hw1.pdf", "build the package" -- and the agent runs LLM Grader's commands,
reads what they report, fixes what they flag and runs them again. You make
the decisions. This page sets the agent up once; which agents work is in
[What You Need](./requirements.md#which-agents-work).

## Install Claude Code

You need a paid Claude plan. Pick one way to run it; all of them use the same
skills and settings, and you can switch later.

- **The Claude desktop app** (recommended). Install it from
  [claude.ai/download](https://claude.ai/download) and sign in. Claude Code
  is its **Code** tab. Start a new session, and pick the folder it works in
  from the menu under the message box; leave it set to **Local**. The app
  shows the agent's work beside the conversation, and can open the local
  preview of your course there.
- **A terminal.** Install Claude Code
  ([instructions](https://code.claude.com/docs)), then run `claude` in the
  folder you want it to work in.
- **The cloud**, at [claude.ai/code](https://claude.ai/code), on a course
  that is already a GitHub repository. Nothing to install; see
  [Local or Cloud](./requirements.md#local-or-cloud-where-the-agent-works)
  for what it can't do.
- **VS Code**, if you already use it: its Claude Code extension runs the
  same agent beside your files.

You don't install LLM Grader or its skills yourself: the agent does that when
it sets up your course ([Your Workspace](./workspace.md) says what it
creates, and how to do it by hand).

You can follow a session from your phone: a cloud session in the Claude
mobile app, and a desktop app session once you turn on its **Remote
Control**. A local session still runs on your laptop, so it pauses while the
laptop sleeps.

## What the agent does, and what you do

LLM Grader ships **skills**: written procedures an agent loads when you ask
for a task they cover. "Write unit 3 from hw3.pdf" loads the
course-authoring skill; "parse the exams in this export" loads the
scanned-exam skill. A skill tells the agent which commands to run, in what
order, how to check each result, and where to stop.

The agent handles the mechanics. You make the judgments, and the skills are
written around that split. Each one has **stops**, points where the agent
reports and waits for you:

- **Before anything that costs money.** It runs the free `--dry-run` first,
  shows you the number of model calls and the estimated cost, and waits for
  you to agree.
- **Before anything that reaches students.** Uploading or
  [releasing](../buildcourse/release.md) a package, releasing feedback.
- **Before anything on your accounts.** Creating a GitHub repository, a
  Render service.
- **At every decision that is yours.** The course's permanent id, what a
  question is worth, whether a rubric awards the right answers, whether a
  grade is fair. The agent prepares the evidence and may recommend
  something; a rubric change is shown to you as a diff and applied only when
  you say so.

Every task page in this guide has what to **ask the agent** and lists **where
it stops for you**, and still gives the commands, for when you want to run one
yourself. Skills cover authoring, building the package, testing rubrics and
scanned exams. For
the other tasks the agent works from the page itself: if it doesn't find its
way, give it the page's address. It then has only the page to tell it where to
stop, so read what it proposes before you say yes.

**Keep keys and secrets out of the conversation.** Set them in your own
terminal or type them into the dashboard that needs them.

## LLM Grader's skills

| Skill | For | Guide |
| --- | --- | --- |
| `llmgrader-course-authoring` | Starting a course; writing units from your homework; writing and revising questions, rubrics and the course config; checking and building the package | [Start Your Course](./buildcourse.md), [Adding and Revising Units](../buildcourse/agent.md) |
| `llmgrader-grading-tests` | Writing grading tests; running them and fixing what they find; having a model answer a unit blind; a test submission for the autograder | [Testing Your Grading](../buildcourse/gradetests.md), [Testing with AI Answers](../buildcourse/aitest.md), [Testing the Autograder](../gradescope/submissiontest.md) |
| `llmgrader-scanned-exams` | Parsing, grading and returning a scanned paper exam | [Grading Scanned Exams](../gsexams/index.md) |

The authoring skill covers everything from an empty folder to the built
package, and stops before any paid grading. The grading-tests skill takes over
there: it finds out how a rubric really grades, and shows you the size of each
paid run before making it. The scanned-exam skill covers every step after
printing: parsing the export, grading with rubric tuning, and release.

### Where they live

The skills are copied into each course repository's `.claude/skills/` by
`llmgrader_agent_setup --init`, which the agent runs when it sets the course
up, and are **committed with the course**. That way a TA who clones the
course gets the same skills, a cloud session working on the repository sees
them, and they stay matched to the course until you choose to update. Your
other projects never see them.

```
llmgrader_agent_setup --list     # what ships and what is installed; changes nothing
llmgrader_agent_setup            # install or update
llmgrader_agent_setup --init     # the same, plus .gitignore and permissions (a new course)
```

Open sessions pick up newly installed skills. If one doesn't appear, run
`/reload-skills` in the agent. `--target <dir>` installs into another skills
directory, for an agent other than Claude Code.

### Updating them

The skills describe the commands of the LLM Grader you have installed. After
`git pull` in your `llmgrader` folder, run `llmgrader_agent_setup` again in
the course repository -- or ask the agent to "update the LLM Grader skills".
It updates the skills that changed, adds new ones, removes retired ones, and
leaves any other skills in the directory alone. Review the diff before
committing it: it shows exactly what changed in how the agent will work.

### Don't edit the installed copy

The installed skills are a generated copy. `llmgrader_agent_setup` records
what it installed, and refuses to overwrite a skill that has been edited
since, or a directory of the same name that it did not install. It names the
files and changes nothing; `--force` replaces them anyway. If a skill does
something wrong, that's a bug in LLM Grader: report it there, since a local
fix would be lost at the next install.

### Your course's own instructions

The skills are generic: they know how to run the tools, not how your course
does things. Put the course's particulars in its own `CLAUDE.md` at the course
root -- where your homework PDFs are, how you number questions, which exam
file is this term's, your rubric habits. The agent offers to write it when it
sets the course up, and later sessions read it. A course can also have skills
of its own in `.claude/skills/`; the installer leaves them alone.

## Permissions: fewer prompts for the free commands

The agent asks before running a command it hasn't been allowed to run.
`llmgrader_agent_setup --init` pre-allows the commands that are free and only
read, report or write previews, so you're asked only about the ones that cost
money or change something. It adds these rules to the course repository's
`.claude/settings.json`, keeping any you already have there. Committed beside
the skills, they apply to anyone working on the course:

```json
{
  "permissions": {
    "allow": [
      "Bash(llmgrader_validate *)",
      "Bash(llmgrader_validate)",
      "Bash(llmgrader_test check *)",
      "Bash(llmgrader_test run * --dry-run)",
      "Bash(llmgrader_answer * --dry-run)",
      "Bash(llmgrader_agent_setup --list)",
      "Bash(llmgrader_publish_lab * --dry-run)",
      "Bash(llmgrader_publish_lab * --check)",
      "Bash(llmgrader_publish_starter * --dry-run)",
      "Bash(llmgrader_publish_starter * --check)",
      "Bash(create_qfile *)",
      "Bash(llmgrader_exam status *)",
      "Bash(llmgrader_exam review *)",
      "Bash(llmgrader_exam card *)",
      "Bash(llmgrader_exam tally *)",
      "Bash(llmgrader_exam split * --dry-run)",
      "Bash(llmgrader_exam grade * --dry-run)",
      "PowerShell(llmgrader_validate *)",
      "PowerShell(llmgrader_validate)",
      "PowerShell(llmgrader_test check *)",
      "PowerShell(llmgrader_test run * --dry-run)",
      "PowerShell(llmgrader_answer * --dry-run)",
      "PowerShell(llmgrader_agent_setup --list)",
      "PowerShell(llmgrader_publish_lab * --dry-run)",
      "PowerShell(llmgrader_publish_lab * --check)",
      "PowerShell(llmgrader_publish_starter * --dry-run)",
      "PowerShell(llmgrader_publish_starter * --check)",
      "PowerShell(create_qfile *)",
      "PowerShell(llmgrader_exam status *)",
      "PowerShell(llmgrader_exam review *)",
      "PowerShell(llmgrader_exam card *)",
      "PowerShell(llmgrader_exam tally *)",
      "PowerShell(llmgrader_exam split * --dry-run)",
      "PowerShell(llmgrader_exam grade * --dry-run)"
    ]
  }
}
```

On Windows the agent runs commands through either Bash or PowerShell, and a
rule for one does not cover the other, hence both. A `--dry-run` rule matches
only when `--dry-run` is the last thing on the line, and the skills write it
there.

The commands that cost money (`grade`, `split`, `llmgrader_test run` and
`llmgrader_answer` without `--dry-run`) are deliberately left off, and so is
`create_soln_pkg`, which replaces the built package. Keep them off if you edit
the list. The skills stop before them anyway, but the permission prompt is a
second, independent check.

## Student work stays on your machine

Grading scanned exams works on students' papers. For those tasks, use an
agent that runs **on your computer** -- the desktop app in a **Local**
session, a terminal, or VS Code -- never a cloud agent, which would need the
scans uploaded to it. The skill
tells the agent never to open a student's page images or the private roster;
you look at the pages yourself, in the review pages the tools write. See
[Privacy](../gsexams/index.md#privacy).

Next: [Your Workspace](./workspace.md).
