---
title: Do a Unit on the Portal
parent: Student Guide
nav_order: 5
---

# Do a Unit on the Portal

On the portal, you type your answer into a box on a web page, and get feedback in seconds. There is nothing to install.

You need:

- **The portal's address,** from your instructor.
- **[An API key](./openai.md),** which you save in the page once.

Your answers and grades are kept **in that one browser**. They are not on your other devices, and they are gone if you clear its data, so
[save them to a file](#saving-and-loading-your-work) now and then. For long answers, or for a whole course,
[your own repo](./repo.md) may suit you better.

## Selecting a Course

One portal can serve more than one course, so start by making sure you are in
the right one.

1. Go to the address your instructor gave you, for example
   `https://your-class.onrender.com`
2. Select **File → Select Course…**
3. Choose the course your instructor named.

The course you are already in is ticked.  If the menu lists only one course,
you are in it and there is nothing to do.

You can come back to **File → Select Course…** at any time to switch.

**Your saved work is kept separately for each course.**  Answers, grades and
feedback in one course are never visible from — or mixed up with — another.
Saved work lives in your own browser; see
[Saving and Loading Your Work](#saving-and-loading-your-work).

One small thing you may notice: once you are in a course, its short name
appears in the address bar.  You never need to type it — but it does mean that
if you bookmark the page, the bookmark takes you straight back to that course,
and a link you send a classmate opens the course you were in.

## Grade View
Select **File → Switch View → Grade**.  Here you read the question, write your answer, and get feedback.

- Select a unit from the **Unit** dropdown.
- Select a question from the **Question** dropdown.  Questions whose name begins with an asterisk (`*`) are **required**; on desktop, the `* = required` legend beside the dropdown is there to remind you.

  Required questions count when you [submit on Gradescope](./dashboard.md), if your course uses it.  You can do any of the others for practice.  On desktop, once you open a question, the badge above the **Feedback** panel also shows whether it is `required` or `optional`.
- In the **Question** panel (left side on desktop, or the **Question** tab on mobile), you will see the problem and any diagrams or code snippets.
- Below the question, the **Your Solution** panel contains a composer where you enter your answer.  You can write in plain English, math, or short code fragments — whatever the question calls for.  The grader is flexible, but clearer answers usually get clearer feedback.
- Some questions, such as a **lab**, are answered with files: a folder, a zip file or a link to GitHub.  See [Submitting Files on the Portal](./files.md) and [Do a Lab](./lab.md).

## The Solution Composer

The solution entry area is a chat-style composer with three parts:

- **＋ (attach) button** — attach one or more image files (photos, sketches, screenshots) to your answer.
- **Text area** — type your answer here.  The area expands as you type, and if your cursor is in the box you can paste an image directly from the clipboard.
- **Grade button** — submit your answer for grading.

You can also press **Ctrl+Enter** (or **⌘+Enter** on Mac) to grade without reaching for the mouse.

### Attaching Images

If your answer includes hand-written work, circuit diagrams, or plots, attach them as images:

1. Click or tap the **＋** button inside the composer.
2. Select one or more image files from your device.
3. Thumbnails appear above the text area confirming the images are attached.
4. To remove an image before grading, click the **×** on its thumbnail.

You can also paste an image from the clipboard while the text area is focused.  This is useful for screenshots or copied whiteboard work.

Attached images are sent to the LLM along with your text, so the grader can see both.  Up to five images may be attached per question.

### Grading

Once you have typed your answer (and optionally attached images), click the **Grade** button in the composer.  Usually within 5 to 10 seconds, you will see a response in the **Feedback** panel (on the right in desktop view and on a tab in mobile view).


While you wait, a line under your answer counts the seconds.  With a Claude model it also says what the grader is doing, such as "Writing the feedback" or "Checking rubric item 2 of 5".

For some questions, the **Feedback** panel also shows a summary of the Claude model's thinking while you wait.  Afterwards, open **Show thinking** above the feedback to read it.  The model can change its mind as it thinks, so go by the feedback and the score.  The thinking is not saved: it is gone when you reload the page or go to another question.

This feedback is meant to help you understand *why* something is correct or incorrect, not just whether you got it right.  You will also see a score for the problem.

You can revise your answer as many times as you like.  If the feedback points out something you missed, edit your answer and grade again.  Many students use this loop to check their understanding before submitting the final version.


## Saving and Loading Your Work

Your latest answer and grading results stay on the page, so you can generally switch views or come back later without losing anything.
If you want to save your results to a file, select the **Grade → Save Results…** menu option.  This creates a JSON file with:

- Your solution text
- Any attached images
- The feedback from the model
- The full explanation
- The grade result

The file is downloaded to your Downloads folder.  You can store it anywhere and reload it later with **Grade → Load Results…**.


---

## See all of your scores

Select **File → Switch View → Dashboard** for a table of the questions and your points on each. When you are done, make the file for Gradescope there. See
[Submit on Gradescope](./dashboard.md).
