---
title: Grading and Returning Feedback
parent: Grading Scanned Exams
nav_order: 3
---

# Grading and Returning Feedback

This page picks up after [Parsing the Exams](./parsing.md), with a work
directory whose split you have checked.

{: .warning }
These steps have been tested with a stand-in grader, not yet on a real
exam. Grade a few students first (`--exam`) and read their grades before
grading the class.

## 1. Grade

```
llmgrader_exam grade --work <work> --dry-run    # free: counts the calls and estimates the cost
llmgrader_exam grade --work <work>              # costs money
```

Each question is graded by the portal's own grader. It gets the student's
pages as images, that question's rubric, and its `preferred_model`
(`--model` overrides it). The model also gets a note saying the pages are a
handwritten scan and that the printed question text is not the student's
answer. It never sees a name.

Grades are saved per student as each one finishes, so a rerun grades only
what is still missing. A stopped run or a failed call costs nothing already
paid for. Useful options:

| Option | Does |
| --- | --- |
| `--exam <id> ...` | Grade only these exams: any part of the file name or anonymous id. Start with two or three. |
| `--sample <n>` | Grade a fixed pseudo-random sample: `3` exams, or a share such as `50%`. A larger sample always holds every smaller one. |
| `--question <n> ...` | Grade only these problems. |
| `--max-calls <n>` | Refuse a run with more calls than this. |
| `--stale` | Grade again only what was graded before its question or rubric last changed. |
| `--regrade` | Grade again everything selected, changed or not. |
| `--jobs <n>` | Calls run in parallel (default 4). |

The API key comes from `OPENAI_API_KEY`, or from `--api-key`.

Before grading, `grade` lists the problems whose scan status is `check` or
`missing` (see [the scan report](./parsing.md#the-scan-report)).

## 2. Review

```
llmgrader_exam review --work <work>
```

`review.html` lists every grade by anonymous id, with one section per
problem. Each entry shows the score, the summary, every rubric item with its
evidence, and the student's pages as thumbnails. The riskiest come first:

- failed calls;
- answers the parser flagged;
- blank answers.

To grade a student's problem again, run
`grade --regrade --exam <id> --question <n>`, then run `review` again. A
grade that is wrong after a regrade is fixed in Gradescope instead, with a
point adjustment (step 4).

### Tuning a rubric on a few exams

Grade one problem at a time across students, not one student at a time.
Start with a few exams, grow the sample, then grade everyone:

```
llmgrader_exam grade --work <work> --sample 3 --question 3
llmgrader_exam card  --work <work> --sample 3 --question 3
# edit the rubric, then regrade only what the edit changed:
llmgrader_exam grade --work <work> --sample 3 --question 3 --stale
# when the cards look fair, grow the sample: only the new exams are graded
llmgrader_exam grade --work <work> --sample 50% --question 3
llmgrader_exam grade --work <work> --question 3
```

Each grade records a fingerprint of the prompt it was graded with: the
question, solution, grading notes and rubric. A plain `grade` grades only
what is missing, and reports how many grades are from an older rubric.
`--stale` regrades exactly those. A card shows an "older rubric" badge on
them.

`cards.html` holds one card per exam and problem. Each card shows:

- the score and a chip for each part;
- the grader's summary;
- **Points lost**: only the rubric items that cost points, each with what it
  cost and the evidence;
- every rubric item as awarded / possible;
- the student's pages, full width.

The pages are embedded in the file, so it can be sent to a phone or shown in
a chat with an agent. If a score looks unfair, change the rubric in the unit
XML. Then run `grade --regrade` and `card` again on the same exams. Each round
costs about 2 cents per exam and problem. When the cards look fair, grade
everyone.

## 3. Release

```
generate_signing_keys                     # once; keep LLMGRADER_PRIVATE_KEY secret
llmgrader_exam release --work <work>
```

This writes `<work>/feedback/<Last>_<First>_<SID>.zip` for each student,
and `<work>/feedback/scores.csv` with every total. A student with any
problem not graded is refused and named: releasing part of an exam would
show a total that is not theirs.

## 4. Upload to the GS exam feedback assignment

**Set it up once per exam:**

1. Create a **Programming Assignment** worth the exam's total.
2. Build its autograder and upload `autograder.zip`:

   ```
   build_autograder --exam-feedback --exam-id <unit id>
   ```

   Before showing a student anything, the autograder checks three things:
   - the feedback's signature;
   - that it is for the student Gradescope says submitted it;
   - that it is for this exam.

   Students can submit to this assignment too. Without the signature, anyone
   could upload a score of their choosing. Without the student check, a
   signed file could be uploaded to a classmate's account.
3. Turn on **manual grading**. Add a question named **Adjustment**, worth
   0 points, and turn off its score floor and ceiling in the rubric settings.
   Correct a wrong grade there with a point adjustment. Regrade requests
   land there too.

**Then, for each student:** on **Manage Submissions**, upload that student's
zip *to that student*; the file name says who it belongs to. Each problem
appears as a card with the score, the summary, each rubric item with its
evidence, and the student's own pages. Students see the cards once you
**publish grades**.

{: .note }
It is not yet confirmed whether uploading a zip again keeps a point
adjustment. Until it is, make adjustments only after the final upload.
