---
title: Deploying the App
parent: Administrator Guide
nav_order: 4
has_children: true
---

# Launching and Deploying the Grader

Once you have [built a course package](../buildcourse/), you can upload it to a portal.
First, you should test the portal on a local machine.  For running the portal on a local machine, navigate to the repo `llmgrader` and simply run:

```bash
python run.py --soln_pkg <soln_pkg>
```

where `<soln_pkg>` is the path to the solution package that was created following the
[packaging instructions](../buildcourse/upload.md).
You should now be able to see the course on your browser.

# Deploying on Render

A public portal is deployed from a small **portal repo** of your own, created
from the template
[`sdrangan/llmgrader-portal-template`](https://github.com/sdrangan/llmgrader-portal-template).
It pins an LLM Grader release; you never fork or deploy the `llmgrader`
repository itself.

- [Deploying on Render](./render.md)
- [Google sign-in and admin access](../setup/oauth.md)
- [Serving several courses from one portal](./courses.md)
- [Upgrading a portal](./upgrade.md)
- [Moving a portal off a fork](./migrate-from-fork.md), for a portal deployed
  from a fork of `llmgrader` before release 0.2
