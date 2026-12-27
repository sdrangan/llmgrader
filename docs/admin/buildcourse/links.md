---
title: Linking to a Question
parent: Putting It Online
nav_order: 3.5
has_children: false
---

# Linking to a Question

Every question on the portal has its own address, so a slide, an email or a QR
code can open it directly:

```text
https://<portal>/c/introwireless/q/multipath/two-path-resolution
```

The address works on a phone, and it needs no change to your course.

## Getting the address

Open the question in the portal, choosing it from the **Unit** or **Question**
menu, and copy the address from the browser. The address follows the question
on screen, so a refresh keeps a student's place too.

You can also write one by hand. After `/q/` come two parts:

| Part | What it is |
| --- | --- |
| The unit | Its `<id>` in `llmgrader_config.xml`, or, if it has none, its name in lower case with a hyphen for each run of spaces and punctuation: `Unit 3:  Fading` is `unit-3-fading`. |
| The question | Its `qtag`, written the same way: `Two-path resolution` is `two-path-resolution`. |

A link that matches no question opens the course where it normally starts, with
a message saying what was not found.

## Giving units a short id

Unit names are long, and editing one breaks links made from it. Give each unit
you mean to link to an `<id>`:

```xml
<unit>
  <id>multipath</id>
  <name>Unit 3:  Multipath and Fading</name>
  <source>units/multipath/multipath.xml</source>
  <destination>multipath.xml</destination>
</unit>
```

Name the topic, not the unit's number: an id must never change once a link is
out, and `unit3` is wrong as soon as you insert a unit before it.

It may hold lower-case letters, digits, hyphens and underscores, and no two
units may share one. `llmgrader_validate` checks it. Rebuild and upload the
package for it to take effect. Adding an `<id>` later does not break links
that use the name.

**What breaks a link:** changing the unit's `<id>`, its name if the link uses
the name, or the question's `qtag`. If two qtags in a unit differ only in
punctuation or case, their short forms are the same; `llmgrader_validate` warns
you, and a link has to spell the `qtag` out in full.

## What a student sees

The question opens ready to answer. If they click **Sign in**, they come back to
the same question.

Answers are saved in the browser they were typed in. A student who opens a link
on a phone does not see answers from their laptop, and work done on the phone
is not in the submission they download on the laptop.

## Showing the question on your own page

A web page on your course's site can show the question itself, not only a link
to it. The page names the question, and the text, figures and points come from
the portal. For lecture slides, [write the text into the slide](./slides.md)
instead, so a lecture does not depend on the portal; the script below then adds
only the link and QR code.

1. Download the script from your portal, at
   `https://<portal>/static/js/llmgrader-question.js`, and commit it to the
   course site. Don't edit it, and don't load it from the portal: the link has
   to appear even when the portal is down.
2. In the page's `<head>`, name the portal and course, and load the script:

   ```html
   <meta name="llmgrader:portal" content="https://<portal>/c/introwireless">
   <script src="llmgrader-question.js" defer></script>
   ```

3. Where the question goes, put an empty element:

   ```html
   <div data-question="multipath/two-path-resolution"></div>
   ```

The page shows a QR code and an **Answer in LLM Grader** link at once, and the
question when it arrives. If the portal does not answer, the link and code
stay. If the reference is wrong, the page says so in a red box.

**The QR code on a slide.** A question can fill a slide and push the code off
the bottom, and a small code cannot be scanned from the back of a room. To put
the link and a larger code somewhere else, add a second empty element, and the
question leaves its own out:

```html
<div data-question-link="multipath/two-path-resolution"></div>
```

As a rule of thumb, a code scans from about ten times its width on the screen.
Set the size with `.llmgrader-question-qr { width: 12em; }`.

**Equations** are typeset by the page's own MathJax or KaTeX (with its
auto-render extension). The question takes the page's fonts and colors.

**On a reveal.js `<section>`**, `data-question` shows nothing. It only records
which question the slide is about.

**A change to a question** reaches the page within five minutes of uploading
the package. The text is public: anyone with the page can read it, as on the
portal. Solutions, rubrics and grading notes are never sent.

**Trying it before you upload.** A page opened from a local server can use a
portal running on the same computer. A published page cannot; the browser
blocks it.
