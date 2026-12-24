---
title: Moving a Portal off a Fork
parent: Deploying the App
nav_order: 5
has_children: false
---

# Moving a Portal off a Fork

Before release 0.2, a portal was deployed by forking `llmgrader` and pointing
a Render web service at the fork. Portals now deploy from a small **portal
repo** that installs a pinned release (see [Deploying on Render](./render.md)).
This page moves a running portal from its fork to a portal repo without
losing a submission.

## Why Nothing Is Lost

The submissions database (`/var/data/db/llmgrader.db`), every course package
and the admin preferences are on the service's **disk**, not in the repo, and
the disk belongs to the **service**. So the move keeps the service, its disk
and its environment variables, and changes only two settings: the start
command and the repository it builds from.

That is also why the move must never go through a Blueprint:

> - **Never create a Blueprint for a portal that is already running.** A
>   Blueprint creates a new service, and a new service gets a new, empty disk.
>   The portal would come up with no courses and no submissions.
> - **A Blueprint whose service `name` matches an existing service applies
>   itself to that service**, replacing its settings with the file's. The
>   template's `render.yaml` names its service `llmgrader-portal`; if your
>   running service has that name, do not let Render see a `render.yaml` that
>   names it. The simplest guard is to delete `render.yaml` from a portal repo
>   made for an existing service.
> - **Never delete the old service or its disk**, during the move or after.

Do the move between terms, or at least not before a deadline.

---

## 1. Back Up the Database

Open the service's **Shell** in the Render dashboard and make a copy with
SQLite's own backup, which is safe while the portal is running (copying the
live file is not):

```bash
cd /var/data
python3 -c 'import sqlite3; sqlite3.connect("db/llmgrader.db").backup(sqlite3.connect("db/backup-before-move.db"))'
```

Check the copy is whole, and note its row count -- you compare against it at
the end:

```bash
python3 -c 'import sqlite3; c = sqlite3.connect("db/backup-before-move.db"); print(c.execute("PRAGMA integrity_check").fetchone()[0], c.execute("SELECT COUNT(*) FROM submissions").fetchone()[0])'
```

It should print `ok` and the number of submissions.

Then download it, with `courses/`, `pref/` and `soln_images/`. Render
supports `scp` once you have
[added an SSH key to your Render account](https://render.com/docs/ssh); the
service's SSH address is under **Connect → SSH** in the dashboard:

```bash
mkdir -p ~/llmgrader-backups/before-move
scp -s <service-ssh-address>:/var/data/db/backup-before-move.db ~/llmgrader-backups/before-move/
scp -s -r <service-ssh-address>:/var/data/courses <service-ssh-address>:/var/data/pref <service-ssh-address>:/var/data/soln_images ~/llmgrader-backups/before-move/
```

Re-run the integrity check on the downloaded copy.

**Keep the backup outside every repository** -- not in the portal repo, not
in a course repo, not in the old fork. It is student work. A folder of its own
in your home directory is right.

Render's daily disk snapshots are a second line of defence, not the first:
Render advises against restoring a database from one.

## 2. Create the Portal Repo

From [`sdrangan/llmgrader-portal-template`](https://github.com/sdrangan/llmgrader-portal-template),
**Use this template → Create a new repository**, private.

- **Delete `render.yaml`** from it. This service was not created from a
  Blueprint, and a portal repo with no `render.yaml` cannot apply one to it
  by accident.
- In `requirements.txt`, pin the release closest to what the fork runs now
  (`v0.2.0` for any fork of a recent `main`). Read the
  [CHANGELOG](https://github.com/sdrangan/llmgrader/blob/main/CHANGELOG.md)'s
  Upgrading notes from your fork's age up to that tag; in particular, a portal
  whose storage has no `courses/courses.json` names its course on the first
  boot (see [Naming your course on an upgrade](./render.md#naming-your-course-on-an-upgrade)).
- In `README.md`, write down the service's settings, the disk, and that it
  must never be recreated. An agent working in the repo reads it.

## 3. Rehearse on a Throwaway Service

Do steps 4-6 once on a service you can lose before you touch the live one.

1. Create a new web service **by hand** (not a Blueprint) from your fork,
   with its own small disk, the fork's build and start commands, and the
   live service's environment variables except two:
   `LLMGRADER_GOOGLE_REDIRECT_URI` points at the throwaway's own URL, and
   `LLMGRADER_SECRET_KEY` is a new random string. Add that redirect URI to
   your Google OAuth client for the rehearsal, and remove it afterwards. Do
   not use `LLMGRADER_AUTH_MODE=dev-open` here: on a public URL it makes
   anyone an admin.
2. Upload the example course (`example_repo/soln_package.zip` in
   `llmgrader`) -- never a real course's solutions -- and grade an answer or two so the
   database has rows. Note the count, as in step 1.
3. Do steps 4-6 on it, and confirm that the disk stays attached across the
   repository change, the course is still listed and the count is unchanged.
4. Delete the throwaway service and its disk -- check twice that it is the
   throwaway -- and remove its redirect URI from the Google OAuth client.

## 4. Change the Start Command -- First

In the **live** service's **Settings**, change the start command to:

```
gunicorn --timeout 120 "llmgrader.app:create_app()"
```

Keep any gunicorn flags the old command had (`--timeout`, `--workers`). Save
and deploy, **still from the fork**: the factory form works from a checkout
too, so this deploy changes nothing students see.

It goes first because changing the repository deploys at once, and the old
command, `gunicorn run:app`, names a file that does not exist in the portal
repo.

## 5. Change the Repository

In the same service's **Settings**, change the **repository** to your portal
repo, branch `main`. Leave the build command
(`pip install -r requirements.txt`), the disk and every environment variable
-- `LLMGRADER_STORAGE_PATH` above all -- as they are.

Render deploys from the portal repo straight away.

## 6. Verify

- **The deploy runs the installed package, not a checkout.** The build log
  shows `llmgrader @ git+https://github.com/sdrangan/llmgrader@<tag>` being
  installed. In the service's Shell,
  `python -c "import llmgrader; print(llmgrader.__file__)"` prints a path
  under `site-packages/`, not under `/opt/render/project/src/llmgrader/`.
- **The submissions are all there.** In the Shell, count the rows of the live
  database the same way as in step 1, with `db/llmgrader.db` in place of the
  backup. The number is the backup's, or higher if students submitted since.
- The course picker lists every course; a known submission is in the
  database viewer; `/mcp` answers, if the course MCP is on.

To go back, point the service's repository at the fork again. Both start
commands work from the fork.

## Afterwards

- Upgrades are now a one-line change to the portal repo: see
  [Upgrading a Portal](./upgrade.md). A merge to `llmgrader`, or to the fork,
  no longer deploys anything.
- Archive the fork rather than delete it, until you no longer need the way
  back.
- Course repos do not move. They were already separate, and the portal holds
  only the packages uploaded from them.
