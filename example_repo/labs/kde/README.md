# Example lab: density estimation

A small lab for testing and for learning the format. See `plans/lab_documents.md`.

| Path | What it is |
|---|---|
| `kde.xml` | The lab: question, reference documents, files to submit, rubric |
| `soln/lab.py` | Reference program, with the parts that students write marked. To make `plots/`: `python soln/lab.py` |
| `plots/`, `results.md` | Expected plots and numbers |
| `students/` | Five submissions, laid out as a student's repository folder would be |
| `tests/kde_tests.xml` | The score each one should get |

`llmgrader_publish_lab labs/kde --public <public repository> --dry-run`, run in `example_repo/`, lists what
students would get: a `lab.py` with those parts taken out, the rubric, and the two `open` plots.

Do not write what is wrong with a submission inside its folder: the grader would read it.

| Submission | In [the test repository](https://github.com/sdrangan/llmgrader-lab-test) | Score | What catches the mistake |
|---|---|---|---|
| `good` | `student-a` | 10 | |
| `wrong-points` | `student-b` | 8 | Comparing with the question and the reference plot |
| `stale-plot` | `student-c` | 8 | **Looking at the plot.** The code is right |
| `wrong-method` | `student-d` | 8 | **Reading the code.** The plot and text look right |
| `missing-plot` | `student-e` | 8 | Checking that the file is there |
