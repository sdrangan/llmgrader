---
title: Questions on Your Slides
parent: Putting It Online
nav_order: 3.7
has_children: false
---

# Questions on Your Slides

If your lectures are [reveal.js](https://revealjs.com) pages in a public
repository, one command copies a question from the unit XML into a slide, and
later its solution. The text is in the page itself, so a lecture does not
depend on the portal.

The unit XML stays the only place you edit. The command marks what it wrote,
and `--check` tells you when a slide is out of date.

## Ask the agent

> Put the questions on the free-space slides.

> We did the two-port question in class. Add its solution to the slides.

The agent runs `llmgrader_fill_questions` and shows you what changed. It's free.

## Where it stops for you

1. **Before adding a solution**: which question, and that it becomes public.
   A solution stays in the repository's git history even after you remove it.
2. **Before pushing the public repo**: you look at the slides in a browser. A
   push reaches students.

## Setting up

You need the two repositories side by side: the private one with the unit XML,
and the public one with the slides. The command finds both through the files the
private one already has:

- `llmgrader_config.xml` lists the units. Give each an
  [`<id>`](./links.md#giving-units-a-short-id).
- `llmgrader_mcp_config.xml` names the public repo and its slide folders, as
  described in [Material from a Public Repository](../mcp/sources.md):

  ```xml
  <roots><root id="pub" path="../introwireless"/></roots>
  <code repo="https://github.com/sdrangan/introwireless" branch="main" root="pub"/>
  <materials>
    <kind id="slides" description="Lecture slides"/>
    <items kind="slides" source="mirror" path="units/*"/>
  </materials>
  ```

On the slide, name the question on an empty `<div>`:

```html
<section id="two-port-power-question" data-kind="question">
  <h1>Question: power through a two-port</h1>
  <div data-question="free-space/two-port-power"></div>
  <div data-question-link="free-space/two-port-power"></div>
</section>
```

The name is the unit's id, then the `qtag` in lower case with hyphens. The
second `<div>` is where [the script](./links.md#showing-the-question-on-your-own-page)
draws the link and QR code.

## Filling the slides

Run it from the private repo:

```bash
llmgrader_fill_questions                  # questions in every deck
llmgrader_fill_questions free-space       # one deck, by its folder's name
llmgrader_fill_questions --dry-run        # says what would change
llmgrader_fill_questions --check          # writes nothing, fails if out of date
```

It writes the question, its points and its figures. Text goes between two
`llmgrader:` comments, and everything outside them stays exactly as you wrote
it. Figures are copied to `question-figures/` beside the deck. It never commits
or pushes.

**Don't edit between the comments.** Change the unit XML and run it again. If
you did edit there, it leaves the deck alone and says so; `--force` replaces
your edit.

`create_soln_pkg` warns when a slide is out of date. After changing a question,
do both: push the slides, and upload the package. Until then the slide and the
portal can differ.

## Adding a solution

```bash
llmgrader_fill_questions free-space --solution free-space/two-port-power
```

This adds a slide after the question's, titled from the question's title. Its
title, notes and layout are then yours to edit. Later runs keep its text up to
date, but no run adds a solution you did not name.

- **A required question is refused**, since students may still be answering it.
  A question with no `<required>` element counts as required. Pass
  `--allow-required` to add it anyway.
- **To take it out**, before the next semester for example, use
  `--remove-solution free-space/two-port-power`. If you added notes or changed
  the slide, it asks for `--force`, so save those first.
- **A solution slide you wrote by hand** is never changed or removed.

The rubric and grading notes are never written, and neither are comments
(`<!-- -->`) in the XML.

## Shorter text for a slide

A full solution is often too long for a slide. Give the question a slide version
in the [unit XML](./unitxml.md#slide-versions):

```xml
<slide_solution><![CDATA[
  <ul>
    <li><b>a.</b> \((0.3)^2(10) = 0.9\) mW = &minus;0.5 dBm</li>
    <li><b>b.</b> \(10 - 0.9 = 9.1\) mW = 9.6 dBm</li>
  </ul>
  <aside class="notes">Subtract powers in mW, never in dBm.</aside>
]]></slide_solution>
```

`<slide_question>` does the same for the question. Notes placed here, as above,
come back each time you add the solution.

## Styling

The command writes content, not layout. Style it in the deck's CSS with
`.llmgrader-question-body`, `.llmgrader-question-points` and
`.llmgrader-solution`.
