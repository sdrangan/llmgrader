# Example lab: density estimation

A small lab for testing and for learning the format. See `plans/lab_documents.md`.

| Path | What it is |
|---|---|
| `kde.xml` | The lab: three questions, one for each part, with files to submit, checks and rubric. Also the reference documents |
| `checks.py` | What `llmgrader_work check` tests on the student's computer |
| `soln/lab.py` | Reference program, with the parts that students write marked. It writes `results/` |
| `plots/`, `results.md` | Expected plots, copied from `results/`, and expected numbers |
| `students/` | Eleven submissions, laid out as a student's repository folder would be |
| `tests/kde_tests.xml` | The score each one should get |
| `tests/make_results.py` | Makes each submission's `results_final/`. Run it after a change to `checks.py` |

`llmgrader_publish_lab labs/kde --public <public repository> --dry-run`, run in `example_repo/`, lists what
students would get: a `lab.py` with those parts taken out, the checks, the rubric, and the two `open` plots. Students can submit a folder, a zip, or a link to a
public GitHub repository.

Do not write what is wrong with a submission inside its folder: the grader would read it.

| Submission | Part | Score | The checks | What catches the mistake |
|---|---|---|---|---|
| `good` | all | 3, 4, 3 | pass | |
| `wrong-points` | Points | 1 of 3 | fail | The checks, and comparing with the question |
| `wrong-method` | Best width | 1 of 3 | fail | **Reading the code** says why the smallest width wins |
| `notebook` | Density | 3 of 4 | fail | SciPy's `bw_method` is not the width |
| `cross-validation` | Points | 2 of 3 | fail | One comparison in the code is the wrong way around |
| `wrong-plot` | Density | 2 of 4 | **pass** | **Looking at the plot.** The numbers are right |
| `stale-plot` | Density | 2 of 4 | out of date | The plot is not the one that the run made |
| `missing-plot` | Density | 2 of 4 | out of date | Checking that the file is there |
| `stale-results` | Points | 2 of 3 | out of date | The code changed after the run |
| `edited-results` | Points | 1 of 3 | **say they pass** | Believing the code, and not the results file |
| `from-starter` | Best width | 2 of 3 | pass | Reading the explanation: it covers only one of two cases |
