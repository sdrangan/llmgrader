---
title: LLM Grader
nav_order: 1
has_children: true
---

# LLM Grader

**LLM Grader grades the work that ordinary autograders can't: derivations, sketches, code,
plots, handwritten exams, and projects in a GitHub repository.**

- **Your rubric decides.** You say what earns each point. Every grade shows the points for
  each rubric item, and why.
- **Tested like software.** Write down sample answers and the scores they should get, and
  rerun them whenever you change a rubric or a model.
- **Built with an AI agent.** Describe the problem you want. The agent drafts the question,
  solution, figures and rubric, and you approve them.
- **Works with Gradescope.** Homework scores and exam feedback go into the gradebook you
  already use.

Students get feedback in seconds, and can study the course with their own AI. LLM Grader is
[free for teaching and research](https://github.com/sdrangan/llmgrader/blob/main/LICENSE), and costs a few cents an answer on your own API key.

<img src="./images/home/term_flow.svg" alt="A term with LLM Grader: build the course with an agent, homework and labs on the portal with instant feedback, students study with their own AI, a handwritten exam graded against your rubric, and every grade in Gradescope; analytics loop back to the next term's rubrics" width="100%">

---

## What you can do with it

### Build your course with AI

Describe the problem you want. An agent such as Claude Code drafts the question,
the worked solution, the figures and the rubric in LLM Grader's course format,
checks them, and builds the course. It can even have an AI take your exam blind
before your students do, to find the questions that read ambiguously and the
rubric items that grade the wrong way.
[An example dialogue](./overview/buildwithai.md) ·
[agent skills for instructors](./admin/gettingstarted/agent.md)

### Give homework with instant feedback

<img src="./images/overview/hw_attempt1.png" alt="The LLM Grader portal grading a logistic regression answer: 6.5 of 10, with feedback on each rubric item" width="560">

Students answer on the portal, typing their work or attaching a photo of it, and
get feedback on every rubric item in seconds. Then they fix their work and try
again, as many times as they need. They can also work in files of their own, or ask an agent
such as Claude Code to take them through a unit, with the same grader.
[An example, two attempts](./overview/homework.md) · [four ways for students to work](./student/)

### Grade labs and coding projects, not only answers

<img src="./images/labs/notebook_graded.png" alt="An excerpt of a student's notebook, lab.ipynb: a loop that calls gaussian_kde with bw_method set to each width, and the three density plots it makes, spiky, smooth and one wide blob. Below it, the grade: Partial, 3 of 4. The code gets 1 of 2, because bw_method is a data-dependent factor and not the kernel's standard deviation. The plots get 2 of 2" width="560">

**New.** Students write programs or notebooks, make plots on their own computer, and hand in
the folder, or a link to it on GitHub. Tests that you write tell them at once when a
number is wrong. Then the grader reads the code *and looks at the plots*. Above, the plots
look right and get full credit. But in SciPy, `bw_method` is not the width that the question
asks for. The instructor's test flagged the number, and the grader found the reason in the
code. Your tests do run the student's code, on the student's own computer. The portal itself
never runs it, so there is no sandbox to set up.
[An example lab](./overview/labs.md) · [write your own](./admin/buildcourse/labs.md)

### Let students study with their own AI

<img src="./images/home/mcp_chat.png" alt="A student asks Claude about the crossbar timing problem in Unit 9 and gives their attempt. Claude reads the course, says A and B are right, and points out that C's master is still busy at cycle 100, asking a question instead of giving the answer" width="560">

Students connect the assistant they already use, such as Claude, ChatGPT or
GitHub Copilot, to the course. Their assistant can then open your problems, read
the rubric they are graded against, check a worked solution, and find where a
topic is taught, down to the slide. Above, a student's assistant reads the
problem, finds the step that went wrong, and asks a question rather than giving
the answer, because the course asks it to. There is no tutor to build and no
model to pay for: the reasoning runs on the student's own assistant.
[The course MCP](./overview/mcp.md)

### Grade handwritten exams

<img src="./images/gsexams/mock_scan_page.png" alt="A scanned handwritten exam page: a sketched region and the integral worked out" width="280">
<img src="./images/gsexams/review_card.png" alt="The grade card for that page: 7 of 10, with the evidence for each rubric item" width="280">

Scan the papers into Gradescope as usual. LLM Grader grades every answer,
sketches included, against your rubric, and you review every grade before
students see it.
[A worked example](./overview/paperexams.md)

### Keep Gradescope as your gradebook

<img src="./images/overview/gs_homework_flow.svg" alt="Homework scores into Gradescope: the student answers on the portal, downloads a signed submission and uploads it to a Gradescope programming assignment" width="560">

Homework scores and exam feedback both reach Gradescope as signed submissions,
checked by an autograder that calls no model. Grades stay where your course
already keeps them, and with signing on, a student cannot upload a score of
their own making.
[Homework and exams in Gradescope](./overview/gsexams.md)

### Learn from every attempt

Every homework attempt is kept in a database, without names: the answer, the
feedback, each rubric item's result, and the version of the rubric that graded
it. Queries in the browser show which problems take the most tries and which
rubric items students miss most; the course MCP's log shows which problems and
slides students' assistants open. Each term's rubrics come out sharper than they went in.
[Analytics](./analytics/) · [under the hood](./overview/architecture.md)

---

## In use

The [live portal](https://llmgrader-e6o7.onrender.com/) has graded **more than 10,000
answers**.

- [**Introduction to Hardware Design**](https://sdrangan.github.io/hwdesign/docs/), an MS
  course at NYU for students with no prior hardware background, has used LLM Grader for two
  semesters. In Fall 2026 that meant homework on the portal all term, the course MCP for
  study, and a handwritten final of 26 exams graded and reviewed this way. It is also part
  of the course's
  [AI-driven project workflow](https://sdrangan.github.io/hwdesign/docs/projects/ai_workflow.html).
- [**Introduction to Wireless Communications**](https://sdrangan.github.io/introwireless/docs/),
  a graduate course at NYU, will use it in Spring 2027.

## Start here

- **See it work:** [a handwritten exam, graded](./overview/paperexams.md).
- **Understand it:** the [Overview](./overview/): how it works, privacy,
  academic integrity.
- **Let your agent set it up.** Give a coding agent such as Claude Code this:

  > Read https://sdrangan.github.io/llmgrader/docs/ and the administrator guide
  > it links to. Install LLM Grader, install its agent skills in my course
  > repository, and help me write one problem from my course as a unit file,
  > with a worked solution and a rubric. Stop before anything that costs money
  > and tell me the estimate.

---

## The documentation

- [**Overview**](./overview/): how LLM Grader works, privacy and academic integrity
- [**Student Guide**](./student/): four ways to work (the portal, your own repo, your repo with an agent, a chat), and Gradescope
- [**Administrator Guide**](./admin/): building, deploying and running a course
- [**Analytics**](./analytics/): the grading and MCP usage databases
- [**Developer Guide**](./developer/): working on the `llmgrader` code

## Open to teaching and research

LLM Grader is early-stage, evolving quickly, and intentionally open. It is meant
for instructors, researchers and developers who want to explore how LLMs reason
about engineering problems, how to build reproducible AI-native assessment, and
how AI feedback fits into students' learning. Contributions, critiques and
experiments are all welcome.

LLM Grader is developed by
[Sundeep Rangan](https://wireless.engineering.nyu.edu/sundeep-rangan/), Professor
of Electrical and Computer Engineering at NYU and Director of NYU Wireless.
