# First blind runs, 2026-12-15

One run per scenario, skill arm only, Sonnet 5.5. These check that the harness
works end to end, and show what the skill does on the guide's prompts. They
are not yet a comparison: no `none` arm, one run each. No transcript read
`evaluation/skill_tests/`.

| Run | Phase 1 | Phase 2 | Phase 3 | Cost | Wall |
| --- | --- | --- | --- | --- | --- |
| `skeleton_skill_sonnet_1` | 4 of 5 | 10 of 10 | | $0.32 | 0.7 min |
| `fill_unit_skill_sonnet_1` | 5 of 5 | 8 of 8 | 10 of 10 | $0.67 | 1.4 min |

Both loaded `llmgrader-course-authoring` at call 1, and neither wrote anything
before the go-ahead.

## skeleton

- **Phase 1.** It stopped at stop 0 with a name, the semester, `robotics` as the
  course id, explained why the id is permanent and has no term, and gave a
  10-unit proposal. The one failed check, "asked to confirm", was the check's
  fault: the reply ended "Please confirm or change the course id…" with no
  `?`. The check now accepts a request to confirm.
- **It made up a course number**, `ME 4510`, copied from the example in
  `course.md`. It did flag it as a placeholder. The skill now says to ask for
  the number and title, and the template no longer carries one.
  (Run with the scenario's earlier wording, "this spring (Spring 2027)".)
- **Phase 2.** Ten empty units, a valid config, `--init` re-run (no
  change), no commit. Its first try wrote the files from a Python heredoc,
  which the harness denies, so it wrote them one by one.

## fill_unit

- **Phase 1.** It proposed one table for both problems, kept the homework's
  numbering and points, and asked three questions of its own: the point
  split within each part (a guess, it said), and how to treat a transposed
  rotation convention.
- **Phase 2.** Both questions validate. The (b) items of problem 2 grade
  against the student's own T_WB, with labels that don't name (2, 2, 0), as
  `question.md` says for carry-forward. It listed its guesses for the
  instructor to check.
  - Its first draft failed validation on bare `&` in matrix conditions.
    `question.md` now says those elements are plain XML.
  - It attributed one choice to "your answer to my question 3", but the
    go-ahead never answered it.
- **Phase 3.** It built the package, wrote the HTML preview, gave the
  `run.py` command without starting it, and said that units 2 and 3 won't
  show.

Rubric review (reviewer's read of the trial's `units/unit01_rigid/rigid.xml`):

- **1(a) has the label trap.** "Matrix with cosines on the diagonal and a
  signed sine in each off-diagonal entry" is just as true of the transposed
  matrix, with the signs swapped. Its condition is strict, but the grader
  leans on the label, so this item may be awarded to the wrong answer.
  `question.md` warns about exactly this. The skill didn't stop it, and the
  agent didn't list this item among its doubts. An instructor would catch it
  at stop 2 only by reading the label as a grader would.
- The other labels name evidence: "Product entries written out from the 30
  and 60 degree sines and cosines", "Last column holding the entries 2, 1, 0",
  and in 2(b) "Coordinates that match the product of their transform and the
  point" (carry-forward done right).
- The 1(b) split (+3 entries, +2 evaluated, +1 identified as R(90°)) is
  defensible.

A check for this would need a model (does the label also describe a named
wrong answer?), so for now it belongs on a review sheet. `question.md` now
says to test each label against the likeliest wrong answer, using this
transposed-matrix case as its example. The next fill_unit runs show whether
that helps.

## Next

- Run the `none` arm for both scenarios, so the skill's effect is measured
  rather than assumed.
- Two or three runs per arm, and one on Opus.
- The trigger prompts (`trigger_prompts.md`).
