# Writing or revising a lab

In a lab, students submit one link, to a folder in their public GitHub
repository. The portal reads the files the lab lists, and a model grades them on
the rubric. Nothing is run. The goal is a lab whose rubric says which file
settles each item, with reference documents that show the grader a right answer.

The manual is `docs/admin/buildcourse/labs.md`. The sections cited below are in
it. Everything in [question.md](question.md) about solutions, rubrics and grading
notes applies here too.

## 1. Gather the instructor's material

Ask for a working solution and the plots it makes. Look at each plot. If there is
no solution yet, offer to write one, in the library the course uses, and run it to
make the plots. Look at how the course's other labs are laid out, and follow that.
A usual layout is `labs/<lab>/` with `<lab>.xml`, `plots/`, `soln/`, `tests/` and
`students/` in it.

Never take material from a student's submission.

## 2. Stop 1: agree on the lab before writing files

Propose, in one message:

- the parts and points, and what each asks;
- **the files that students submit**, with their exact paths
  (`#the-files-students-submit`). Ask for each plot as a file: a notebook is read
  without its saved outputs. Offer `alt="lab.ipynb"` if notebooks are fine;
- **the reference documents, and the `mcp` level of each**
  (`#reference-documents`): the level is the instructor's decision. Suggest
  `open` for a plot students may compare with, `tutor` for expected numbers, and
  `private` for code;
- **what students start from**, file by file (`#what-students-start-from`): a
  skeleton of the solution, a whole helper or data file, or nothing. For a
  skeleton, say which parts are left out and what the `TODO` says for each;
- **the solution's level** (`#the-solutions-level`). Say that a student's
  assistant can read it unless it is `mcp="private"`, and that it can always read
  the rubric and the grading notes;
- the rubric, one line per item, with the file that settles it;
- the model tier: `standard` unless there is reason for another.

Wait for the instructor.

## 3. Draft

Write the unit as `#the-files-students-submit`, `#reference-documents` and
`#pointing-to-files-in-the-rubric` show. Write every rubric item in the shape of
`#a-clear-item`: the file that settles it, what earns each score, and what is not judged.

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
- Never put a document under the config's `<assets>`. Those are public.

**Skeletons** (`#marking-a-solution`). Mark the instructor's own solution where it
stands, and don't make a second copy for students. Change nothing else in it, and
run it again to see that it still works. Leave the imports, the file names and the
axis set-up in, so that students' plots land where `<submission>` wants them.
Put a `TODO` before each block that says what to compute and the names to use, and
not how. The skeleton is generated, so never write one by hand.

Give every other file in the lab's folder a `<document>` or an `<ignore>`, or
publishing stops.

Add the lab to `<units>` in the config ([package.md](package.md)).

## 4. Example submissions and tests

Write a few folders laid out as a student's, usually in `students/`, and a test
file with a case for each (`#testing-the-lab`). Make at least:

- a right answer written differently from the reference;
- a plot that does not match the code;
- a wrong method with a right-looking plot;
- a missing file.

One mistake in each. Run the code to make each folder's plots, so that they show
what they claim to.

```
llmgrader_validate <unit file>
llmgrader_test check <test file>
```

Fix every `ERROR`. Read the warnings: a document that no question refers to, and
a question whose documents are large.

## 5. Stop 2: show the instructor

Show the lab, the rubric and the table of submissions with the score each should
get. List each document with its level again, and the solution's. Say that it validates, and what you
weren't sure of. Show each starting file as students will get it, with what every
block takes out: a comment left outside a block may give the answer away.

Grading the submissions costs money (stop 4 in [SKILL.md](SKILL.md)). Offer it,
and go on with the `llmgrader-grading-tests` skill.

## 6. Stop 3: before publishing

Publish only when the instructor asks (`#publishing-the-lab`). First list what it
would write. This is free and writes nothing:

```
llmgrader_publish_lab <lab folder> --dry-run
```

Show the instructor **the whole list of files, and what stays private**. Say that
the rubric's conditions become public, and that what is pushed stays in the git
history. Wait for their go-ahead, then run it without `--dry-run`.

If it stops, fix the cause:

- **A file that is not in the XML.** Ask whether students should have it, unless
  that is plain, as it is for `tests/` and `students/`.
- **A line from a solution block.** Move the line into the block, or out of the
  published file. Use `<allow_shared>` only for a line that says nothing about the
  answer, and show the instructor which.

For the first lab, offer to add `llmgrader-lab` to the public repository's
`requirements.txt`: it is the student's tool for starting a lab and checking it before
submitting (`docs/student/lab.md`).

Never copy a lab's file into the public repository by hand, and never commit or push
there: that is the instructor's. After a later change to the lab, run
`llmgrader_publish_lab <lab folder> --check`, and say if the public copy is out of
date.
