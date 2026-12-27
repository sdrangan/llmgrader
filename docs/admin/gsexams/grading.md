---
title: Grading and Returning Feedback
parent: Grading Scanned Exams
nav_order: 3
---

# Grading and Returning Feedback

This page grades every exam against the unit's rubric and returns the
feedback to students. Grading costs money, about 2 cents an exam and problem,
so you grade one problem on a few exams first and tune the rubric on their
cards before grading everyone.

It picks up after [Parsing the Exams](./parsing.md), with a work directory
whose split you have accepted.

{: .warning }
Grading has been run on a real class's final. Release has so far been
tested only with a stand-in grader. Check each step's output before going on
to the next.

## Ask the agent

> Grade problem 1 on one exam first and show me its card.

The agent runs the free dry run first and waits for your go-ahead. After
the run it reports the scores, the rubric items that cost points (as counts,
such as "2 of 3 lost (b) II stated"), and the path of the card file to open. When
a grade looks unfair, it proposes a rubric change as a diff of the unit file
and regrades only what the change affects. When you're happy with the cards,
ask it to grow the sample or grade everyone.

> The grades are final. Release the feedback.

The agent checks that everything is graded and that the signing key is set,
tells you who will and won't be released, and waits. It writes the zips and
gives you the folder to upload from. It never opens the zips or the totals
file, because they carry names.

> Build the autograder for the exam feedback assignment.

The agent checks that `LLMGRADER_PUBLIC_KEY` is set and reads the exam's
unit id from the work directory, then builds `autograder.zip` in the work
directory and gives you its path. This can be done before release: the
autograder holds no grades. Uploading it is yours.

> Upload the feedback to Gradescope.

The agent first runs a dry run: a browser opens, you log in to Gradescope,
and it matches every student to the upload dialog's student list without
uploading anything. It reports how many matched and which anonymous ids did
not, and waits. The first time, it uploads one student for you to check in
Gradescope, then the rest on your go-ahead. A student it can't match or
upload is listed and skipped, and the run goes on. Once the autograders have
run, it checks every student's score on Manage Submissions against
`scores.csv`. It never looks at the Gradescope pages itself, and never asks
for your password.

## Where it stops for you

These continue the numbering of [parsing](./parsing.md#where-it-stops-for-you)'s
stops, as in the skill.

3. **Before every grading run**, including a regrade and a bigger sample:
   the dry run (exams, calls, grades from an older rubric, scan warnings,
   estimated cost) -- you decide whether to spend it. The run is capped at
   that many calls, and the agent reports what it actually cost.
4. **After a sample is graded**: the scores, the items that cost points as
   counts, and the path of `cards.html` -- you read the cards and decide
   whether the grades are fair.
5. **At a rubric change**: a diff of the unit file -- you decide whether to
   apply it. After applying it, the agent shows the dry run for regrading
   the affected grades (stop 3).
6. **Before growing the sample or grading everyone**: a recommended size --
   you choose.
7. **Before release**: who will be released and who won't be, by anonymous
   id, and any grades made before a rubric change -- you decide whether to release.
8. **Before uploading**: the dry run's matches, and the first time on an
   assignment one student's upload for you to check -- you decide whether to
   upload the rest. Publishing grades is always yours.

## What to check yourself

- The cards of every sample, before growing it: is each grade one you would
  give?
- Each failed call and each answer graded with a scan warning, on the review
  page.
- After release, one student's feedback in Gradescope, before you upload the
  rest.

## Doing it by hand

### 1. Grade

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

The API key comes from `OPENAI_API_KEY`, or from `ANTHROPIC_API_KEY` for a
question graded by a Claude model. If a key is missing, the run stops before
its first call. `--api-key` works for a run whose models share one provider.
`split` uses OpenAI only.

At the end of a run, `Spent:` gives the calls' token counts and what they
actually cost. Each grade also keeps its own call's `tokens_in` and
`tokens_out`.

Before grading, `grade` lists the problems whose scan status is `check` or
`missing` (see [the scan report](./parsing.md#the-scan-report)).

### 2. Review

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

#### Tuning a rubric on a few exams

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

To see which rubric items cost points, and on which exams, without opening
a card:

```
llmgrader_exam tally --work <work> --sample 3 --question 3
```

```
Problem 3 (Pipelined multiply): 3 graded, mean 11.3 / 20
  2 of 3 lost  (b) II stated [2 pts], 4 pts in all: x3f9a21 x8e214a
  1 of 3 lost  (a) stages counted [3 pts], 1 pts in all: x8e214a
  0 of 3 lost  (c) loop unrolled [4 pts]
```

It prints counts and anonymous ids, never evidence.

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

The pages are embedded in the file, so it can be sent to a phone. Don't
paste it into a chat with an agent: that sends the students' pages to the
agent's provider. Agents read `tally` instead. If a score looks unfair, change the rubric in the unit
XML. Then run `grade --regrade` and `card` again on the same exams. Each round
costs about 2 cents per exam and problem. When the cards look fair, grade
everyone.

### 3. Release

```
generate_signing_keys                     # once; keep LLMGRADER_PRIVATE_KEY secret
llmgrader_exam release --work <work>
```

This writes `<work>/feedback/<first>_<last>_<netid>_submission.zip` for each student,
and `<work>/feedback/scores.csv` with every total. The netid is the part of
the student's Gradescope email before the `@`, or their SID if the roster has
no email; `scores.csv` has a netid column too. A student with any
problem not graded is refused, and listed by anonymous id: releasing part of
an exam would show a total that is not theirs. The names are only in the
files, so the command's output can be read by an agent.

The pages in each card are 1-bit black and white. Gradescope shows a broken
image when `results.json` is large: grayscale scans of a 16-page exam came to
1.2-2.4 MB and did not display, and black and white brings them to about
260 KB. The full-quality pages are still in the zip, as `pages/q<n>.pdf`
under **Code**. `--pages gray4` embeds four gray levels instead (about three
times larger, not yet tried in Gradescope), and `--pages png` the pages as
split wrote them. Re-running `release` rewrites the zips from the saved
grades and calls no model, so changing this costs nothing.

To release some students again, after a regrade or a rescan, add `--exam`
and their anonymous ids. Their zips are rewritten and their rows of
`scores.csv` updated in place; every other student's row is kept, so
`upload --verify` still checks the whole class.

### 4. Upload to the GS exam feedback assignment

**Set it up once per exam:**

1. Create a **Programming Assignment** worth the exam's total.
2. Build its autograder and upload `autograder.zip`:

   ```
   cd <work>
   build_autograder --exam-feedback --exam-id <unit id>
   ```

   The unit id is the first line of `llmgrader_exam status`. The command
   writes `autograder/` and `autograder.zip` in the directory it runs in,
   replacing an `autograder/` already there, so run it in the work directory
   rather than in a course repository. It needs `LLMGRADER_PUBLIC_KEY`, from
   the same key pair as the `LLMGRADER_PRIVATE_KEY` that signed the zips:
   an autograder built from another pair refuses every zip.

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
zip *to that student*. The file name, such as
`jane_doe_jd1234_submission.zip`, says who it belongs to: the name, then the
netid. A zip uploaded to the wrong student scores 0 with a message saying it
is for a different student, and nothing of it is shown. Each problem
appears as a card with the score, the summary, each rubric item with its
evidence, and the student's own pages. Students see the cards once you
**publish grades**.

Uploading by hand works, and so does letting `llmgrader_exam upload` do
it, below.

{: .note }
It is not yet confirmed whether uploading a zip again keeps a point
adjustment. Until it is, make adjustments only after the final upload.

#### Uploading every zip at once

```
llmgrader_exam upload --work <work> --assignment <url> --dry-run
llmgrader_exam upload --work <work> --exam <one id>     # check it in Gradescope
llmgrader_exam upload --work <work>                     # the rest
llmgrader_exam upload --work <work> --verify            # once the autograders have run
```

`<url>` is the feedback assignment, such as
`https://www.gradescope.com/courses/1382380/assignments/9225907`. It is saved
in `<work>/gradescope.json`, so later runs need only `--work`.

Gradescope has no way to upload for a student except its web page, so this
drives that page with Playwright, in a browser window you can watch. It does
what you would do on **Manage Submissions**:

1. click **Upload Submission**;
2. add the zip to the drag-and-drop area;
3. type the student's name into **Student Name** and pick them;
4. click **Upload**.

Then it goes back to Manage Submissions for the next one. Each zip is
matched to the dialog's student list by the roster's email, or else its
exact name. Two students with the same name are refused rather than guessed.

- **Login.** The first run, and whenever Gradescope's session has expired,
  you log in in that window, by password or your school's sign-in. The login
  is kept in a browser profile under `~/.llmgrader/gradescope-browser`, outside
  any repository. Your password manager's extension is not in that browser,
  so copy the password from it.
- **Errors.** A student it can't match, or whose upload fails, is listed by
  anonymous id with the reason, and the run goes on to the next.
- **Checking.** `--verify` uploads nothing. It reads every student's score
  from Manage Submissions and lists any that is missing or differs from
  `scores.csv`. Run it a few minutes after the uploads: a score shows 0 while
  its autograder is still running.
- **Output.** What the command prints names students by anonymous id only, so
  an agent can run it.
- **Re-uploading** after a regrade is the same command with `--exam` and the
  students' ids: Gradescope keeps the earlier submission in the student's
  history and shows the new one.
- **When Gradescope changes its page.** The command stops with an error
  naming the step. `--inspect OUT.json` records the upload dialog's
  structure, with every name and email scrambled to its shape, for fixing
  `llmgrader/exams/gsupload.py`.

It took about 20 seconds a student for a class of 26.

