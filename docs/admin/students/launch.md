---
title: Before You Announce It
parent: How Students Will Work
nav_order: 4
has_children: false
---

# Before You Announce It

Do one question of the first unit as a student would, all the way to Gradescope. It takes about half an hour, and finds most of what would otherwise
fill your inbox. It costs a few cents.

## The portal

Use a private browser window, so that you are not signed in as the admin.

- [ ] The course's address opens: `https://<portal>/c/<course_id>/`. It is the one that you will give to students.
- [ ] The first unit is listed, its required questions are marked, and the math and figures show.
- [ ] Save an API key under **File → Preferences**, and grade a right answer and a wrong one. The feedback makes sense.

## Gradescope

- [ ] The [assignment](../gradescope/gradescope.md) exists, and its points match the unit's required questions.
- [ ] Download the submission from the portal's dashboard, and upload it under **Configure Autograder → Test Autograder**. The score is the same as on the portal.
- [ ] Grades are published, so that students see their score at once.

## Students' own files, if you offer them

Start in a new folder, and use only what you will give to students.

- [ ] Get the class repo, and copy the template into a private repo of your own.
- [ ] Start the unit, answer one question, and have it graded. With an agent, say "I would like to start the unit 1 problems".
- [ ] Make the zip, and test it on Gradescope as above.
- [ ] For a lab, get the starting files, and check that no solution is in them.

## Chat, if you offer it

- [ ] Connect your own assistant as [the student page](../../student/mcp.md) says, and ask about a question.

## What to tell students

> **Homework in this class** is graded with LLM Grader. You get feedback at once, and can improve your answer as often as you like.
>
> 1. Read the Student Guide, and choose how you want to work: https://sdrangan.github.io/llmgrader/docs/student/
> 2. Get an API key from OpenAI or Anthropic. You pay for your own grading, usually less than a cent for a question.
> 3. The course is at: *(the portal's address)*
> 4. The class repo, and the template for your own private repo: *(their addresses, if you offer them)*
> 5. A grade is not a submission. Upload your file for each unit to Gradescope by the due date.
>
> **Using AI:** *(your rules)*

The AI rules matter most if you offer the agent. It helps students who are stuck and has work graded, and knows of no limit unless you write one: here, and in the
[template](../buildcourse/starter.md)'s `README.md` and `CLAUDE.md`.
