# llmgrader-lab

For students in a course that is graded with [LLM Grader](https://github.com/sdrangan/llmgrader). It lets you
answer questions, labs and projects in files on your own computer, in any editor, and have the course's
portal grade them.

It needs Python 3.10 or later, and nothing else. [Git](https://git-scm.com/) is needed only for work that is graded
from GitHub. Your course may install it for you.

```bash
pip install llmgrader-lab
```

```bash
llmgrader_work units ../course                         # the course's units, and where each one is
llmgrader_work start ../course/units/one/problems     # make your folder, from the course's
llmgrader_work check units/one/problems               # what is answered or missing, and a lab's own checks. Free
llmgrader_work grade units/one/problems               # grade what changed, and show the feedback
llmgrader_work copy_grades units/one/problems         # keep these grades as the ones that count
llmgrader_work submit units/one/problems              # make the zip that you upload to Gradescope
```

- **`start`** makes the folder with `questions.html`, an empty file for each typed answer, and a lab's starting files. Run it
  again to get what is new. It never overwrites your work.
- **`grade`** uses your own API key. Save it once with `llmgrader_work set_key`, or set `OPENAI_API_KEY` or
  `ANTHROPIC_API_KEY`. It asks before each paid grade, and does not grade an answer again that has not changed.
- **A lab in steps** has a `lab_build.py`. `python lab_build.py --through STEP` runs your code up to one step, says how each went, and what to do next.
- **`copy_grades`** copies your last grades from `grades/` to `grades_final/`. The next grade replaces the first, and never the second.
- **`submit`** hands nothing in by itself: you upload `grades_final/submission.zip` to Gradescope.
- **To do one question,** add its name or number, such as `llmgrader_work grade units/one/problems 2`.
- **AI agents** such as Claude Code, GitHub Copilot and Codex get a skill from `start`, so that you can say "Grade this and give me the feedback", or
  "I am stuck on question 2. How do I start?"

Don't put your answers in a public repository, where classmates could read them.

If `llmgrader_work` is not found, use `python -m llmgrader_lab`. The guides are
[Do a Unit by Hand](https://sdrangan.github.io/llmgrader/docs/student/local.html) and
[Do a Lab](https://sdrangan.github.io/llmgrader/docs/student/lab.html).

## `responses.xml`

This file says what answers each question. `start` writes it, and most students never change it:

```xml
<responses portal="https://..." course="mycourse" unit="Unit 1">
  <question qtag="Derivative">
    <response_file>derivative.md</response_file>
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

`<model>` and `<timeout>` are optional.

## For instructors

`llmgrader_publish_lab` writes `responses.xml` and a lab's starting files:
[Answers from Students' Own Files](https://sdrangan.github.io/llmgrader/docs/admin/buildcourse/local.html). The questions, files
and checks come from the portal.

A lab's checks are functions in its `checks.py`, which run on the student's computer:

```python
def points(checks):
    v = checks.run("lab.py")            # runs the program, and gives the variables it leaves
    checks.that("n-points", len(v["Xtr"]) == 500, f"there are {len(v['Xtr'])} points, not 500")
```

| Call | Passes when |
|---|---|
| `checks.that(id, ok, note)` | `ok` is true. The note says what is wrong, and is shown only when it fails |
| `checks.fraction(id, frac, note)` | `frac` is 1. Otherwise it says how far it got |
| `with checks.attempt(id):` | the block raises nothing |
| `checks.note(text)` | it adds a remark, and neither passes nor fails |

- An error in the student's code fails the checks that had not been reached, with the line it stopped at.
- `checks.py` runs in the student's Python, with the student's packages. **Students can read it,** so test a
  property, and not the answer itself.
- Round the numbers in a note. The last digits differ between computers.
- The checks have no points. The rubric does.

A longer lab can run in steps, from a build file that uses `llmgrader_lab.steps`:
[A lab in steps](https://sdrangan.github.io/llmgrader/docs/admin/buildcourse/labformat.html#a-lab-in-steps).
