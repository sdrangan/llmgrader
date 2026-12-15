---
title: LLM Grader
nav_order: 1
has_children: true
---

# LLM Grader

LLM Grader is an open‑source, AI‑native autograding engine designed for modern engineering education. It brings together structured problem definitions, model‑driven reasoning, and optional tool‑augmented evaluation (including Python execution and web‑search‑assisted verification) to create a grading workflow that is fast, transparent, and deeply extensible.

<img src="./images/homepage.jpg" alt="Homepage screenshot" width="600">

---

### What LLM Grader Aims to Solve
Traditional autograders work beautifully for programming assignments but struggle with engineering reasoning: multi‑step derivations, design tradeoffs, approximations, and open‑ended justification. LLM Grader is built for exactly these cases. It treats grading as a *dialogue with the student’s reasoning*, not just a comparison against a reference output.

The system is intentionally lightweight — a small core that instructors can understand, modify, and extend — but powerful enough to support real courses today.

---

### Study With Your Own AI: the Course MCP

LLM Grader also publishes each course as an **MCP server** that students connect to **the AI assistant they already use** — Claude, ChatGPT, GitHub Copilot. Their assistant can then list the course's problems, open one with its figures, read the rubric it is graded against, check the worked solution, and find where a topic is taught in the lecture slides, showing the student the slide itself.

There is no tutor chat built into the portal, and nothing for the course to pay for: the reasoning runs on the student's own assistant, and the course provides what no AI vendor can — *this* course's material. Read [why the course MCP takes this approach](./overview/mcp.md), how students [connect their assistant](./student/mcp.md), and how instructors [publish a course](./admin/mcp/overview.md).

---

### Grading Handwritten Paper Exams Through Gradescope

Students write a paper exam by hand, with derivations, sketches and arrows across the page. You scan it into Gradescope as usual. LLM Grader removes the cover pages, finds each problem's pages, grades every answer against your rubric, and returns each student a card with their score and feedback on every rubric item, through a Gradescope assignment. You review every grade first, and tune the rubric on a few exams before grading the class. Grading costs about 2 cents per exam and problem.

See [a worked example](./overview/paperexams.md): a double integral whose sketch is graded from the drawing, and the card the student receives. [Gradescope integration](./overview/gsexams.md) shows how the scans and the feedback move between the two systems.

---

### Core Capabilities

- **A course MCP for students' own AI assistants**: problems, rubrics, worked solutions and lecture slides, published for the assistant the student already uses rather than through a built-in tutor.  
- **Structured problem definitions** that capture instructor intent, reference solutions, rubrics, and grading notes across engineering domains.  
- **Grading of handwritten paper exams** scanned into Gradescope, with the feedback returned through Gradescope.  
- **Agent-assisted course building** through agent skills that run in a coding agent such as Claude Code: drafting questions and rubrics, validating them, and running the exam grading steps, stopping for the instructor before anything costs money or reaches students.  
- **LLM‑based evaluation** of student reasoning using OpenAI models, with optional tool‑assisted checks (Python execution, numeric verification, and web‑search‑augmented fact checking).  
- **Flexible scoring logic** that instructors can customize, inspect, and iterate on.  
- **Testable grading**, using a software unit‑testing methodology: instructors author trial solutions alongside their questions, declare the outcome each one should receive, and re‑run the whole suite from the command line to confirm that a rubric edit — or a new model — still grades the course the way they intended.  
- **Seamless export to Gradescope**, including a standalone autograder that requires no LLM calls during grading.  
- **Transparent, inspectable grading traces** so instructors can see *why* the model awarded points.
- **Tool‑augmented evaluation**, including web‑search‑based retrieval of external artifacts (e.g., student GitHub repos, hosted figures, or reference materials) and, in the near future, optional Python execution for numeric checks.
- **Privacy-by-design architecture** that ensures grading records are never linked to student identities. User interactions are pseudonymized via ephemeral session IDs, and high-stakes grade records remain exclusively within your university-approved LMS.

---

### Documentation Sections

The documentation is organized into four main sections:

- [**Overview**](./overview/) for describing the architecture or how LLM grader works and key features
- [**Student Guide**](./student/) for answering questions and using the portal
- [**Administrator Guide**](./admin/) for instructors for course setup, deployment, authoring, and operations
- [**Analytics**](./analytics/) for grading and system visibility
- [**Developer Guide**](./developer/) for contributors working on the `llmgrader` codebase and tooling


---

### Research‑Driven and Open Source
LLM Grader is early‑stage, evolving quickly, and intentionally open. It is designed for instructors, researchers, and developers who want to explore:

- How LLMs reason about engineering problems  
- How tool‑augmented models change grading reliability  
- How to build reproducible, AI‑native assessment pipelines  
- How to integrate LLM feedback into student learning loops  

Contributions, critiques, and experiments are all welcome.

---

### People
LLM Grader is developed by [Sundeep Rangan](https://wireless.engineering.nyu.edu/sundeep-rangan/), Professor of Electrical and Computer Engineering at NYU and Director of NYU Wireless.

---

### Try It in a Real Course

The tool is currently being piloted in [**Introduction to Hardware Design**](https://sdrangan.github.io/hwdesign/docs/), an entry‑level MS course at NYU for students with no prior hardware background. Students use the grader to iterate on their solutions in a *try → grade → improve* loop, receiving immediate, model‑driven feedback.  It is also being used
as a part of new [AI-driven project workflow](https://sdrangan.github.io/hwdesign/docs/projects/ai_workflow.html).

You’re invited to explore the grader, test the examples, and share your thoughts — especially what feels promising and what still needs work.