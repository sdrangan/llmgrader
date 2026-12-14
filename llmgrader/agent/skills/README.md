# llmgrader agent skills

Each directory here holding a `SKILL.md` is one skill. `llmgrader_agent_setup`,
run in a course repository, copies them into its `.claude/skills/` (or
`--target`) to be committed there. That copy is generated, so edit the skills
here.

The conventions every skill follows are Part 1 of `plans/agent_guides.md`:
naming (`llmgrader-<workflow>`), shape (an overview plus one file per phase),
**stops**, the student-data rules, and the matching guide page in
`docs/admin/`.

This README is not a skill and is not installed.
