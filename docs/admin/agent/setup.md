---
title: Setting Up an Agent
parent: Working with an Agent
nav_order: 1
has_children: false
---

# Setting Up an Agent

## Recommended: Claude Code in VS Code

Install the **Claude Code** extension in VS Code and sign in. The same agent
also runs in a terminal (`claude`), with the same skills and settings. Use
whichever you prefer.

Then:

1. **Install LLM Grader** into a Python environment, and make that the
   environment VS Code's terminal uses:

   ```
   pip install -e ".[exams]"
   ```

2. **Install the skills into your course repository.** In that environment,
   run this in the course folder and commit the result:

   ```
   llmgrader_agent_setup
   ```

   See [LLM Grader Skills](./skills.md).

3. **Open your course repository with LLM Grader beside it** (next section).

4. **Ask for a task.** For example: "Build the solution package and tell me
   what fails to validate." Each task page in this guide starts with a
   prompt like that.

## Open the course and LLM Grader together

Your course content and LLM Grader live in
[two repositories](../buildcourse/pkgconfig.md). Open both in one VS Code
window:

1. Open your course folder (for example `hwdesign-soln`).
2. Choose **File → Add Folder to Workspace...** and add the `llmgrader`
   folder.
3. Optionally, **File → Save Workspace As...** so the pair opens together
   next time.

Start the agent from the course folder, since that's where your work is. Even
if you never edit LLM Grader, having it open helps the agent:

- **It can read real examples.** `example_repo/` has complete, working unit
  XML: multi-part questions, rubric groups, images, binary and partial
  credit. An agent that can see them writes much better XML than one working
  from a description of the format.
- **The schemas are the ground truth.** `llmgrader/schemas/*.xsd` define what
  is valid, so an agent that reads them won't invent elements.
- **The docs are searchable** alongside your content.

> **Treat `llmgrader` as read-only.** With both folders open, an agent may
> offer to change LLM Grader's own code when you only asked it to fix your
> course content. Unless you are working on the grader itself, say no. It
> keeps `git pull` on LLM Grader painless.

From a terminal, `claude --add-dir ../llmgrader` run in the course folder
gives the same pairing.

## Permissions: fewer prompts for the free commands

The agent asks before running a command it hasn't been allowed to run. You
can pre-allow the commands that are free and only read or report, so that
you're only asked about the ones that cost money or change something. Add
this to the course repository's `.claude/settings.json`. Committed beside the
skills, it applies to anyone working on the course:

```json
{
  "permissions": {
    "allow": [
      "Bash(llmgrader_exam status *)",
      "Bash(llmgrader_exam review *)",
      "Bash(llmgrader_exam card *)",
      "Bash(llmgrader_exam tally *)",
      "Bash(llmgrader_exam split * --dry-run)",
      "Bash(llmgrader_exam grade * --dry-run)",
      "Bash(llmgrader_test check *)",
      "Bash(llmgrader_validate *)",
      "Bash(llmgrader_validate)",
      "Bash(llmgrader_agent_setup --list)",
      "PowerShell(llmgrader_exam status *)",
      "PowerShell(llmgrader_exam review *)",
      "PowerShell(llmgrader_exam card *)",
      "PowerShell(llmgrader_exam tally *)",
      "PowerShell(llmgrader_exam split * --dry-run)",
      "PowerShell(llmgrader_exam grade * --dry-run)",
      "PowerShell(llmgrader_test check *)",
      "PowerShell(llmgrader_validate *)",
      "PowerShell(llmgrader_validate)",
      "PowerShell(llmgrader_agent_setup --list)"
    ]
  }
}
```

On Windows the agent runs commands through either Bash or PowerShell, and a
rule for one does not cover the other, hence both. A `--dry-run` rule
matches only when `--dry-run` is the last thing on the line, and the skills
write it there.

Leave the commands that cost money (`grade` and `split` without
`--dry-run`, `llmgrader_test run`, `llmgrader_answer`) off this list. The
skills stop before them anyway, but the permission prompt is a second,
independent check.

## Other agents

- **GitHub Copilot agent mode** in VS Code can follow the task pages: give it
  the "Ask the agent" prompt and point it at the page. Whether it loads LLM
  Grader's skills depends on your Copilot version, so check its
  documentation for where it reads `SKILL.md` skills. `llmgrader_agent_setup
  --target <dir>` installs them into another directory.
- **Cloud agents** (Claude Code on the web, other hosted sandboxes) work on a
  copy of a GitHub repository, not on your machine. They see the skills
  committed in the course repository and are fine for editing course
  content. **Never use them for scanned exams**, because student work must
  stay on your machine.

## The authoring MCP server

[MCP authoring](../setup/mcp_setup.md) gives Copilot Chat tools for drafting
and validating unit XML. It predates the skills. With a local agent that can
run the validators itself, you don't need it.
