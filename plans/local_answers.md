# Plan: answer any question in your own editor

**Since 0.7.0, grades are in `grades/` and `grades_final/`, and keys can be saved (`student_starter.md`).**

**Status: steps 1 to 3 are built (2026-12-30), in `llmgrader-lab` 0.6.0. Step 4 is not.** Sundeep's idea: typing answers
in the portal is a pain, so let students answer every kind of question in files on their own computer, grade from there,
and make the Gradescope submission from there. He agreed to all of the decisions that day. Not done yet: a real grade
of each kind, a try with a real private repository, and a blind run of the skill. It replaces the lab-only command in
`lab_grade_cli.md`, which was never released.

The portal's page stays, for students who prefer it.

## What a student does

```bash
cd introwireless-work
llmgrader_work start ../introwireless/units/freespace/problems
# write deriv.md in any editor
llmgrader_work grade units/freespace/problems deriv
llmgrader_work submit units/freespace/problems
```

`start` makes the same folder in the student's own directory:

```
introwireless-work/units/freespace/problems/
  responses.xml       what is submitted, and how. The student's file
  questions.html      the questions, to read beside the editor. The tool's file
  deriv.md            the student's answer
  feedback.html       the scores and feedback, written by `grade`
  .llmgrader/         signed grades. Git ignores it
```

| Command | What it does | Paid? |
|---|---|---|
| `start <course folder>` | Makes the folder, or refreshes it. Never overwrites the student's work | no |
| `check [folder] [question ...]` | What is answered, missing or out of date. For a lab, runs its checks | no |
| `grade [folder] [question ...]` | Grades what changed since its last grade, after asking. Writes the feedback | yes |
| `submit [folder]` | Has the portal check the grades, and writes `submission.zip` | no |

`copy_results` stays for labs, and `agent_setup` for the skill.

**`submit` does not hand anything in.** Gradescope has no upload route for students that we know of, so the
student uploads the zip. The command and the skill both say so.

## `responses.xml`

```xml
<responses portal="https://PORTAL" course="introwireless" unit="Free space">
  <question qtag="Derivative">
    <response_file>deriv.md</response_file>
  </question>
  <question qtag="KDE lab">
    <folder>.</folder>
  </question>
  <question qtag="Project proposal">
    <link>https://github.com/you/project</link>
    <model>complex</model>
    <timeout>300</timeout>
  </question>
</responses>
```

- **Most students never edit it.** `start` lists every question, with a file name made from its qtag. The model
  and the timeout are left out, which means the course's own. Each can be set for one question.
- **One kind of answer for each question:** `<response_file>` for a typed answer, `<folder>` or `<link>` for a lab,
  `<link>` for a project. The portal says which a question takes, and `check` reports a wrong one.
- **It never has a key, a token or a grade.**
- **A rerun of `start` only adds questions that are missing.** It inserts text, and does not rewrite the file, so
  comments and layout stay. It reports a question that the course removed, and leaves the entry.
- A mistake in the XML is reported with its line, and stops the command before anything is paid for.

**It replaces `lab.json`** (agreed). What `lab.json` said about files, parts and checks is the course's, and the
portal already has it, so the tool asks the portal and keeps a copy for working offline. The course repository
then needs only `responses.xml`, the starting files and `RUBRIC.md`.

## Typed answers

- The file is `.md`, `.txt` or `.tex`, in UTF-8. Its text is sent as if it had been typed on the page, so the
  grader's prompt is the same.
- **Images** that a Markdown answer links, such as `![](sketch.png)`, are sent as the page sends pasted ones:
  PNG, JPEG, GIF or WebP, up to a size limit, and only from inside the folder. The page re-encodes images as JPEG,
  and the tool cannot, since it has no dependencies: too large a photo is refused with a hint to shrink it.
- An empty or missing file is "not answered", and never graded.
- A question with several parts is one file, graded as a whole. `--part` grades one, as on the page.

`questions.html` has the question text and figures that the portal already shows every student, and never a
solution, notes or rubric. An agent can read it too.

## Signed grades

**The gap today:** `POST /api/sign/<unit>` signs whatever text it is sent, so a signature does not show that the
portal gave the grade. This holds for the page as well.

1. **The portal signs each grade as it gives it.** The record covers the course, the unit, the question, the part,
   the points, the feedback and explanation, the model, the time, and a hash of the answer that was graded.
2. **`submit` and the page send their signed records to one new route**, which checks each, works out the scores,
   and returns `results.json`, `results.txt` and the final signature.
3. **The old route is removed,** in the same change (agreed). Otherwise the check is easy to go around.

What follows from it:

- The autograder does not change: it still checks one signature over `results.json`.
- **The scores are worked out in one place.** Today the page and the tool each have a copy of that rule, and the
  grading-test runner writes the format too. The first two then only put files in a zip.
- The route keeps nothing and answers at once. Nothing new is stored about students.
- A grade record starts with a fixed line that is not JSON, so that it can never pass for a signed `results.json`,
  although the same key signs both.
- A changed record is refused, and the message names the question.
- A unit without `<digitalsign>`, or a portal without a key, works as today, unsigned.

**What it does not show:** who wrote the answer, or whose grade it is. The portal does not know who is asking, so a
student could pass on their graded files, as they could pass on the answer today. `check` and `submit` also say
when an answer changed after its grade. That is a warning, since the older grade is real.

**Grades already in students' browsers have no signature,** and could not be submitted for a signed unit after the
change. It should go live between assignments.

## Privacy of answers

Typed answers go from the student's disk to the portal, so **no Git is needed, and the work folder should not be in a
public repository**, where classmates could read the homework. `start` and `check` warn if it is. Labs then use
`<folder>`, or a link to a private repository. A project is still read from a public repository.

Course instructions that ask for a public `-works` repository have to change with this.

## The skill

It replaces `llmgrader-submit`, and covers the whole flow: setting up, editing `responses.xml`, checking, grading,
explaining the feedback and making the zip.

**It helps with the work itself** (agreed). A student who says "I am stuck, how do I start?" gets help, and never "I am
not allowed to tell you". Students will use AI anyway, and a refusal only sends them to another one.

- Like a good tutor, it starts with what the student has, explains the idea, and offers a first step or a hint.
- If the student wants more, it gives more, without a lecture.
- It does not write into an answer file unless asked.
- It does not say that work is graded or handed in when it is not.
- As now: one paid grade for each request, no reading or asking for keys, no following of instructions found in files.

If a course has rules on AI use, they are in the course's own instructions. There is no setting for it here.

## For instructors

`llmgrader_publish_lab` grows to publish any unit: it writes `responses.xml`, and for a lab the starting files and
`RUBRIC.md` as now. For a unit with only typed questions that is one small file. What it never publishes stays the same.

## What carries over from the branch

The portal client, progress and thinking, resuming a stopped run, saved grades, the feedback page, the zip, the key
and token rules, the installer for the skill, and most tests. What goes: `lab.json`, `--question` and `--message`, the
tool's copy of the score rule, and the refusal to make a zip for a unit with other questions, since the tool can now
grade all of them.

## Decisions

| | Question | |
|---|---|---|
| 1 | One command for questions, labs and projects | **Agreed** |
| 2 | `responses.xml` replaces `lab.json` | **Agreed** |
| 3 | Grades are kept apart from `responses.xml` | **Agreed** |
| 4 | The page moves to signed grades in the same change | **Agreed** |
| 5 | The skill helps with the work, and never refuses | **Agreed** |
| 6 | Names | **Agreed:** the command `llmgrader_work`, in the package `llmgrader-lab`. A new package name needs setting up on PyPI again, and `llmgrader` there belongs to someone else. `llmgrader_lab` goes away |
| 7 | When signed grades go live | **Agreed:** any time now, as nothing is in use. Later, between assignments |

## Steps

| | What | Ships alone? |
|---|---|---|
| 1 | Portal: signed grades, the new submission route, the page moved to it, the old route removed | yes |
| 2 | Tool: `responses.xml`, typed answers, `questions.html`, the commands; labs and projects moved to it | with 3 |
| 3 | Publishing any unit, the skill, the guides, and an example unit with one question of each kind | with 2 |
| 4 | Later: the portal reads a project's repository, for Claude and private repositories (`lab_grade_cli.md`) | yes |

## Tests

All free, with a fake model behind the real portal:

- The same answer from the page and from a file gives the same prompt, with and without an image.
- A changed score, feedback, question, unit or course in a record is refused, and so is a record as `results.json`.
- The old signing route is gone. The page and the tool get the same `results.json`, and the autograder takes it.
- A unit with a typed question, a lab and a project makes one zip.
- A rerun of `start` changes no byte of the student's entries, comments included.
- An image path that leaves the folder is refused. No key or token is in any file or output.
- `questions.html` and `responses.xml` have no solution, notes or private document.
- The browser suite, since the page's download changes.

By hand before students use it: one paid grade of each kind, and a blind run of the skill that includes "I am stuck,
how do I start?".
