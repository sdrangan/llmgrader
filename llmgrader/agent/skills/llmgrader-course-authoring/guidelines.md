# Guidelines for the students' agent

A student's agent has a skill with the general rules of tutoring. An optional
`agent_guidelines.md` adds what only the instructor knows about a lab, a unit or the
course. The goal is a short file that makes the agent's help fit this lab. The
manual is `docs/admin/students/guidelines.md`.

It goes in the **public** course repo: in the folder of the lab or unit, beside its
published `responses.xml`, or at the top for the whole course. Publish the unit first
([lab.md](lab.md#6-stop-3-before-publishing)).

## 1. Stop: ask the instructor

Read the lab's page, its starting files, the solution and the rubric. Then propose
an answer to each of these, in one message, and wait:

- How do students work: filling in given code, or designing from scratch?
- What is the first step, and what should the agent show with it?
- Which pieces are the point of the lab, for students to try first? What can the agent help
  with freely?
- Which mistakes do you expect?
- When should they run the checks, and write up the results?

If the lab's own instructions already say all this, say so: it may need no file.

## 2. Write it

- **A page or less,** in short points. Leave out what the lab's page or the students'
  skill already says.
- **Students can read it, and it stays in the git history.** No solution, no line of
  one, no expected number that the lab doesn't give, and nothing from a rubric that is
  hidden until grading. No command checks this, so compare it with the solution and
  the rubric yourself.
- **Set the order of the help, and never a refusal.** Write "first ask how much each
  direction should count", and not "do not tell them the weight". A student who is still
  stuck and asks gets the answer.
- **For a mistake, give the question to ask,** and not the correction.
- **Only about helping.** The students' skill ignores anything about keys, paid grades, commits
  or commands.
- **For any agent.** Students use Claude Code, GitHub Copilot, Codex and others. Write "the
  agent", and say what to do, not which product's command, tool or menu does it. Give a
  file by its path in the course repo.
- **Let an agent use what it can do, and say what to do without it.** "Search the web for
  the library's documentation if you can. If not, use the summary in `notes.md`." The same
  goes for opening a window, or showing an image: "Show the plot, or give its path".
- In a unit with several questions, put what is about one question under a heading with
  its name.

## 3. Stop: show it

Show the whole file, and point out each line that comes close to the answer. The
commit and push are the instructor's.
