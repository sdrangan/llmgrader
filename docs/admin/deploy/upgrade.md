---
title: Upgrading a Portal
parent: Deploying the App
nav_order: 4
has_children: false
---

# Upgrading a Portal

A portal runs the LLM Grader release named in one line of its portal repo's
`requirements.txt`:

```
llmgrader[serve] @ git+https://github.com/sdrangan/llmgrader@v0.2.0
```

Upgrading is changing that tag. Nothing else in the portal repo changes, and
nothing upgrades on its own: a new LLM Grader release reaches your students
only when you bump the pin.

## 1. Read the Upgrading Notes

Open LLM Grader's [CHANGELOG](https://github.com/sdrangan/llmgrader/blob/main/CHANGELOG.md)
and read the **Upgrading** section of **every** version after the one you
pin, not only the newest. Each says what, if anything, the portal or your
courses must do: set an environment variable before the deploy, rebuild a
course package, change the start command.

Releases are tagged `vX.Y.Z` and follow semver, where the public surface is
the course file format and the portal's storage layout. Before 1.0, a minor
version (`0.2` → `0.3`) may change either; a patch version does not.

## 2. Back Up the Database If Storage Changes

If any of those notes mentions storage, a migration, or the database, back
the database up first, and keep the copy off Render: see
[step 1 of Moving a Portal off a Fork](./migrate-from-fork.md#1-back-up-the-database).
It costs a minute and is the only way back from a migration that went wrong.

Do upgrades between deadlines, not the night before one.

## 3. Bump the Pin

In the portal repo, change the tag in `requirements.txt` on a branch, open a
pull request, and merge it. Render redeploys when `main` changes, so merging
**is** the deploy.

If the notes asked for an environment variable or a start-command change, make
it in the Render dashboard *before* merging, unless the note says otherwise.

## 4. Check It

- The deploy log shows the new version installed
  (`Successfully installed ... llmgrader-X.Y.Z`) and no traceback at boot.
- The course picker lists every course, and a question opens.
- If the course MCP is on, `/mcp` answers.

## Rolling Back

Revert the pull request. Render redeploys the previous release.

A release that changes the storage layout says in its Upgrading note whether
the previous release can still read the new layout. If it cannot, reverting
the pin is not enough: restore the backup from step 2 as well.

## With an Agent

The portal repo's `CLAUDE.md` tells a coding agent the same procedure: ask it
to "upgrade the portal to the latest LLM Grader release". It reads the
Upgrading notes, says what each one requires, opens the pull request, and
stops for you to merge -- merging deploys, so that step stays yours.
