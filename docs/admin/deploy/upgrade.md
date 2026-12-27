---
title: Upgrading a Portal
parent: Putting It Online
nav_order: 5
has_children: false
---

# Upgrading a Portal

A portal runs the LLM Grader release named in one line of its portal repo's
`requirements.txt`:

```
llmgrader[serve] @ git+https://github.com/sdrangan/llmgrader@v0.5.0
```

Upgrading is changing that tag. Nothing else in the portal repo changes, and
nothing upgrades on its own: a new LLM Grader release reaches your students
only when you bump the pin.

## Ask the agent

In your portal repo:

> Upgrade the portal to the latest LLM Grader release.

The portal repo's `CLAUDE.md` tells the agent the procedure below. It reads the
Upgrading notes, says what each one requires, and opens the pull request.

## Where it stops for you

1. **Before the pull request**: what the notes ask for -- you make any change
   in Render, and back up the database if storage changes. The backup is
   student work, so the agent doesn't open it.
2. **At the merge**: merging deploys to your students, so you do it, and not
   the night before a deadline.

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
the database up first, as in [Backing Up the Database](#backing-up-the-database)
below. It costs a minute and is the only way back from a migration that went
wrong.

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

## Backing Up the Database

Open the service's **Shell** in the Render dashboard and make a copy with
SQLite's own backup, which is safe while the portal is running (copying the
live file is not):

```bash
cd /var/data
python3 -c 'import sqlite3; sqlite3.connect("db/llmgrader.db").backup(sqlite3.connect("db/backup.db"))'
```

Check the copy is whole, and note its row count:

```bash
python3 -c 'import sqlite3; c = sqlite3.connect("db/backup.db"); print(c.execute("PRAGMA integrity_check").fetchone()[0], c.execute("SELECT COUNT(*) FROM submissions").fetchone()[0])'
```

It should print `ok` and the number of submissions. After the upgrade, the
same count on `db/llmgrader.db` should be at least as large.

Then download it, with `courses/`, `pref/` and `soln_images/`. Render
supports `scp` once you have
[added an SSH key to your Render account](https://render.com/docs/ssh); the
service's SSH address is under **Connect → SSH** in the dashboard:

```bash
mkdir -p ~/llmgrader-backups/<date>
scp -s <service-ssh-address>:/var/data/db/backup.db ~/llmgrader-backups/<date>/
scp -s -r <service-ssh-address>:/var/data/courses <service-ssh-address>:/var/data/pref <service-ssh-address>:/var/data/soln_images ~/llmgrader-backups/<date>/
```

**Keep the backup outside every repository** -- not in the portal repo, not
in a course repo. It is student work. Render's daily disk snapshots are a
second line of defence, not the first: Render advises against restoring a
database from one.
