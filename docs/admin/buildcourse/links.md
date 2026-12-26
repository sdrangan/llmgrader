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
https://<portal>/c/wireless/q/unit3/two-path-resolution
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
  <id>unit3</id>
  <name>Unit 3:  Multipath and Fading</name>
  <source>units/unit03/multipath.xml</source>
  <destination>unit3_multipath.xml</destination>
</unit>
```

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
