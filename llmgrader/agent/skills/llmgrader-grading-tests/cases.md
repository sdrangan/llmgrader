# Writing grading tests

The goal: for each question, a few made-up answers whose right result the
instructor agrees on, so that a rubric that grades them wrongly shows up.
It's free: nothing here calls a model.

The manual is `docs/admin/buildcourse/gradetests.md`. The sections cited
below are in it.

## 1. Read the question as the grader does

From the unit file, for each question: the text, the solution, the rubric
with its `point_adjustment`s and `one_of` groups, the grading notes, and
`<partial_credit>`. That last one decides which assertions a case may use:

| `<partial_credit>` | Overall | Per rubric item |
| --- | --- | --- |
| `false` | `<expected_result>` (`#binary-questions`) | `expect="pass"`, `"fail"`, `"n/a"` |
| `true` | `<expected_points>`, by part (`#partial-credit-questions`) | `min` and `max` |

Never mix the two in one case. On a binary question, `expect="fail"` on an
item that describes a mistake means the grader **found** the mistake.

## 2. Choose the cases

Unless the instructor says otherwise, three or four for each question:

- **A fully correct answer. Always.** A rubric that catches every error can
  also fail correct work. Where the question allows two methods, such as a
  `one_of` group, add a correct answer by the other one.
- **The typical mistake**: the misconception the question is there to catch.
- **An incomplete answer**: right as far as it goes, with a step or a part
  missing.
- **An early error carried forward**, when a later part builds on an earlier
  one: part (a) wrong, part (b) done correctly from it.

**One misconception per case**, or a failure won't say which item moved. Ask
the instructor which mistakes they see. Take from them the kind of mistake,
never a student's answer.

**Write each answer the way a student would.** Brief, their own notation, a
different order of steps from the solution. A copy of the reference solution
passes any rubric and tests nothing. Make sure a "correct" answer really is
correct, by working it through, and that a wrong one is wrong only where you
meant it to be.

If the question wants a drawing or a photo, describe it in words when words
can earn the credit, or attach a file with `<images>`.

**A lab** (a question with a `<submission>`) is answered with files. Use
`<submission_dir>` in place of `<solution>`: a folder laid out as a student's
would be, relative to the test file, usually in `students/` beside the unit. Make
a case for a plot that does not match the code, one for a wrong method with a
right-looking plot, and one for a missing file
(`docs/admin/buildcourse/labs.md#testing-the-lab`). Run the code to make the plots.

## 3. Write the file

One file per unit: `tests/<unit>_tests.xml` beside the unit, never directly
in the unit's folder. Add to a file that's already there, in its style. Its
format is `#anatomy-of-a-test-file`:

```xml
<unit_test unit="../calculus.xml">

  <case id="limits_not_applied" qtag="Integration by parts">
    <description>Correct antiderivative, but never evaluated at the limits.</description>
    <solution><![CDATA[
      u = x, dv = e^{2x} dx, so I get (1/2) x e^{2x} - (1/4) e^{2x}.
    ]]></solution>

    <expected_points>
      <part label="all" min="7" max="8"/>
    </expected_points>

    <expected_rubrics>
      <item id="correct_u_dv" min="3" max="3"/>
      <item id="apply_limits" min="0" max="0"/>
    </expected_rubrics>
  </case>

</unit_test>
```

- `qtag`, part labels and item ids are copied exactly from the unit. A
  question without parts has the one label `all`.
- `<description>` is printed when the case fails. Say what the answer gets
  wrong.
- **Assert the rubric items the case is about**, rather than leaning on the
  total. An item assertion names what misgraded and quotes the evidence; a
  total only says that something did.
- Work out the expected score by going through the rubric item by item. Pin
  an item (`min="0" max="0"`) where there's no doubt, and leave out one that
  could fairly go either way.
- **Bands:** ask what score would show a grading bug. If 7 is fine and 9 is
  wrong, the maximum is 8. An exact total on an ambiguous answer fails at
  random (`#designing-good-cases`).
- In a `one_of` group, assert one side only when the answer plainly commits
  to that method.

Then check, and fix every `ERROR`:

```
llmgrader_test check <test file>
```

Read the warnings. A rubric item that no case covers needs a case, or is an
item the rubric may not need (`#rubric-coverage`). Report the ones you leave.

**Repairing tests after a unit changed.** Follow a rename. But when a changed
rubric means that an answer now deserves a different score, that is stop 1
again: propose the new expectation, don't just write it.

## 4. Stop 1: show the instructor

One table for the unit, a row per case: question, what the answer does, the
result you expect, and the items it asserts. Give the file's path so they can
read the answers in full. Point out:

- the expectations you weren't sure of, and why;
- mistakes the rubric seems to have no item for, or would charge twice;
- items no case covers.

They decide what each answer is worth. Change the cases to match, check
again, and go on to [run.md](run.md) only when they want to run them.
