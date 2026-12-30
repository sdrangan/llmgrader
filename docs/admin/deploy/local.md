---
title: Running the Portal Locally
parent: Reference
nav_order: 5
has_children: false
---

# Running the Portal Locally

The portal runs on your own machine as well as on Render.
[Start Your Course](../gettingstarted/buildcourse.md#4-preview-and-grade-it-yourself)
uses it to preview a course.  This page has the details, including how to see
the admin pages.  **You do not need Google OAuth credentials to run locally**.

## Running the Student Portal

Navigate to the `llmgrader` repo, activate your virtual environment, and run:

```bash
python run.py --soln_pkg <soln_pkg>
```

where `<soln_pkg>` is the path to the solution package that was created
following the [packaging instructions](../buildcourse/upload.md).  Then open
<http://127.0.0.1:5000/> in your browser.

The `--soln_pkg` flag loads the course directly from disk, so you can skip the
admin upload step entirely while you are authoring.  To try this immediately
with the bundled example course:

```bash
python run.py --soln_pkg example_repo/soln_package
```

The student-facing portal -- browsing units, answering questions, and grading --
works with no environment variables set at all.  You add your own
API key in the browser, so nothing needs to be configured on the server.

## Reaching the Admin View Locally

The **Admin** view (loading course packages, the database viewer) is protected by
login.  For local work you have two options:

### Option 1: Development bypass (recommended for local use)

Set one environment variable before starting the app:

```bash
# macOS / Linux
export LLMGRADER_AUTH_MODE=dev-open

# Windows PowerShell
$env:LLMGRADER_AUTH_MODE = "dev-open"
```

This grants admin access without any Google configuration.  It is intended for
local development only -- never set it on a public deployment.

### Option 2: Full Google OAuth

Use this only to try the real sign-in on your own computer. Create the credentials as in
[Setting up Google OAuth](../setup/oauth.md#2-create-the-credentials), and add this redirect URI too:

```text
http://127.0.0.1:5000/auth/callback
```

Then set these in the terminal that you start the portal from:

```bash
# macOS / Linux
export LLMGRADER_SECRET_KEY="<a long random string>"
export LLMGRADER_GOOGLE_CLIENT_ID="<client ID>"
export LLMGRADER_GOOGLE_CLIENT_SECRET="<client secret>"
export LLMGRADER_GOOGLE_REDIRECT_URI="http://127.0.0.1:5000/auth/callback"
export LLMGRADER_INITIAL_ADMIN_EMAIL="you@example.com"
```

In Windows PowerShell, write each as `$env:LLMGRADER_SECRET_KEY = "..."`. This makes a random string on any system:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

- `llmgrader_env_vars` shows which are set, with the secrets masked.
- They last until you close the terminal. LLM Grader does not read a `.env` file.
- Open the portal at the same address as in the redirect URI. `localhost` and `127.0.0.1` are different addresses to Google.
