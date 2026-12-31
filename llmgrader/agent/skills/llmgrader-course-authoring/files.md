# Questions answered with files

In a **file submission**, students hand in files that the question names, and a model grades
those files on the rubric. The portal runs nothing. This page covers any such question. For one
with starting files, reference documents, checks or several parts, go on to [lab.md](lab.md),
which adds to it.

The manual is `docs/admin/buildcourse/labformat.md#the-files-students-submit`. A complete unit
for each choice of sources is [examples/file_submission.xml](examples/file_submission.xml).

## 1. Ask once, in one message

This is stop 1 of [question.md](question.md) for a file submission. Together with what the
question asks, propose:

- **the files**, with exact names, and the part of the question that uses each. Ask for a plot as
  an image file: a notebook is read without its saved outputs. Accept a notebook with
  `alt="lab.ipynb"`;
- **where they may come from.** Suggest all four, unless there is a reason not to:

  | Source | For the instructor to weigh |
  |---|---|
  | `folder` | The least work: students choose a folder, and only the listed files are sent |
  | `zip` | The same, for a browser or a class that prefers one file |
  | `github` | A public repository. Students practice Git, and anyone can see their work |
  | `private-github` | A private one. Each student makes a token once |

- **which source to recommend.** It goes first, and the page selects it. Suggest `folder`, or
  `github` where using Git is part of the course;
- **whether it needs** checks that run on the student's computer, starting files or reference
  documents. If so, use [lab.md](lab.md).

## 2. Write it

```xml
<submission sources="folder, zip, github, private-github">
  <file id="code" path="sine.py" alt="sine.ipynb">All of the code</file>
  <file id="plot" path="plots/sine.png">The plot</file>
</submission>
```

- `<submission>` goes after `<question_text>`. In the rubric, point to a file with
  `<file ref="plot"/>`.
- **Never write `<tool>repository</tool>` or `<tool>web_search</tool>` in the same question.** `llmgrader_validate` calls it an
  error.
- **Don't tell students how to submit in the question text.** The page lists the files and the
  sources by itself. A text that says "push to your public repository" is wrong for an upload. If
  the instructor wants a sentence, make it fit every source that the question allows.
- The questions of one lab must have the same `sources`.

**Never change the sources of an existing question unless the instructor asks.** With no
`sources`, a question takes a public GitHub link only, and that stays so. When they do ask, change
the question text to match, and publish a lab again (`docs/admin/buildcourse/labs.md#publishing-the-lab`).

## 3. Before students get it

At stop 2, suggest that the instructor **try an example solution in the portal from a folder on
their computer**. An admin can use any source on any question, so nothing has to be published. It
is one paid grade each time they press Grade, it is theirs to run, and it is kept out of the
student statistics (`docs/admin/buildcourse/labformat.md#trying-it-yourself`).
