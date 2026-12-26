---
title: Putting It Online
parent: Administrator Guide
nav_order: 3
has_children: true
---

# Putting It Online

Up to here the course has run only on your laptop. To put it in front of
students you need a **portal**: a small web service on your own
[Render](https://render.com/) account. One portal can serve all your courses,
so you set it up once.

If you already have a portal, go straight to
[Uploading the Package](../buildcourse/upload.md).

A portal is deployed from a small **portal repo** of your own, created from
the template
[`sdrangan/llmgrader-portal-template`](https://github.com/sdrangan/llmgrader-portal-template).
It pins an LLM Grader release; you never fork or deploy the `llmgrader`
repository itself.

For a new portal, in this order:

1. **Choose the service's name.** It sets the portal's address,
   `https://<name>.onrender.com`, which Google sign-in needs to know.
2. [Set up Google OAuth](../setup/oauth.md), for sign-in and admin access.
   Render asks for its values when it creates the service.
3. [Deploy on Render](./render.md).
4. [Upload the course package](../buildcourse/upload.md).

Later:

- [Serving several courses from one portal](./courses.md)
- [Upgrading a portal](./upgrade.md), including backing up the database
