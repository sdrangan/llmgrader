---
title: Doing a Unit with Claude
parent: Student Guide
nav_order: 3.9
has_children: false
---

# Doing a Unit with Claude

If your course has a **starter repository**, you can do a whole unit by talking to Claude Code: start it, write your answers, have
them graded by the course portal, and make the file for Gradescope. Your answers and grades are ordinary files that you keep.

| Where | Official grades | What you need |
|---|---|---|
| Claude Code on your computer, in a repository or in a plain folder | Yes | Python 3.10 or later, and your own API key |
| [Claude Code in the cloud](#in-the-cloud) | Yes | A GitHub account, and your own API key |
| A Claude chat | No, only help and practice estimates | The [course connector](./mcp.md) |

**Follow your course's rules on using AI.**

## Once: make your own copy

Your course's website has the address of the starter.

1. Open it on GitHub, and select **Use this template → Create a new repository**.
2. Choose **Private**, and create it. Your answers will be in it.

{: .warning }
**Don't fork it.** A fork of a public repository can't be private, so your classmates could read your answers.

If you prefer a terminal, make an empty private repository on GitHub first, and then:

```bash
git clone https://github.com/<course>/<starter>.git mycourse-work
cd mycourse-work
git remote set-url origin https://github.com/<you>/mycourse-work.git
git push -u origin main
```

**Without a GitHub account,** select **Code → Download ZIP**, and unpack it. Typed answers work in the same way there.

## Do a unit

Open your copy in Claude Code, and say what you want:

| You say | What happens |
|---|---|
| "I would like to start the unit 1 problems." | Claude installs the tool, gets the course repository, and makes the unit's folder |
| "Which is the first required problem?" | It shows you the question |
| "I'm stuck. How do I start?" | It helps you |
| "My answer is ... Add it." | It goes in the question's file. You can also write it there yourself |
| "Before we grade it, what do you think?" | Claude's own view. It is free, and not a grade |
| "OK, grade it." | The course portal grades it, and you see the score and the feedback |
| "Keep that grade." | It is copied to `grades_final/`. Only those grades count |
| "Make the submission." | It makes `grades_final/submission.zip` |

**Then upload the zip to Gradescope yourself.** Until then, nothing is handed in.

Each grade is paid for with your own API key, and Claude grades only when you ask. The files, the grades and the commands are explained in
[Answering in Your Own Editor](./local.md).

## Your API key

**Never paste a key into the chat.** See [API Keys and Models](./openai.md) for how to get one.

**On your computer,** ask Claude to run `set_key`. It opens a window where you paste the key, once for this computer.

### In the cloud

The cloud computer is deleted later, so the key is saved in the settings of your cloud environment instead. The environment adds it to requests to
your course's portal, and Claude can't read it.

Claude can ask you for it with a form. If no form appears, add it yourself in the settings of your environment, as a **network secret**:

| Field | Value |
|---|---|
| Host | Your course portal's, such as `portal.example.com`, without `https://` |
| Header | `X-LLMGrader-OpenAI-Key` for a key from OpenAI, or `X-LLMGrader-Anthropic-Key` for one from Anthropic |
| Before the key | Nothing: no `Bearer` |

- **Use an environment of your own.** Everyone who uses the same environment can spend the key.
- **Commit and push your work,** after each answer and each grade that you keep. Claude offers to do it. What is not pushed is lost with the computer.

## If something goes wrong

| What you see | What to do |
|---|---|
| The portal can't be reached, in the cloud | Save the key as above, which also allows the portal. Then wait a minute |
| "With no key of yours" | The key is not saved, or is for the other company. In the cloud, check the header's name |
| The tool warns that your repository is public | On GitHub: **Settings → General → Change visibility** |
| The unit is not found | Ask Claude to update its copy of the course repository |
