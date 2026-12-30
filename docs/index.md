---
title: LLM Grader
nav_order: 1
has_children: true
has_toc: false
---

# LLM Grader

**Students practice with any AI they like. Then they show what they know on paper. LLM Grader grades both on your rubric.**

It reads the work that ordinary autograders can't: derivations, sketches, code, plots and handwritten exams. Students get
feedback in seconds and try again as often as they like, on a web page, in their own files, or by talking to their own AI.

LLM Grader is [free for teaching and research](https://github.com/sdrangan/llmgrader/blob/main/LICENSE), and costs from a
fraction of a cent to a few cents an answer, on your own API key or each student's.

<img src="./images/home/term_flow.svg" alt="A term with LLM Grader: build the course with an agent, homework and labs with instant feedback, students study with their own AI, a handwritten exam graded against your rubric, and every grade in Gradescope; analytics loop back to the next term's rubrics" width="100%">

---

## What it does

<style>
.feature { display: flex; flex-wrap: wrap; gap: 0.5rem 1.5rem; align-items: flex-start; margin: 1.75rem 0; }
.feature > p { flex: 0 0 280px; margin: 0; }
.feature > p img { display: block; width: 280px; height: 178px; object-fit: cover; object-position: top left; border: 1px solid #d0d7de; border-radius: 6px; background: #fff; }
.feature > p img.whole { object-fit: contain; object-position: center; }
.feature > div { flex: 1 1 300px; min-width: 0; }
.feature h3 { margin-top: 0; }
</style>

<div class="feature" markdown="1">
<img src="./images/overview/hw_attempt1.png" alt="The LLM Grader portal grading a logistic regression answer: 6.5 of 10, with feedback on each rubric item">
<div markdown="1">

### Feedback in seconds, on your rubric

You say what earns each point. Students type their work or attach a photo of it, and see the points for each rubric item, and
why. Then they fix their work and try again.

[One problem, two attempts](./overview/homework.md)

</div>
</div>

<div class="feature" markdown="1">
<img src="./images/home/ways_to_work.svg" alt="A student answers on the web page, in their own files, or by talking to their own AI agent. All three go to one grader, with your rubric" class="whole">
<div markdown="1">

### Students choose how they work

**New.** They can answer on the web page, in files of their own, or by asking an agent such as Claude Code to take them
through a unit. The questions, the rubrics and the grader are the same.

[How students work](./overview/waystowork.md) · [a unit with an agent](./student/claude.md)

</div>
</div>

<div class="feature" markdown="1">
<img src="./images/home/mcp_chat.png" alt="A student asks Claude about a timing problem and gives their attempt. Claude says which part is right, and asks a question about the part that is not">
<div markdown="1">

### A study partner that knows your course

Students connect the AI they already use, such as Claude or ChatGPT, to your problems, rubrics, solutions, slides and code. It
can say where a topic is taught, down to the slide. There is no tutor to build, and the course pays nothing for the chat.

[The course MCP](./overview/mcp.md)

</div>
</div>

<div class="feature" markdown="1">
<img src="./images/home/guide_ai.svg" alt="The instructor's file agent_guidelines.md says: if the left cluster isn't tilted, first ask what the 0.4 in its covariance means. The student's agent then asks that question" class="whole">
<div markdown="1">

### Guide how their AI helps

**New.** You know what students should struggle with, and which mistake half the class makes. Write it in a page of plain text, and the
student's agent follows it: what to let them try first, and what to ask before it gives a hint.

[Your guidelines, their AI](./overview/guideai.md)

</div>
</div>

<div class="feature" markdown="1">
<img src="./images/home/lab_steps.svg" alt="A lab in four steps: draw the points, plot them, estimate the density, and find the best width. The first two are done, and the third is marked Next. Each step has a check, or a plot that the grader looks at" class="whole">
<div markdown="1">

### Labs with many steps

**New.** Take students through a real project, one step at a time: write code, run a simulation, capture data from hardware. Your checks catch a mistake before the next step
builds on it. Then the grader reads the code *and looks at the plots*. It all runs on the student's own computer.

[An example lab](./overview/labs.md)

</div>
</div>

<div class="feature" markdown="1">
<img src="./images/gsexams/mock_scan_page.png" alt="A scanned handwritten exam page: a sketched region and the integral worked out" style="object-position: 0 22%">
<div markdown="1">

### Handwritten exams

This is where students show what they can do alone. Scan the papers into Gradescope as usual. LLM Grader grades every answer,
sketches included, on your rubric, and you review the grades before students see them.

[An exam, graded](./overview/paperexams.md)

</div>
</div>

<div class="feature" markdown="1">
<img src="./images/overview/build_solution.png" alt="A question on double integrals and its worked solution, with the region drawn as a shaded triangle" style="object-position: 0 50%">
<div markdown="1">

### Build and test your course with an agent

Describe the problem you want, or start from your old homework. The agent drafts the question, solution, figures and rubric, and
you approve them. Before students see it, sample answers show whether the rubric gives the scores that it should.

[An example dialogue](./overview/buildwithai.md) · [testing a rubric](./admin/buildcourse/gradetests.md)

</div>
</div>

<div class="feature" markdown="1">
<img src="./images/overview/hw_dashboard.png" alt="The Dashboard: a student's score on each problem of a unit, and a button to download the submission" style="object-position: top right">
<div markdown="1">

### Grades in Gradescope, and data to improve

Homework scores and exam feedback go into the gradebook you already use, signed so that students can't edit them. Every homework attempt is kept
without a name, so you can see which problems take the most tries and which rubric items students miss.

[Gradescope](./overview/gsexams.md) · [analytics](./analytics/)

</div>
</div>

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
- **Decide if it fits your course:** the [Overview](./overview/), with what is proven, what is new, and what it can't do.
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
