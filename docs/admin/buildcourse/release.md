---
title: Releasing from GitHub
parent: Putting It Online
nav_order: 3.2
has_children: false
---

# Releasing a Course from GitHub

Once a course is on the portal, you can update it by pushing a commit instead
of signing in and [uploading a zip](./upload.md). Work goes to `main` and
changes nothing for students. When you say so, the same commit goes to a
branch called `portal`, and a GitHub workflow validates the course, builds the
package, uploads it and checks that the portal serves it.

The workflow uses an **upload token** for that one course. The agent never sees
it, and this also works for an agent that can reach GitHub but not your portal.

## Ask the agent

> Fix the units in question 2 of the free-space homework and commit it.

> Release it to the portal.

The first changes nothing on the portal. For the second, the agent pushes the
commit to `portal`, follows the workflow, and tells you the version now served
and which questions changed. If your agent may push only its own branch, it
opens a pull request into `portal` instead, and merging it is the release.

To set it up:

> Set this course up so I can release it by pushing to a branch.

## Where it stops for you

1. **The token.** You create it and save it on GitHub yourself, with the steps
   below. The agent doesn't ask for it, and it should never go in a chat.
2. **Before each release.** The agent releases only when you ask, and one
   request covers one release.
3. **Before dropping or renaming a unit or question.** Links, QR codes and
   students' saved answers depend on them, so the release is refused until you
   say it is intended.

---

## Set It Up

You need a portal running LLM Grader 0.4.0 or later, with the course already
[added to it](./upload.md#the-first-time-add-the-course).

1. **Create the token.** On the portal, open **Admin → Manage Courses…**, then
   **Upload token…** beside the course, and click **Create**. Copy it: it is
   shown once.
2. **Save it on GitHub.** In the solutions repository, open **Settings →
   Secrets and variables → Actions → New repository secret**. Name it
   `LLMGRADER_UPLOAD_TOKEN` and paste the token.
3. **Say where the portal is.** Add it as the last line of `<course>` in
   `llmgrader_config.xml`:

   ```xml
   <portal>https://your-class.onrender.com</portal>
   ```

4. **Add the workflow.** At the top of the solutions repository, run the
   command below and commit what it writes:

   ```bash
   llmgrader_agent_setup --init --release-workflow
   ```

   It writes `.github/workflows/release-to-portal.yml`. If the build reads
   slides from your public course repository beside this one, the workflow checks
   that out too, and the command says so if it could not tell where one is.
5. **Release** by pushing a commit to `portal`:

   ```bash
   git push origin main:portal
   ```

The run's summary on GitHub's **Actions** page gives the version, the commit,
and the changed units and questions by name. It never shows a solution or a
rubric.

When you upgrade the portal, run the command in step 4 again with `--force`, so
the workflow installs the same version.

### Dropping or renaming a question

A push cannot say that this is intended. On the **Actions** page, choose
**Release to the portal → Run workflow**, choose the branch `portal`, and tick
the box.

---

## Who Can Release

{: .warning }
> Treat the token like an admin password, and give push access to the solutions
> repository as you would give admin access to the portal.

The token can't read grades, students or keys, and it can't touch another
course. But a course's pages are HTML that the portal shows to everyone, admins
included, so whoever writes the package could run a script with your sign-in.

"Only when you ask" is a rule the agent follows, not something GitHub enforces.
Anyone who can push to the repository can push to `portal`. To approve each
release yourself, use a GitHub *environment* with you as a required reviewer:
the workflow file has the line to uncomment and the steps. GitHub offers this
for private repositories only on some plans.

To stop all releases at once, click **Revoke** in the same **Upload token…**
window. **Replace** ends the old token and gives you a new one to save on
GitHub.

---

## The Command

The workflow runs `llmgrader_upload`, and you can run it yourself in the
solutions repository, with `LLMGRADER_UPLOAD_TOKEN` set in your environment.
There is no option for the token, because options end up in shell history.

```bash
llmgrader_upload                  # validate, build, upload, check what is served
llmgrader_upload --dry-run        # say what would change, send nothing
llmgrader_upload --allow-removed  # dropping a unit or question is intended
llmgrader_upload --allow-dirty    # upload changes that no commit records
llmgrader_upload --portal https://your-class.onrender.com
```

- It refuses if anything the package is built from has uncommitted changes, in
  this repository or the public one, so what is served traces to a commit.
- It sends nothing if the portal already serves the same content.
- A portal that was asleep takes about a minute to answer, and it waits.
- It reports success only after reading back from the portal that the new
  version is served.

| Exit code | Meaning |
| --- | --- |
| 0 | The portal serves this content. |
| 1 | The course has a problem: it is invalid, does not build, or has uncommitted changes. |
| 2 | Wrong usage or settings: no token, a wrong address, or a portal older than 0.4.0. |
| 3 | The portal refused the token. |
| 4 | The portal refused the package, or it drops a question. |
| 5 | The portal could not be reached, or what it serves could not be confirmed. |

---

## What the Portal Checks

A release goes through the same checks as an upload by an admin, and if any
fails, [the course keeps serving what it had](./upload.md#if-the-upload-is-refused).
Only a release refuses a dropped question. An admin's upload goes ahead and
names what was dropped.

**Manage Courses** shows the version each course serves. Point at it to see when
it was loaded, from which commit, and whether by an admin or with the token.
