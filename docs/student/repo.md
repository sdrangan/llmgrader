---
title: Set Up Your Repositories
parent: Student Guide
nav_order: 2
has_children: false
---

# Set Up Your Repositories

You do this once for a course. You work with **two repositories, side by side**:

- **The course repo** is your instructor's. It has the questions, the starting files of labs, and other material.
- **Your work repo** is yours, and private. It has your answers, your labs and your grades.

```
courses/
  mycourse/            the course repo. Read it, don't change it
  mycourse-work/       your work repo, private: answers, labs, grades
```

Two are more trouble than one, and there is a reason: the course repo changes during the term. You can update it at any time, and it
never collides with your work.

| Step | With an agent | By hand |
|---|---|---|
| 1. Make your work repo | You | You |
| 2. Get both repos on your computer | You clone yours, and the agent clones the course's | You |
| 3. Install the tool | The agent | You |
| 4. Save your API key | You type it, in a window that the agent opens | You |

**In the cloud,** you do step 1, and save your key in the settings of your cloud environment. There is nothing to install. See [In the
cloud](./claude.md#in-the-cloud).

## 1. Make your work repo

You need a free account on [GitHub](https://github.com/).

**If your course has a template,** your instructor gives you its address:

1. Open the template on GitHub, and select **Use this template → Create a new repository**.
2. Name it after your course, such as `mycourse-work`.
3. Choose **Private**, and create it.

**If it has none,** select **+ → New repository** on GitHub, choose **Private**, and turn on **Add README**.

{: .warning }
**Keep it private, and don't fork.** Your answers and grades will be in it, and your classmates could read a public one. A fork of a public
repository can't be made private.

**Without GitHub:** on your own computer, a plain folder works too, for typed answers and for labs that take a folder. Download the template with
**Code → Download ZIP**, or make an empty folder. You then have no backup, unless you make one.

## 2. Get both repos on your computer

You need [Git](https://git-scm.com/). In a terminal, make a folder for your courses, and clone the two into it:

```bash
mkdir courses
cd courses
git clone https://github.com/<instructor>/mycourse.git
git clone https://github.com/<your-username>/mycourse-work.git
```

**With an agent, clone only your work repo.** Open that folder in the agent, and say "I would like to start the unit 1 problems". It does the rest, and
asks you for the key when it is needed. Go on with [Do a Unit with an Agent](./claude.md).

## 3. Install the tool

You need [Python](https://www.python.org/downloads/) 3.10 or later. Your course may have its own set-up page, with other packages to install. The tool is:

```bash
pip install --upgrade llmgrader-lab
```

See if it works:

```bash
llmgrader_work --version
```

## 4. Save your API key

[Get a key](./openai.md) from OpenAI or Anthropic. Then run:

```bash
llmgrader_work set_key
```

Paste the key, and press Enter. Nothing is shown while you do. The key is saved in the folder `.llmgrader` in your home folder, outside your
repositories, and is there the next time. Run the command again to save another key, or with `--remove` to delete it.

**Never put a key in a file of your repository, or in a chat.**

<details markdown="1">
<summary>Use an environment variable instead</summary>

Set `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`. A key that you saved with `set_key` comes first.

| | For this terminal | For good |
|---|---|---|
| Windows (PowerShell) | `$env:OPENAI_API_KEY = "..."` | **Settings → Edit environment variables for your account** |
| Mac, Linux | `export OPENAI_API_KEY="..."` | Add that line to `~/.zshrc` or `~/.bashrc` |

Restart VS Code after you change a variable. Its terminals keep the ones from when it started. Claude Code also reads
`ANTHROPIC_API_KEY`, and can charge your chats to it. A key saved with `set_key` is used only for grading.

</details>

## During the term

- **Get new course material** with `git pull` in the course repo.
- **Save your work** by committing and pushing your work repo, now and then.

Next: [do a unit with an agent](./claude.md), or [by hand](./local.md).
