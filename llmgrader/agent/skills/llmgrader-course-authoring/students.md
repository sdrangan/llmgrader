# Students' own files, and the template they copy

The goal is that students can do a unit in files of their own, or by talking to
an agent, and that nothing private reaches the public repositories. The manual is
`docs/admin/students/index.md`.

Work out what exists, do only what is missing, and stop where it says so. Each
part needs the one before it.

## 1. What has to be there

- **The course is on a portal**, at least with the unit that students start with.
  If not, stop: that comes first (`docs/admin/deploy/index.md`).
- **The portal is newer than release 0.9.0.** Ask which one its `requirements.txt`
  pins. An older one can't take work from students' files, so say so and stop
  (`docs/admin/deploy/upgrade.md`).
- **`<course_id>` and `<portal>`** in `llmgrader_config.xml`. Ask for the portal's
  address. Never make one up, or choose the permanent id yourself.
- **A public course repo**, cloned beside this one
  (`docs/admin/students/classrepo.md`). Ask whether the class already has one, for
  its website for example. **Stop** before you create one on GitHub.

Offer to add `llmgrader-lab>=0.8` to the public course repo's `requirements.txt`. It
is the students' tool.

## 2. Publish a unit

Go on with [lab.md](lab.md#6-stop-3-before-publishing). The command and the stop are the
same for a unit without a lab. Without an MCP config, add
`--public <public course repo>`.

## 3. The template that students copy

Only if students will work with an agent (`docs/admin/buildcourse/starter.md`).

1. **Stop** before you create the repository on GitHub. It is public and empty, with
   a name such as `mycourse-work-template`. Clone it beside this one.
2. List what it would get. This is free and writes nothing:

   ```
   llmgrader_publish_starter <template folder> --dry-run
   ```

   Without an MCP config, add `--repo <the public course repo's address>` before
   `--dry-run`. Show the list, then run it without `--dry-run`.
3. **Stop**, and show `README.md` and `AGENTS.md`. Ask for the course's rules on using
   AI, and write them into both in the instructor's words. If they have none yet,
   say that the students' agent then helps without any limit. Don't invent rules.
4. The commit, the push and the setting **Settings > General > Template repository**
   on GitHub are theirs. Without the setting, students have no button to copy it.

`README.md`, `AGENTS.md` and `CLAUDE.md` are never written again. `CLAUDE.md` holds only the
line `@AGENTS.md`: if the command says that an older one has more, propose the move. For the rest, run
`llmgrader_publish_starter <template folder> --check` after an update of
`llmgrader-lab`. A student who already has a copy does not get changes.

## 4. Guidelines for the students' agent

Optional, for a lab or unit where the instructor has a view on how to help: see
[guidelines.md](guidelines.md). Offer it, and don't write one unasked.

## 5. Before they announce it

Give them the list in `docs/admin/students/launch.md`. A real grade and the upload to
Gradescope are theirs to try: the grade costs money, and both need their own sign-in or
key. Never ask for a key.
