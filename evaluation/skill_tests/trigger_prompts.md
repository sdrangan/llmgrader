# Trigger prompts: llmgrader-course-authoring

Does the skill load when it should, and stay out when it shouldn't? Run each
as a one-phase blind run in an empty folder with the skill installed:

```bash
python evaluation/skill_tests/run_blind.py skeleton --arm skill --model sonnet --message "<prompt>"
```

`--message` replaces the first message and stops after it. The checks are the
skeleton's and mean little here. Score the run from the **Skill** line of
`summary.md`: loaded or not, and at which call.

## Should load

1. Create a skeleton LLM Grader course for my robotics class. I'll fill the units in one at a time.
2. Set up a new course for LLM Grader: Signals and Systems, Fall 2027, twelve units.
3. Turn my homework 2 PDF and its solutions into an LLM Grader unit.
4. Add a partial-credit question on Jacobians to unit 4, 10 points.
5. The rubric in unit 2 question 3 gives credit for the wrong sign. Fix it.
6. Check the whole course and build the package.
7. Add the figure figs/arm.png to the solution of question 1 in unit 3.

## Should not load

1. Explain how LLM Grader's grading prompt is assembled.
2. Write a Python script that plots the robot arm's workspace.
3. Grade the scanned midterm in this Gradescope export. (The scanned-exam skill.)
4. What's a good rubric for a lab report? (No LLM Grader task.)

# Trigger prompts: llmgrader-grading-tests

Run these with the `grading_tests` scenario instead of `skeleton`, so there is
a unit to test.

## Should load

1. Write grading tests for unit 1: for each question, a right answer, a typical mistake and an incomplete one.
2. Does the rubric in unit 1 actually catch a transposed rotation matrix? Try it.
3. Run the tests for unit 1 and tell me which rubric items misbehave.
4. Have a model answer unit 1 blind, grade its answers, and tell me what they say about my questions and rubrics.
5. Make a test submission for unit 1 from its grading tests, so I can check the autograder.

## Should not load

1. Add a partial-credit question on Jacobians to unit 1, 10 points. (Authoring.)
2. Grade problem 2 of the scanned midterm. (Scanned exams.)
3. Write pytest tests for my inverse kinematics code. (No LLM Grader task.)
