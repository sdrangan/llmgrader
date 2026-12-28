---
title: What You Need
parent: Getting Started
nav_order: 1
has_children: false
---

# What You Need to Get Started

LLM Grader is deliberately lightweight.  Before you start, it is worth knowing
how little you actually need -- and, just as important, what you do *not* need.

## Local or Cloud: Where the Agent Works

You build a course by asking a coding agent for it (see
[Set Up the Agent](./agent.md)). The first choice is where that agent runs.

| | **Local** (recommended) | **Cloud** |
| --- | --- | --- |
| What it is | The Claude desktop app, or `claude` in a terminal, working in a folder on your laptop | [claude.ai/code](https://claude.ai/code), working on a copy of a GitHub repository in a sandbox |
| On your laptop | Python and git; the agent installs LLM Grader | Nothing but a browser |
| Your course | A folder on your laptop, a git repository from the start; GitHub when you choose | Must be a GitHub repository first |
| Try it as a student | Yes: the portal runs on your laptop, and the desktop app can show it beside the conversation | Not from the sandbox: preview on a laptop, or on a portal |
| Scanned exams | Yes | **Never**: student work stays on your machine |

Start local unless you can't install anything. The cloud is handy later for
work on a course that is already on GitHub -- a rubric fix from another
computer, say -- since the skills and permissions travel with the repository.

## To Start Authoring

- **An AI coding agent.**  The guide assumes one: you describe the course and
  the agent writes it.  LLM Grader ships [skills](./agent.md#llm-graders-skills)
  that turn the homework and solutions you already have into questions and
  rubrics, validate them and build the package, and stop for your review at
  each step that matters.  See [which agents work](#which-agents-work) below.
  Without an agent, you write the XML yourself: see
  [Writing a Course by Hand](../buildcourse/byhand.md).
- **A laptop -- any laptop.**  You do *not* need a server, a GPU, or a powerful
  machine.  Windows, macOS, and Linux are all fine.  All of the heavy lifting is
  done by the model provider's API, not by your computer.
- **Python 3.12** (or a nearby compatible version) and **git**, for local work.
  The agent installs LLM Grader with them; see [Your Workspace](./workspace.md).
- **An OpenAI API account and key**, to grade your own answers in the preview.
  Grading calls go to the [OpenAI API platform](https://platform.openai.com/),
  so you need an account with billing enabled and an
  [API key](https://platform.openai.com/account/api-keys) to try your questions
  and run the [grading tests](../buildcourse/gradetests.md) while you build the
  course.  This is a developer account on `platform.openai.com` -- a ChatGPT
  subscription is a different thing and does not give you API access.  Costs are
  small -- on the order of a few tenths of a cent per graded question.
- **A GitHub account**, when you want the course backed up, shared with a TA
  or deployed.  It lives in a private repository of your own.  A free
  personal account is enough, and for local work it can wait.

You don't need an editor. You review what the agent writes in its
conversation and in the previews it builds. If you like having the files
open, any editor works; the Claude Code extension for
[VS Code](https://code.visualstudio.com/) runs the same agent there.

## Which Agents Work

- **Claude Code** (recommended), with a paid Claude plan: the Claude desktop
  app, the `claude` command in a terminal, the VS Code extension, or
  claude.ai/code in the cloud. All four run the same agent with the same
  skills. The skills are written for it, and the
  [blind tests](https://github.com/sdrangan/llmgrader/tree/main/evaluation/skill_tests)
  run against it.  See [Set Up the Agent](./agent.md).
- **GitHub Copilot agent mode** in VS Code can follow the task pages: give it
  the "Ask the agent" prompt and point it at the page.  Whether it loads LLM
  Grader's skills depends on your Copilot version, so check where it reads
  `SKILL.md` skills; `llmgrader_agent_setup --target <dir>` installs them
  there.
- **Other cloud agents** work on a copy of a GitHub repository, like
  claude.ai/code. They see the skills committed in the course repository and
  are fine for course content, never for scanned exams.

## When You Are Ready to Deploy

None of these are needed while you are authoring and testing on your own machine.

- **A [Render](https://render.com/) account.**  Render builds and hosts the app
  from a small portal repo you create from our template, which pins an
  LLM Grader release, with a persistent disk for course packages and
  submissions.  You create the account by linking it to GitHub.  See
  [Deploying on Render](../deploy/render.md).
- **A Google Cloud project with OAuth 2.0 credentials.**  Sign-in and admin
  access use Google OAuth.  A normal Google account is enough to create the
  project and the client ID/secret -- you do not need a separate account.  See
  [Setting up Google OAuth](../setup/oauth.md).
- **A Gradescope instructor account**, if you want student submissions to flow
  into Gradescope for the record grade.  See
  [Homework in Gradescope](../gradescope/).
- **Submission signing keys**, only if you want the Gradescope autograder to
  reject hand-edited submission files.  These are generated by a script, not
  bought or registered.  See [Submission Signing Keys](../setup/gskeys.md).

## What You Do *Not* Need

- **A server of your own.**  You can run the whole grader on your laptop while
  you author, and Render handles hosting when students need it.
- **API keys for your students.**  Each student supplies their own OpenAI or Claude key in
  the portal.  Keys stay in the student's browser and are never stored on the
  server, so you are not paying for -- or holding -- anyone else's credentials.
- **To replace your existing LMS or Gradescope setup.**  LLM Grader gives
  students an immediate *try -> grade -> improve* loop; the grade of record still
  flows through Gradescope and your LMS.
- **To rewrite your assignments.**  The authoring workflow starts from the
  homework and solutions you already have.

## Next Step

Once you have an agent, Python and git, and an OpenAI key,
[set up the agent](./agent.md).
