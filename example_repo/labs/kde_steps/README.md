# Example lab in steps: density estimation

The lab of [`../kde`](../kde), run one step at a time. See `plans/lab_steps.md`, and compare the two: `../kde` is one program,
which its checks run as a whole.

| Path | What it is |
|---|---|
| `kde_steps.xml` | The lab: three questions, with files to submit, checks and rubric |
| `lab_build.py` | The steps, in order, with the instructions between them. Students run it and don't change it |
| `checks.py` | The checks, which are steps too |
| `soln/` | The three classes, with the parts that students write marked |
| `plots/`, `results.md` | Expected plots and numbers |
| `students/` | Three submissions, laid out as a student's folder would be |
| `tests/kde_steps_tests.xml` | The score each one should get. Not yet graded by a model |
| `tests/make_results.py` | Makes each submission's `results_final/`. Run it after a change to `checks.py`, `lab_build.py` or a submission |

To run the solution, copy `soln/*.py`, `checks.py` and `lab_build.py` into one folder, and run `python lab_build.py` there. It needs
NumPy, Matplotlib and `llmgrader-lab` 0.10. `llmgrader_publish_lab labs/kde_steps --run-checks` does the same, and also tries the
starting files.

Do not write what is wrong with a submission inside its folder: the grader would read it.

| Submission | Scores | What it shows |
|---|---|---|
| `good` | 3, 4, 3 | Its own code inside the methods |
| `wrong-points` | 1 of 3, then 4 of 4 | A failed check in part 1. Part 2 uses those points, and must not lose points again |
| `unfinished` | 3 of 3, then 0 of 4 | Part 1 can be graded before part 2 is written. The results of part 2 say `not reached` |
