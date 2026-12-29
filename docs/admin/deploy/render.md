---
title: Deploying on Render
parent: Putting It Online
nav_order: 2
has_children: false
---

# Deploying the LLM Grader on Render

## Ask the agent

> Google sign-in is set up. Help me create the portal on Render.

The agent creates the portal repo from the template, sets the service's name
in `render.yaml`, and tells you what to enter at each step in Render's
dashboard. If a deploy fails, paste it the log.

## Where it stops for you

1. **Before creating the portal repo** on your GitHub account, and before
   pushing a change to it.
2. **At a paid choice**: a disk needs a paid instance -- you pick it.
3. **At the service's settings**: you enter the values, secrets included, in
   Render yourself.
4. **If you already have a portal**: it doesn't create a second one.

## Overview

LLM Grader is generally hosted on [Render](https://render.com/), which builds
a service from a GitHub repository and gives it a persistent disk.

You do not deploy, fork or copy the `llmgrader` repository. A deployment uses
three kinds of repository, each changing on its own schedule:

| Repository | What it holds | Changes when |
| --- | --- | --- |
| `sdrangan/llmgrader` | the engine, installed as a pinned release | a release |
| your **portal repo** | the release to install, and the Render service description | you upgrade |
| one private **course repo** per course | units, rubrics, materials | constantly |

The portal repo is tiny and has no code. You create it from the public
template [`sdrangan/llmgrader-portal-template`](https://github.com/sdrangan/llmgrader-portal-template):

```
requirements.txt   llmgrader[serve] @ git+https://github.com/sdrangan/llmgrader@v0.9.0
render.yaml        the Render Blueprint: web service, disk, environment variables
.python-version    the Python version Render builds with
README.md, CLAUDE.md
```

A Render deployment consists of:

- a **Web Service** that installs the pinned release and runs it with gunicorn
- a **Persistent Disk** mounted at `/var/data`, holding the submissions
  database, every course's package and the admin preferences
- environment variables for Google sign-in and admin authorization
- an automatic redeploy whenever the portal repo's `main` changes

Courses never go in the portal repo. They reach the portal as a solution
package uploaded in **Manage Courses**, and are stored on the disk.

Before starting:

- Create a Render account by linking your GitHub account to Render. A disk
  needs a paid instance type.
- [Set up Google OAuth](../setup/oauth.md). Step 2 asks for its client ID and
  secret, and for the redirect URI, which contains the service's name.

> **Already running a portal?** Do not follow this page: it creates a new
> service with a new, empty disk. Change the existing service's settings
> instead, and see [Upgrading a Portal](./upgrade.md).

---

## 1. Create Your Portal Repo

1. Open [`sdrangan/llmgrader-portal-template`](https://github.com/sdrangan/llmgrader-portal-template)
   and click **Use this template → Create a new repository**. Do not fork it:
   a template copy has no upstream link to merge from.
2. Make it **private**, and name it for your portal, e.g. `my-portal`.
3. Optionally, edit `render.yaml` and change the service's `name`
   (`llmgrader-portal` by default). It becomes part of the service's URL,
   `https://<name>.onrender.com`, and must match the redirect URI you gave
   Google.

## 2. Create the Service from the Blueprint

1. In the Render dashboard, click **New → Blueprint**.
2. Pick your portal repo.
3. Render shows the service and disk it is about to create, and asks for the
   values `render.yaml` marks `sync: false`:

   | Variable | Value |
   | --- | --- |
   | `LLMGRADER_GOOGLE_CLIENT_ID` | OAuth client ID |
   | `LLMGRADER_GOOGLE_CLIENT_SECRET` | OAuth client secret |
   | `LLMGRADER_GOOGLE_REDIRECT_URI` | `https://<name>.onrender.com/auth/callback` |
   | `LLMGRADER_INITIAL_ADMIN_EMAIL` | your Google account's email |

   See [Setting up Google OAuth](../setup/oauth.md) for where the first three
   come from.
4. Apply. Render creates the disk, builds, and starts the service.

The Blueprint sets the rest itself: `LLMGRADER_STORAGE_PATH=/var/data/` to
match the disk, and `LLMGRADER_SECRET_KEY` to a generated random value.

> **Use a Blueprint only to create a new portal.**
>
> - **Never create a Blueprint for a portal that is already running.** A new
>   service gets a new, empty disk; the submissions stay on the old one, and
>   students start over on the new one.
> - **A Blueprint whose service `name` matches a service you already have
>   applies itself to that service**, overwriting its settings with the
>   file's. If you run more than one portal, give each repo's `render.yaml` a
>   different name -- or, for a portal created by hand, keep no `render.yaml`
>   in its repo at all.

## 3. Optional Environment Variables

Add these in the service's **Environment** page only when you use the
feature. A declared but empty variable looks configured and is not.

| Variable | Used for |
| --- | --- |
| `LLMGRADER_PRIVATE_KEY` | signing submissions for the Gradescope autograder; see [Submission Signing Keys](../setup/gskeys.md) |
| `LLMGRADER_MCP_ENABLED` | `1` serves the students' course MCP at `/mcp`; see [Deploying the MCP](../mcp/deploy.md) |
| `LLMGRADER_MCP_TOKEN` | a token every course MCP request must carry; same page |
| `LLMGRADER_MCP_CODE` | serving a public code repo through the course MCP; see [Sources](../mcp/sources.md) |
| `PYTHON_VERSION` | overrides `.python-version`, e.g. `3.12.3` |
| `LLMGRADER_MIGRATE_COURSE_ID` | naming the course on the first boot after upgrading a portal older than 0.2; see [below](#naming-your-course-on-an-upgrade) |

`LLMGRADER_UPLOAD_TOKEN` does not belong here. It is set where a course is
uploaded *from*, usually as a GitHub secret, and the portal keeps only a hash of
it in its own storage: see [Releasing from GitHub](../buildcourse/release.md).

Notes:

- `LLMGRADER_GOOGLE_REDIRECT_URI` must exactly match one of the authorized
  redirect URIs in Google Cloud.
- `LLMGRADER_STORAGE_PATH` must match the disk's mount path.
- `LLMGRADER_SECRET_KEY` is the app's Flask session secret, not a Google
  value. Changing it signs everyone out.
- Saving environment changes usually triggers a redeploy. If it does not,
  deploy manually from the dashboard.

## 4. Deploy and Verify

Render will:

- install the pinned release (`pip install -r requirements.txt`)
- start it with `gunicorn --workers 1 --worker-class gthread --threads 8 --timeout 120 "llmgrader.app:create_app()"`
- mount the persistent disk

Once deployed, Render shows the service's URL, such as:

```
https://my-portal.onrender.com
```

To check the environment, open the service's **Shell** and run
`llmgrader_env_vars`: it lists each variable LLM Grader reads, set or
missing, with secrets masked.

Open the URL, sign in with the admin email, and
[upload your first course package](../buildcourse/upload.md) in
**Admin → Manage Courses…**.

## 5. Redeploying and Upgrading

Render redeploys whenever the portal repo's `main` changes. Since the only
thing that changes there is the release tag in `requirements.txt`, a redeploy
is an upgrade: see [Upgrading a Portal](./upgrade.md). You can also redeploy
the same release from the dashboard (**Manual Deploy**).

Course packages, submissions and preferences are on the disk, so a redeploy
keeps them.

---

## Deploying by Hand (without a Blueprint)

If you would rather not use a Blueprint, create the same service yourself.
Start from the portal repo of step 1; you can delete its `render.yaml`.

1. **New → Web Service**, and pick your portal repo, branch `main`.
2. Settings:

   | Setting | Value |
   | --- | --- |
   | Runtime | Python 3 |
   | Build command | `pip install -r requirements.txt` |
   | Start command | `gunicorn --workers 1 --worker-class gthread --threads 8 --timeout 120 "llmgrader.app:create_app()"` |
   | Instance type | a paid one (Starter is enough to begin) |

3. **Advanced → Add Disk**: name `grader-data`, mount path `/var/data`,
   1 GB. A disk can grow later, never shrink.
4. **Environment**: `LLMGRADER_STORAGE_PATH=/var/data/`,
   `LLMGRADER_SECRET_KEY` set to a long random string, and the four values of
   step 2's table.

The start command runs one gunicorn worker with eight threads, so that one slow
upload does not hold up every other page. Keep it at one worker: grading jobs are
kept in its memory, and a second worker would not find them. Grading runs as a background
job, one at a time per instance, and a service with a disk runs exactly one
instance. `--timeout 120` keeps a slow request, such as a large package
upload, from having its worker killed at gunicorn's default of 30 seconds.

---

## Cleaning or Resetting the Disk (Optional)

To stop serving a course, archive it in **Manage Courses**; its package and
submissions stay on the disk. To start the portal over from nothing, delete
the contents of `/var/data` from the service's **Shell**, or delete and
recreate the disk. Either erases every submission: back the database up first
(see [Backing Up the Database](./upgrade.md#backing-up-the-database)).

---

## Naming your course on an upgrade

A portal deployed before multi-course support stores its package at
`/var/data/soln_pkg`, with no course id anywhere. The first boot after the
upgrade moves that package to `/var/data/courses/<course_id>/soln_pkg` and
records the id, once.

If you do nothing, the id is built from your `<name>` and `<semester>` — so
a course named `ECE-GY 9483 Hardware Design` for `Spring 2026` becomes
`ece-gy-9483-hardware-design-spring-2026`. That id is then permanent: it
appears in the course's URL, in every stored submission and in each student's
saved work in their browser, and changing it later means migrating all three.

To choose it instead, set this **before the upgrade deploy**:

```text
LLMGRADER_MIGRATE_COURSE_ID = hwdesign
```

It must be lowercase letters, digits, `_` or `-`, up to 64 characters. An
invalid value is ignored with a message in the deploy log rather than failing
the boot.

The variable is read only when a course is first registered. Once
`/var/data/courses/courses.json` exists it is ignored entirely, so you can
safely leave it set or delete it afterwards. A package that declares its own
`<course_id>` always wins over it — see
[the package configuration file](../buildcourse/pkgconfig.md).

---

Next: [Uploading the Package](../buildcourse/upload.md)
