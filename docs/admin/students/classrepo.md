---
title: The Public Course Repo
parent: How Students Will Work
nav_order: 1
has_children: false
---

# The Public Course Repo

Your course is in a **private** repository, because it has the solutions. Labs, and answers in students' own files, need a second one that is **public**: students get
their starting files from it. If your class already has a public repo, for its website or notebooks, use that. Students know it as the **course repo**, and
their own as the **work repo**.

You need none if students only type answers on the portal.

## Who has which repo

| Repo | Whose | Visible to | What is in it |
|---|---|---|---|
| `mycourse-soln` | Yours | You and your TAs | Units, rubrics, solutions. You and the agent work here |
| `mycourse` | Yours | **Everyone** | The **course repo**. What students start from, and anything else for the class |
| `mycourse-work-template` | Yours | **Everyone** | [The template](../buildcourse/starter.md) that students copy, if you offer the agent |
| `mycourse-work` | Each student's | That student | Their **work repo**, with their answers and grades |
| `my-portal` | Yours | You | What Render runs |

The names are up to you. In [Your Workspace](../gettingstarted/workspace.md), the first one is called `robotics`.

## What goes in it

LLM Grader's commands write into your copy of it, from the private repo:

- for a unit with typed questions, one small file: `responses.xml`, with the questions' names
- for a [lab](../buildcourse/labs.md), its starting files, checks, questions and rubric

Slides, notes, notebooks and the class website are yours to add.

{: .warning }
**Never copy a unit's XML into it.** It has the solution and the rubric, and what you push stays in the repo's history. Use the commands, which leave
those out and stop if a line of a lab's solution would be published.

## Ask the agent

> Make a public repo for the class, beside this one, and set it up for students' own files.

## Where it stops for you

1. **Before it creates the repo** on GitHub.
2. **Before it publishes a unit**: you see the list of files.
3. **At the push**, which is yours.

## Doing it by hand

**1. Make it.** On GitHub, create a **public** repository, and clone it beside the private one:

```
repos/
  mycourse-soln/     private
  mycourse/          public
```

**2. Add the students' tool** to its `requirements.txt`, so that students get it with the class's other packages:

```
llmgrader-lab>=0.8
```

**3. Name the course and the portal** in the private repo's `llmgrader_config.xml`:

```xml
<course>
  <course_id>mycourse</course_id>
  ...
  <portal>https://your-portal.example.com</portal>
</course>
```

**4. Say where the public repo is.** The commands need its folder:

- **Without a course MCP,** add `--public ../mycourse` to `llmgrader_publish_lab`, and `--repo https://github.com/you/mycourse` to
  `llmgrader_publish_starter`.
- **With one,** they read it from `<code repo="..." root="...">` in [`llmgrader_mcp_config.xml`](../mcp/sources.md), and you add nothing.

Next: [Answers from Students' Own Files](../buildcourse/local.md).
