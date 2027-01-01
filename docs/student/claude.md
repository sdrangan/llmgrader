---
title: Do a Unit with an Agent
parent: Student Guide
nav_order: 3
has_children: false
---

# Do a Unit with an Agent

With an agent such as Claude Code, GitHub Copilot or Codex, you do a whole unit by asking: start it, answer the questions, have them graded, and make the file for
Gradescope. Your answers and grades are ordinary files in your work repo. You can open and edit them yourself, or go on
[by hand](./local.md) at any time.

The examples on this page are from Claude Code. You ask the others in the same way.

## Before you start

1. [Make your work repo](./repo.md#1-make-your-work-repo).
2. [Get an API key](./openai.md). The agent does not grade your work: the course portal does, with your key.
3. Open your work repo in [your agent](#which-agent):
   * **On your computer:** clone your work repo, and open its folder in VS Code.
   * **In the cloud,** with Claude Code: open [claude.ai/code](https://claude.ai/code), and choose your work repo. Nothing has to be installed. See
     [In the cloud](#in-the-cloud).

## Which agent?

Use the one that you have. Each reads the instructions that come with your work repo. Open **the work repo's own folder**, and not the one above it, or the agent may not find them.

| | In VS Code | Good to know |
|---|---|---|
| **Claude Code** | The [Claude Code](https://claude.com/claude-code) extension | Free commands run without asking, if your work repo comes from your course's template. Also in the Claude desktop app and in the cloud |
| **GitHub Copilot** | Copilot Chat, in **Agent** mode | It asks before most commands. Read the command, then allow it |
| **Codex** | The [Codex](https://developers.openai.com/codex/ide) extension, signed in with ChatGPT | It runs commands without the internet at first, and writes only in the open folder. Say yes when it asks to run `llmgrader_work`, `git` or `pip` outside of that |

{: .note }
**A subscription doesn't pay for grades.** ChatGPT, Claude or Copilot pays for the agent. The portal grades with an [API key](./openai.md), which is billed separately, unless your
class has one.

**Say yes to the course connector,** if the agent or VS Code asks about it. It lets the agent search the course's slides and other material, and give you links to them. To see if it
works, ask: "List the units of the course, with the course connector." If it doesn't, [add it yourself](./mcp.md).

## A whole unit

This is a shortened example. Yours will read differently.

**Start the unit**

> **You:** I would like to start the unit 1 problems.
>
> **Claude:** I installed the course tool, and got a copy of the course repo. Unit 1 is in `units/one/problems`. Two questions are required: Derivative and Chain
> rule. Shall we start with Derivative?

> **You:** Yes, show me the question.
>
> **Claude:** Let z = x y². Find ∂z/∂x and ∂z/∂y, and say in a sentence how you got each.

**Answer it**

> **You:** I'm stuck. How do I start?
>
> **Claude:** For ∂z/∂x, treat y as if it were a number, such as 3. Then z is 9x. What is its derivative? The other one works in the same way.

> **You:** My answer is: ∂z/∂x = y², since y is constant, and ∂z/∂y = 2y, since x is constant. Add it.
>
> **Claude:** I added it to `derivative.md`, in your words.

You can also write in the file yourself, and add images. See [Write your answers](./local.md#write-your-answers).

**Ask what it thinks**

> **You:** Before we grade it, what do you think?
>
> **Claude:** This is my view, and not a grade. The first one looks right. Look at the second again: where did the x go?

**Have it graded**

> **You:** Let's see what the grader says. Grade it.
>
> **Claude:** The portal gave 2 of 4 points. The derivative in x is right. In the derivative in y, the constant factor x is missing.

> **You:** It should be 2xy. Fix that, and grade it again.
>
> **Claude:** 4 of 4 points. Shall I keep this grade as the one that counts?

> **You:** Yes.
>
> **Claude:** It is in `grades_final/`. Shall I commit and push?

**Hand it in**

> **You:** We did all the required questions. Make the submission.
>
> **Claude:** Both required questions have full points. The file is `units/one/problems/grades_final/submission.zip`. Nothing is handed in until you
> upload it to Gradescope.

Then [upload the file](./dashboard.md#upload-the-file) yourself.

## Good to know

- **Each grade costs money,** paid with your key, and usually less than a cent. The agent grades only when you ask.
- **What the agent thinks is not a grade.** Only the portal's score counts, and they can differ.
- **The next grade replaces the last one,** so say when you want to keep one.
- **It asks before it commits or pushes** on your computer. In the cloud, it tells you once, and then saves as you go.
- **For a lab,** say "I want to start lab 1. What do I do?" See [Do a Lab](./lab.md).

## Your API key

**Never paste a key into the chat.** On your computer, ask the agent to run `set_key`. It opens a small window where you paste the key, once for this
computer, and the agent doesn't see it. The window can be behind your editor. If none opens, run `llmgrader_work set_key --terminal` in a terminal of your own.

### In the cloud

This is for Claude Code in the cloud. Codex and Copilot also have cloud versions, but you can't save your key for grading there: use them on your computer.

The cloud computer is deleted later, so the key is saved in the settings of your cloud environment instead. The environment adds it to requests to
your course's portal, and Claude can't read it.

Claude can ask you for it with a form. The form may call the field **Token**: paste your API key there. If no form appears, add it yourself in the settings of your environment, as a **network secret**:

| Field | Value |
|---|---|
| Host | Your course portal's, such as `portal.example.com`, without `https://` |
| Header | `X-LLMGrader-OpenAI-Key` for a key from OpenAI, or `X-LLMGrader-Anthropic-Key` for one from Anthropic |
| Before the key | Nothing: no `Bearer` |

- **Use an environment of your own.** Everyone who uses the same environment can spend the key.
- **Your work is saved to your work repo as you go.** Claude commits and pushes it, since what is not pushed is lost with the computer.
- **Say yes when Claude offers to put your work on `main`.** Each cloud session works on a branch of its own, and a new session starts from `main`. If
  your work isn't there, the unit looks empty. Nothing is lost: ask Claude to look for it on your other branches.

## If something goes wrong

| What you see | What to do |
|---|---|
| The portal can't be reached, in the cloud | Save the key as above, which also allows the portal. Then wait a minute |
| The portal can't be reached, on your computer | The agent may run without the internet. Say: "Ask me to run it outside the sandbox" |
| "With no key of yours" | The key is not saved, or is for the other company. In the cloud, check the header's name |
| The tool warns that your repository is public | On GitHub: **Settings → General → Change visibility** |
| Your answers from last time are gone, in the cloud | They are on another branch. Say: "Look for my work on my other branches" |
| The unit is not found | Ask the agent to update its copy of the course repo |
| The agent doesn't know what to do with "start the unit" | Is the work repo's own folder open? If so, it has no skill yet, or an old one. Say: "Install `llmgrader-lab`, and run `llmgrader_work agent_setup`" |
