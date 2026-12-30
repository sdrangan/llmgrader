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

## Ask the agent

> I'd like students to use this course. Help me set up a portal.

The agent follows step 5 of [its setup guide](../agent/start.md), which
`llmgrader_guide` prints. It makes the portal repo from a template, then walks
you through the steps only you can do, one at a time, waiting after each. If
it doesn't find its way, ask it to run `llmgrader_guide`.

## Where it stops for you

1. **Before creating the portal repo** on your GitHub account.
2. **At each dashboard**: your Render account, the Google OAuth client and
   creating the service. You sign in and click; it tells you what to enter.
3. **At the upload**: it gives you the package, and you upload it, since that
   puts the course in front of students.

You enter every secret yourself, straight into the dashboard that needs it.
Don't paste one into the conversation.

## How it fits together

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

Then, before you announce it:

- [Try everything as a student](../students/launch.md)
- [How Students Will Work](../students/), if you want more than the portal's page

Later:

- [Serving several courses from one portal](./courses.md)
- [Upgrading a portal](./upgrade.md), including backing up the database
