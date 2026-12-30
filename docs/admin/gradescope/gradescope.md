---
title: Building an Autograded Assignment
parent: Homework in Gradescope
nav_order: 1
has_children: false
---

# Building the Gradescope Autograder

Each unit you want in Gradescope gets one programming assignment, with an
autograder built from that unit. The same one takes the files of all students, whether
they worked on the portal's page, in their own files or with an agent. It only reads the
scores in the file; it grades nothing itself.

## Ask the agent

> Build the Gradescope autograder for unit 1, and tell me what to enter when I
> create the assignment.

The agent runs `build_autograder` in the unit's folder with your course id. It
gives you the path of `autograder.zip` and the unit's total points for
required questions, which is the assignment's **Autograder Points**.

The autograder holds a copy of the unit, so it goes stale when the unit
changes. When the agent edits a unit that already has one, it rebuilds it and
says so.

## Where it stops for you

1. **When the zip is built**: its path -- you create the assignment and upload
   the zip in Gradescope.
2. **When it rebuilds one after an edit**: which zip changed -- you upload it
   again, since Gradescope keeps the old one until you do.
3. **If the unit is signed and `LLMGRADER_PUBLIC_KEY` isn't set**: you set up
   [the keys](../setup/gskeys.md) first.

## Building it by hand

To build the autograder:

- In a terminal with LLM Grader's environment active, go to the folder of the unit's XML file.
- Run this, with your unit's file and your course's `<course_id>`:

```bash
build_autograder --schema unit1_basic_logic.xml --course-id intro_prob
```

It makes `autograder.zip`.

## Creating the Gradescope assignment

Now go to Gradescope:

- Select your course and go to **Assignments**
- Select **Create Assignment** (bottom right)
- Select **Programming Assignment** and fill in the standard information, such as the name and due date
    - For **Autograder Points** select the total number of points for the unit.
    This is the sum of the points of the unit's required questions
    - Uncheck **manual grading** since we will be completely grading the assignment automatically
- On the **Configure autograder** page:
   - For **autograder configuration** select **zip file upload**
   - Select the autograder file, `autograder.zip` created in the previous step
   - Select **Update Autograder**.  
   - The Autograder will now take a minute or two to build
   - If you have a `submission.zip`, you can test it now.  Otherwise, see [Testing the Autograder](#testing-the-autograder) below.

Your assignment is now ready for students to start uploading solutions.
In general, you want to be able to have the students see the grades as soon as they submit.  To enable this setting:

- On gradescope, select **Assignments** and then select the assignment you created
- On the left panel, select **Review Grades**
- This will give you a page where you can see all the student submissions. Even though there will initially be
no submissions, on the bottom right, select **Publish Grades**.  This way students can see the grades as soon as the students submit


## Submission Signing (Recommended)

If the unit XML has `<digitalsign>true</digitalsign>`, the portal signs each grade, and makes and signs the submission from grades that it signed. The autograder zip built by `build_autograder` contains the corresponding public key and verifies the signature automatically. No extra steps are needed during testing — a signed submission will verify correctly, whether it is from the portal's page or from `llmgrader_work submit`.

If you upload a submission that was not signed, or one whose signature does not match, the autograder will reject it and report an error. This prevents students from uploading hand-crafted or altered files.

See [Submission Signing Keys](../setup/gskeys.md) for how to generate keys and configure the environment.

## Checking the course

If your portal serves more than one course, a student has a file called
`submission.zip` for each of them. Uploading the wrong one would otherwise be
graded as if it were the right one, against questions they never answered.

With `--course-id`, the autograder refuses a submission from another course, and
tells the student which one they uploaded. The id is the `<course_id>` in the
course's `llmgrader_config.xml`. You can set `LLMGRADER_COURSE_ID` instead of
passing the flag. Without either, no course check is made, which is fine for a
portal that serves one course.

---

## Testing the Autograder

To test the autograder:

- Go back to your portal
- Answer some or all of the questions that are required for the unit
- Go to the **Dashboard** and then select **Download Submission**.  This downloads `submission.zip`
- Go back to the Assignment in Gradescope
- Select **Configure Autograder**.  Select **Test autograder**.  Then, upload `submission.zip`

If students can work in [their own files](../students/), test a zip from `llmgrader_work submit` in the same way.

If you have already written [grading test cases](../buildcourse/gradetests.md) for the unit,
you do not have to answer the questions in the portal by hand.  `llmgrader_test run --gradescope`
grades those cases and writes the same submission zip — see
[Testing the Autograder with a Built Submission](./submissiontest.md).
