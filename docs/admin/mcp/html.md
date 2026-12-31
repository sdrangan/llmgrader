---
title: Lectures as HTML Pages
parent: Course MCP
nav_order: 2.8
has_children: false
---

# Lectures as HTML Pages

If your lectures are [reveal.js](https://revealjs.com) decks in a public
repository, the course MCP reads them there. A student's assistant gets each
slide's text, equations, notes and your description of its figure, and a link
that opens the live slide.

A push reaches students within ten minutes. There is nothing to export and no
package to rebuild.

## Ask the agent

> Serve the HTML slides in our public repository through the course MCP. Show
> me what students would get.

The agent adds the pattern below, runs `llmgrader_mcp_build --materials`, and
tells you which decks were skipped and why. It's free.

## Where it stops for you

1. **After the listing**: every deck and its unit.
2. **Before pushing the public repo**: the slides and their notes are public at
   once, and students' assistants read both.

---

## Set it up

Serve the repository as in [Material from a Public Repository](./sources.md),
with one item for each lecture folder:

```xml
<kind id="slides" description="Lecture slides, with interactive figures"/>
<items kind="slides" source="mirror" path="units/*"/>
```

Give each unit an [`<id>`](../buildcourse/links.md#giving-units-a-short-id) in
`llmgrader_config.xml`, and name it in the deck:

```html
<head>
  <title>Multipath, bandwidth and fading</title>
  <meta name="description" content="Why bandwidth decides which paths separate.">
  <meta name="llmgrader:unit" content="multipath">
</head>
```

The title, description and unit come from the deck, so a new lecture needs no
change to the config. A unit in the config or in `materials.xml` takes the place
of the deck's.

**A deck whose unit is not in `llmgrader_config.xml` is skipped**, so a draft
does not block an upload. The build says so:

```text
Skipped deck units/mimo/index.html: its unit, 'mimo', is not in llmgrader_config.xml
```

Add the unit and upload the package, and the deck is served. A deck that names
no unit is skipped too, unless a link or the config gives it one.

**The links need the site's address.** The repository's `_config.yml` must give
both `url` and `baseurl`, and the site must publish the folder the deck is in.

---

## What is read

| From the slide | What the assistant gets |
| --- | --- |
| `id` | `slide_id`: a permanent name for the slide |
| The first heading | Its title |
| The visible text | One line per block, with list letters and numbers written out. Equations stay as LaTeX, and an image gives its `alt` text. |
| `<aside class="notes">` or `data-notes` | The speaker notes |
| `data-describe` | The description of its figure |
| `<a href>` | Links to demos and labs, which get the deck's unit |

A deck is read, never run. **What JavaScript or an SVG draws is not in the
text**, so describe each figure in `data-describe`. There are no slide images.

**Give every slide an `id`, and never change or reuse one.** Links to
`#/fading-live` still work after you insert a slide. Links to a slide with no id
go by its position, and break.

Vertical slides are read in order. A slide with `data-visibility="hidden"` is
left out. The text of `data-markdown` and `data-external` slides is not in the
file, so it cannot be read.

Any other `.html` file, such as a figure, is not served. A deck may be up to
2 MB; keep its images in files of their own.

---

## Questions and solutions

A slide says what it is in `data-kind`, and which questions it is about in
`data-question`, as `unit/question`:

```html
<section id="two-path-question" data-kind="question">
  <h1>Question: can you separate the paths?</h1>
  <div data-question="multipath/two-path-resolution"></div>
</section>
```

[Questions on slides](../buildcourse/slides.md) says how to fill in the text.
An element left empty is not empty to the assistant: it gets the question's
text from the package.

| `data-kind` | What the assistant gets |
| --- | --- |
| `question` | If an open slide has the solution: a note that this is a worked example, with hints for a student who wants to try it first, and which slide has the solution. If not: a note that the question is for students to work out |
| `solution` | The slide, like any other, for the assistant to explain freely |

Any slide may have `data-question` on its `<section>`, with several references
separated by spaces. A concept slide then points to the questions that ask
about it.

The links go both ways. A slide gives each question and its page on the portal.
A question gives its slides. A past exam that only the MCP serves has no page on
the portal.

**A solution on a slide is a worked example.** The student can turn to it, so the
assistant shows it freely, and does so too when it gets the same solution from
[`get_solution`](./overview.md). To hold a solution back, add its slide after
class. In a deck of a kind that you mark
[`tutor`](./package.md), every slide comes with the instruction to show it only if the student asks.

---

## Check it

```bash
llmgrader_mcp_build --materials
```

lists each deck with its unit, and then what it skipped and what is wrong in a
deck: two slides with one id, a slide with no id, a tag that is never closed, a
`data-question` that matches no question. None of these stops the build, and the deck is still served.
