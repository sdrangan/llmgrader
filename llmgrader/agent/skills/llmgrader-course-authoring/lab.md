# Writing or revising a lab

A lab is a file submission with starting files, checks, reference documents or
parts. Read [files.md](files.md) first: the files, where they may come from, and
how to ask about them. The portal reads the files the lab lists, and a model
grades them on the rubric. The portal runs nothing, but the lab can have checks that run on the
student's computer. The goal is a lab whose rubric says which file
settles each item, with reference documents that show the grader a right answer.

The manual is two pages: `docs/admin/buildcourse/labs.md`, with a lab worked through,
and `docs/admin/buildcourse/labformat.md`, with each piece described. For a lab in steps, read
`docs/admin/buildcourse/labsteps.md` too: it is what the instructor follows, prompt by prompt. Everything
in [question.md](question.md) about solutions, rubrics and grading notes applies here too.

## 1. Gather the instructor's material

Ask for a working solution and the plots it makes. Look at each plot. If there is
no solution yet, offer to write one, in the library the course uses, and run it to
make the plots. Look at how the course's other labs are laid out, and follow that.
A usual layout is `labs/<lab>/` with `<lab>.xml`, `plots/`, `soln/`, `tests/` and
`students/` in it.

Never take material from a student's submission.

## 2. Stop 1: agree on the lab before writing files

Propose, in one message:

- the parts and points, and what each asks. **Suggest a question for each part**
  (`labformat.md#a-lab-in-parts`), so that students get feedback on part 1 before part 2. If one
  program and one run serve every part, suggest one question with several parts instead
  (`labformat.md#one-question-with-several-parts`): students can still grade one part early;
- **a few checks for each part** (`labformat.md#checks-that-run-the-students-code`), if a program can
  tell a wrong answer: what each looks for, and what it tells the student;
- **one program, or steps** (`labformat.md#a-lab-in-steps`). Suggest steps for a lab of several parts, one with a slow or a hardware
  step, or one where students need to know early that something is wrong. Suggest one program for a short lab, or if
  students are to design the program themselves or use a notebook. For steps, propose a table as in `labsteps.md#step-2-divide-it-into-steps`, by the rules there: what the student does,
  the class and method that the lab then runs, and what the check after it looks at. Ask which mistakes students usually make;
- **the files that students submit**, with their exact paths
  (`labformat.md#the-files-students-submit`). Ask for each plot as a file: a notebook is read
  without its saved outputs. Offer `alt="lab.ipynb"` if notebooks are fine;
- **the sources**, and which one to recommend ([files.md](files.md#1-ask-once-in-one-message));
- **the reference documents, and the `mcp` level of each**
  (`labformat.md#reference-documents`): the level is the instructor's decision. Suggest
  `open` for a plot students may compare with, `tutor` for expected numbers, and
  `private` for code. If the instructions are pages of the public course repository, suggest
  `repo="course"` (`labformat.md#pages-of-the-course-website`), and never copy them;
- **what students start from**, file by file (`labformat.md#what-students-start-from`): a
  skeleton of the solution, a whole helper or data file, or nothing. For a
  skeleton, say which parts are left out and what the `TODO` says for each;
- **the solution's level** (`labformat.md#the-solutions-level`). Say that a student's
  assistant can read it unless it is `mcp="private"`, and that it can read the
  rubric and the grading notes too, unless they are hidden until grading
  (`docs/admin/buildcourse/rubrics.md#hiding-the-rubric-until-grading`);
- the rubric, one line per item, with the file that settles it;
- the model tier: `standard` unless there is reason for another.

Wait for the instructor.

## 3. Draft

Write the unit as `labformat.md#the-files-students-submit`, `labformat.md#reference-documents` and
`labformat.md#pointing-to-files-in-the-rubric` show. Write every rubric item in the shape of
`labformat.md#a-clear-item`: the file that settles it, what earns each score, and what is not judged.

- `<documents>` comes first in `<unit>`, and `<submission>` goes in the
  question, after its text.
- Point to files with `<doc ref="..."/>` and `<file ref="..."/>`, never by a bare
  name. A question sends the grader only the documents it refers to.
- **Say what settles the item.** For a plot: "Judge the plot itself, not what the
  code should produce". For a method: name the code, and award 0 for a wrong
  method even if the plot looks right.
- **Say what may differ**: seeds, colors, axis limits, libraries, notebooks.
- Give ranges for numbers that depend on the seed. Get them by running the
  solution with several seeds, not by guessing.
- The question text gives students everything they need: values, what each plot
  must show, and which libraries they may use. The page lists the files itself, so
  don't repeat the list.
- In one question with several parts, give each `<file>` and `<check>` the `part` that uses it,
  and none to what every part uses, such as the program.
- Never put a document under the config's `<assets>`. Those are public.

**Skeletons** (`labformat.md#marking-a-solution`). Mark the instructor's own solution where it
stands, and don't make a second copy for students. Change nothing else in it, and
run it again to see that it still works. Leave the imports, the file names and the
axis set-up in, so that students' plots land where `<submission>` wants them.
Put a `TODO` before each block that says what to compute and the names to use, and
not how. The skeleton is generated, so never write one by hand.

**Checks** (`labformat.md#checks-that-run-the-students-code`). In a lab with parts, the code writes
to `results/`, and `<submission>` asks for `results_final/`.

- Test a property that every right answer has, whatever its library or seed. Students can
  read `checks.py`, so never put the answer in it, or a line of the solution.
- Name the variables that the checks use in the question and in the starting file.
- Write each note for a student who is stuck: what was found, and what was expected,
  rounded.
- **Run the solution with about a hundred seeds**, and widen any check that fails a right
  answer.
- In the rubric, point to a check as evidence, with the file that decides. Never give
  points for a check alone.

**A lab in steps** (`labformat.md#a-lab-in-steps`, and `example_repo/labs/kde_steps` in the LLM Grader repository).

- One class for each part, in a file of its own. Students write methods with no arguments, and keep variables in `self`.
- Divide it as `labsteps.md#step-2-divide-it-into-steps` says, with each check before the plot of what it looks at.
- One `TODO` for each method, if students are to check it alone: a check waits until the whole method before it is written.
- The tool sees only variables in `self`. If a step registers something with a library or sets a global, put that in a method, and call it in each
  step that needs it.
- One question with several parts works too: `part=` on its files and checks, and `GradeStep(name, question=..., part="1")`.
- **Put an `InstructionStep` before each piece of work of the student,** in the imperative, with the file and what to complete: "Complete the TODOs in
  draw(), in points.py". Also for work without code, such as connecting hardware or explaining a plot. Don't repeat the question or give away the solution.
- Give every method a docstring, and a stub such as `self.Xtr = ...` for each variable that it has to set.
- A constructor only stores what it is given.
- Use `needs` and `files` only for a step that takes long or needs hardware, in a file of its own. It passes on results in files, and never in `self`.
- Add a `GradeStep` after each question's last step. In the XML, use `steps="lab_build.py"` in place of `function`, and each check's id once
  in the whole lab.
- To convert a lab, move the code into methods and keep its names, numbers and checks. Compare the results before and after. The rubric changes only
  where it names a file.
- Show the instructor what students get: the starting files, the `--list`, and the message of each check, made by putting in the
  mistake that it is for.

Then try them. This writes nothing, runs the instructor's solution, and has to pass:

```
llmgrader_publish_lab <lab folder> --run-checks
```

Add `--python <path>` if the lab's packages are in another environment.

Give every other file in the lab's folder a `<document>` or an `<ignore>`, or
publishing stops.

Add the lab to `<units>` in the config ([package.md](package.md)).

## 4. Example submissions and tests

Write a few folders laid out as a student's, usually in `students/`, and a test
file with a case for each (`labs.md#testing-the-lab`). Make at least:

- a right answer written differently from the reference;
- a plot that does not match the code;
- a wrong method with a right-looking plot;
- a missing file;
- with checks, a wrong plot whose checks all pass, and results that a student edited.

One mistake in each. Run the code to make each folder's plots, so that they show
what they claim to.

```
llmgrader_validate <unit file>
llmgrader_test check <test file>
```

With checks, make each folder's `results_final/` by a script (`labs.md#testing-the-lab`), and
run it again after any change to `checks.py`: the results hold a hash of it.

Fix every `ERROR`. Read the warnings: a document that no question refers to, and
a question whose documents are large.

## 5. Stop 2: show the instructor

Show the lab, the rubric and the table of submissions with the score each should
get. List each document with its level again, and the solution's. Say that it validates, and what you
weren't sure of. Show each starting file as students will get it, with what every
block takes out, and `checks.py` with the notes that a student could see: a comment left outside a block may give the answer away.

Suggest that they try one in the portal from a local folder ([files.md](files.md#3-before-students-get-it)).
Grading the submissions costs money (stop 4 in [SKILL.md](SKILL.md)). Offer it,
and go on with the `llmgrader-grading-tests` skill.

## 6. Stop 3: before publishing

The same command publishes a unit with no lab, so that students can answer it in their own files
(`docs/admin/buildcourse/local.md`). The steps here are the same.

Publish only when the instructor asks (`labs.md#publishing-the-lab`). First list what it
would write. This is free and writes nothing:

```
llmgrader_publish_lab <lab folder> --dry-run
```

Show the instructor **the whole list of files, and what stays private**. Say that
the rubric's conditions become public, and that what is pushed stays in the git
history. Wait for their go-ahead, then run it without `--dry-run`.

If it stops, fix the cause:

- **The config has no `<portal>` or `<course_id>`.** Ask the instructor for the portal's address. Never make one
  up, or choose the permanent id yourself.
- **A check or a step that fails on the solution.** Find out which of the two is wrong, and tell the
  instructor. Never loosen a check only to get past this.
- **A file that is not in the XML.** Ask whether students should have it, unless
  that is plain, as it is for `tests/` and `students/`.
- **A line from a solution block.** Move the line into the block, or out of the
  published file. Use `<allow_shared>` only for a line that says nothing about the
  answer, and show the instructor which.

For the first lab, offer to add `llmgrader-lab>=0.8` (`>=0.10` for a lab in steps) to the public repository's
`requirements.txt`: it is the student's tool for starting a lab, checking it and having it graded
(`docs/student/local.md`).

Never copy a lab's file into the public repository by hand, and never commit or push
there: that is the instructor's. After a later change to the lab, run
`llmgrader_publish_lab <lab folder> --check`, and say if the public copy is out of
date.
