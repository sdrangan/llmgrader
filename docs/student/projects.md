---
title: Have a Project Graded
parent: Student Guide
nav_order: 7
has_children: false
---

# Have a Project Graded

Some questions ask for a whole project, such as a plan or a program in a GitHub repository. The question says what to give:

- **A link to your repository.** Make one just for the project, and keep your answers to other questions out of it. You can add notes, such as "the results are in
  `docs/results.md`". If the page has a **Private repositories** button, the repository can be private: [save a token for it](./private.md) first. If it has none,
  the repository has to be public, and you need an OpenAI key.
- **A list of files.** Then it works like a [lab](./lab.md), or [upload the files on the portal](./files.md).
- **Text,** such as a plan. Answer it like any other question.

| You work | How to answer with a link |
|---|---|
| On the portal | Paste it in the answer box, and press **Grade** |
| In your work repo | Put it in `<link>` in the unit's [`responses.xml`](./local.md#write-your-answers) |
| With an agent | Say "The link to my project is ..., grade it" |

From your work repo or an agent, the repository has to be public for now. For a private one, use the portal.

**After a push,** the feedback names the commit that was graded, if the page has a **Private repositories** button. If it has none, wait about 5 minutes before you
have it graded: GitHub can give the grader older files until then.

**If the answer links to several repositories,** start a line with `Repository:` and the link to yours.

For example, the hardware design class at NYU has students develop a project plan with an AI tool, and improve it with the grader's feedback, in an
[AI-based workflow](https://sdrangan.github.io/hwdesign/docs/projects/ai_workflow.html).
