---
title: What You Need
parent: Getting Started
nav_order: 1
has_children: false
---

# What You Need to Get Started

## To start

| | |
| --- | --- |
| **A coding agent** | Claude Code, with a paid Claude plan. See [which agents work](#which-agents-work) |
| **A laptop** | Any. Windows, macOS and Linux are all fine, and no GPU is needed |
| **Python 3.12 and git** | The agent installs LLM Grader with them. Nearby Python versions work too |
| **An API key** | To grade your own answers in the preview, and to run [grading tests](../buildcourse/gradetests.md). From [OpenAI](https://platform.openai.com/account/api-keys) or [Anthropic](https://platform.claude.com/), with billing turned on. A routine question costs a fraction of a cent |
| **Your homework and solutions** | As they are: PDF, LaTeX, Markdown or Word |

An API account is not the same as a ChatGPT or Claude subscription, which gives you no key.

**A GitHub account can wait** until you want a backup, share the course with a TA, or put it online. A free one is enough. You don't need an editor,
since the agent shows you what it writes.

## Install the agent

Pick one. They run the same agent with the same skills, and you can switch later.

- **The Claude desktop app** (recommended). Install it from [claude.ai/download](https://claude.ai/download), and sign in. Claude Code is its **Code**
  tab. Start a session, leave it set to **Local**, and pick its folder from the menu under the message box. The app can show the preview of your course
  beside the conversation.
- **A terminal.** Install Claude Code ([instructions](https://code.claude.com/docs)), and run `claude` in the folder.
- **VS Code,** with its Claude Code extension.
- **The cloud,** at [claude.ai/code](https://claude.ai/code), for a course that is already on GitHub.

You don't install LLM Grader yourself. The agent does that when it sets up your course.

## Local or Cloud: Where the Agent Works

| | **Local** (recommended) | **Cloud** |
| --- | --- | --- |
| What it is | The agent works in a folder on your laptop | It works on a copy of a GitHub repository |
| Try the course as a student | Yes, on your laptop | Not from there |
| Scanned exams | Yes | **Never**: student work stays on your machine |

Start local, unless you can't install anything. The cloud is handy later, for a rubric fix from another computer.

## Which Agents Work

- **Claude Code** is the one that the skills are written for and
  [tested with](https://github.com/sdrangan/llmgrader/tree/main/evaluation/skill_tests).
- **GitHub Copilot agent mode** in VS Code can follow this guide: give it the "Ask the agent" prompt, and point it at the page. Whether it loads the
  skills depends on your version. `llmgrader_agent_setup --target <dir>` installs them where it looks.
- **Other cloud agents** can work on course content, never on scanned exams.

## Later, for students

| What you want | What it takes |
| --- | --- |
| A portal that students can open | A [Render](https://render.com/) account with a paid instance, and a Google account for sign-in: [Putting It Online](../deploy/) |
| Labs, or answers in students' own files | A public repository for the class: [How Students Will Work](../students/) |
| Scores in Gradescope | An instructor account there: [Homework in Gradescope](../gradescope/) |

**You don't pay for students' grading.** Each student uses an API key of their own, and the portal does not keep it. You also don't
have to replace your LMS, or rewrite your assignments.

Next: [Start Your Course](./buildcourse.md).
