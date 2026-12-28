# Plan: lectures written as HTML pages

**Status: approved (2026-12-26). Phases 1, 2, 2b, 3a and 3b are built; the rest is not.**
Departures so far: the link and QR code appear at once instead of after a
timeout; `data-question-link` places them apart from the question, since the
sample's question pushed the code off its slide; and a unit `<id>` is checked
against the other units now, and against material units from phase 3a, when
materials start to use it.
**Revised and approved 2026-12-27; phase 2b is built:** a question's text, and its solution
when asked for, are written into the deck by a command (section 8, phase 2b).
This reverses the decision to keep no copy in the public repo.
**Phase 3a (2026-12-27)** was tried on `units/free-space`, 58 slides. Departures:
a deck whose unit the course does not have, or that names none, is skipped and
reported rather than failing the build; a slide made at run time keeps its
number and says that its text cannot be read; an id of digits alone is linked
by position, since reveal.js reads it as one.
The course is now `introwireless`, with decks under `units/<topic>/` and unit
ids that name topics, not numbers.
Written against `b6ef33c`, from the brief and sample deck of the same date,
then revised the same day: questions shown on the course's own pages, and
figures shown inside the Claude chat, are now part of it.
**Phase 3b (2026-12-27)** follows sections 5, 6 and 8. Added while building: a
solution slide with no heading is titled "Solution", so that its first line, which
may be the answer, is not listed; a stack marked as a solution covers its slides.

The spring 2027 wireless course (ECE-GY 6023, public repo
`sdrangan/introwireless`) teaches from reveal.js decks on GitHub Pages, with
interactive figures. LLM Grader cannot read them: `.html` is not a servable
file type, so the only route today is a PDF export, which loses the notes,
the slide ids, the figure descriptions and the figures themselves.

This plan makes an HTML deck one more file read in the existing `slides`
format. The material tools stay the same four, pptx decks keep working, and a
slide and a portal question can each name the other. It then goes two steps
further: a slide **shows** a portal question in place, as text a command
writes into the deck, and Claude **shows** a
course figure in the chat.

```
"I don't get why the gain jumps around."
  search_materials(course_id, "fading")
    -> multipath  slide 3 "Fading is paths you can't separate"
  read_material(course_id, "multipath", slide_id="fading-live")
    -> text, notes, figure_description
       view_url  https://sdrangan.github.io/introwireless/units/multipath/index.html#/fading-live
       figure    .../fig-fading.html?scene=room&bw=20, and what bw accepts
"Open this, press Sweep, then raise the bandwidth to 400:  ...?scene=room&bw=400"
```

## Recommendations in brief

| Question | Recommendation |
|---|---|
| 1. Reading a deck | Recognise it by contents; parse the source, never run it; keep LaTeX as text |
| 2. Mirror or package | Mirror only |
| 3. Slide images | None in the first version |
| 4. Permanent ids | `slide_id` beside `page`; `view_url` opens the live slide |
| 5. Solution slides | `data-kind="solution"` is served as `tutor`; hold one back by not adding it to the deck |
| 6. Slides and questions | `multipath/two-path-resolution`: a new optional unit `<id>`, and the qtag as a slug |
| 7. One-question link | `/c/<course>/q/<unit>/<question>`; ship first, with a fix for two open tabs |
| 8. Figure settings | A JSON block of settings in the figure's own file, returned with the slide |
| *Added:* questions on the course's pages | The slide names the question; `llmgrader_fill_questions` writes its text in. A script fetches it only where nothing was written |
| *Added:* solutions on slides | The same command, one named question at a time; the source is the unit XML |
| *Added:* figures in the Claude chat | An MCP App, after a trial with one figure; the live link stays the fallback |
| 9. Authoring | A new skill with a template and a free check; the look belongs to the course |

## Findings that shaped this

Things in the code or the sample that the brief does not mention.

- **Two tabs can already lose a student's work.** The portal keeps all
  answers for a course in one `localStorage` entry. Each tab loads it once and
  writes its whole copy back on every edit (`saveSessionState` in `app.js`),
  and nothing listens for another tab's change. So an older tab's next
  keystroke erases what was typed in a newer one. This is rare today. Links
  that open a question in a new tab would make it common, so the fix ships
  with them.
- **Sign-in is not in the way.** No course page or grading call requires it.
  Only a click on **Sign in** loses the student's place, because
  `/auth/login` always returns to `/`.
- **A phone starts empty.** Saved answers and a student's own API key live in
  the browser. A student who scans a QR code has neither on the phone. Grading
  there works only if the portal has a shared key (admin preferences), and
  what they answer cannot join the submission they download on a laptop.
- **Files are dropped silently.** `read_servable` returns nothing for a file
  it will not serve, whether it is too large or of an unknown type. For a
  deck, the build has to say so.
- **Claude cannot embed a GitHub Pages site.** Its rules for a page embedded in
  the chat require the site to send a `frame-ancestors` header, and Pages
  cannot set headers. Anything shown in the chat has to come from the portal.
- **Another site cannot read a question from the portal.** It sends no CORS
  header, and `/unit/<name>` returns a whole unit, with more than a slide
  should show.
- **Notes on a question slide can give the answer away.** The sample's name
  the common mistake in part (c). They are public in the page source, and the
  assistant reads them.
- **So can titles.** "Solution: a 3 cm move takes you from peak to null" would
  appear in `get_material`'s outline, which carries no tutor instruction.
- **The sample states one figure's settings twice**: `data-figure` says
  `fig-fading.html`, the iframe says `fig-fading.html?scene=room&bw=20`. Two
  copies will drift.

---

# Design

## 1. Reading a deck

**Recognised by contents.** A mirrored `.html` file is a deck if it has an
element of class `reveal` containing one of class `slides` with at least one
`<section>`: the markup reveal.js itself requires. Any other `.html` file is
not served as a part. This keeps the rule of `unified_materials.md`, that
format follows from the file. *Rejected:* a config attribute, which is one
more thing to forget and can disagree with the file.

**Parsed, not run**, with the standard library's `html.parser`: no browser and
no new dependency on the portal. A throwaway parser of about 30 lines
recovered all five sample slides, with equations, question parts and notes
intact.

| Slide field | From |
|---|---|
| `title` | the first heading in the slide, else its first line of text |
| `text` | the visible text, one line per block. List numbering is written out (`a.`, `1.`), since questions refer to their parts; tables and `<pre>` keep their shape; an image gives its `alt` |
| `notes` | `<aside class="notes">`, or reveal's `data-notes` |
| `description` | `data-describe` |
| `links` | every `href` |
| `slide_id`, `kind`, `questions`, `figure` | `id`, `data-kind`, `data-question` (on the slide or inside it), `data-figure` |

Left out: `<script>`, `<style>`, `<svg>`, `<button>`, `aria-hidden`
elements, and anything JavaScript draws, such as the sample's header strip.
LaTeX stays as written, as question text does today.

**Vertical slides are supported.** A `<section>` holding other `<section>`s is
a stack, and its inner sections are the slides, numbered in reading order.
reveal links to them by id in the same way. A slide with
`data-visibility="hidden"` is skipped, as reveal skips it.

**Not supported:** `data-markdown` and `data-external` slides, whose content
is made at run time. The check reports each one, and the rest of the deck is
served.

**A bad deck never blocks a sync.** A commit with a duplicate id or an
unclosed tag is still served as well as it parses. The build and the deck
check report the problem.

## 2. Mirror, not package

The decks are public, change often, and must match the live site, so they come
from the mirror: a push reaches students within ten minutes. No new config
element is needed. `<items>` makes one item per lecture folder.

- **Size.** The 256 KB limit protects line-by-line reading of a text file. A
  deck is parsed and served a slide at a time, so it gets its own limit of
  2 MB. The sample is 11 KB; only inlined images would come close.
- **Docs-page rules do not apply.** Those cover `docs=` folders, which serve
  Markdown only. A deck is named by `path=`.
- **Point at a folder, not a file.** An item whose `path` is one `.html` file
  would fetch that file and not the figures beside it. The build reports it.
- **Unit, title and description come from the deck** (`<meta>` and `<title>`,
  below), so a new lecture needs no config change and no upload. The config
  and `materials.xml` can still override them.
- **A folder's name is its item's id.** `units/multipath/` is the item
  `multipath`, and its unit's id is `multipath` too. That is not a clash: a
  tool takes one or the other, never either.
- **A folder with no `index.html` yet is skipped, and reported.** Every topic
  can have its folder from the start.
- **Links between items keep working.** A slide that links to a lab gives the
  lab its unit, as pptx slides do now. `_slide_refs` reads package decks only
  and has to include mirrored ones.

A package item naming an `.html` file stays an error, with a message pointing
to the mirror. *Rejected for now:* reading decks from the package too. The
parser could, but no course has a private HTML deck.

## 3. Slide images: not yet

The first version serves text, notes and the author's description. For these
decks that is more than the text of a pptx gives, since the figure has already
been put into words by the person who drew it, at no cost. `read_material`
says no image is available and to open `view_url`.

*Rejected:* a browser on the portal (one small worker), and rendering during
the package build (the images would lag behind the pushed deck). If text
proves too little, the course repo's CI should render `<slide_id>.jpg` files
and publish them with the site. A slide record already has an `image` field,
so nothing here blocks that. Phase 2 ends with a check of whether it is
needed.

## 4. Permanent ids

- `read_material` gains `slide_id`, an alternative to `page`. Both come back
  in every result, search hit and outline that names a slide. `page` stays,
  for pptx, PDFs and "slide 12".
- `view_url` is the live slide, `<site>/<path>#/<slide_id>`. It is now given
  whether or not there is an image; today it depends on one.
- Inserting or moving slides breaks nothing. Renaming or deleting an id breaks
  links to it, so the convention is that an id is never changed or reused.
- An unknown `slide_id` is an error that lists the deck's ids. A slide with no
  id is served by number, linked by position, and reported.

*Rejected:* letting `page` take a number or an id. Two types in one argument
is harder for assistants, and the usage log keeps `page` as an integer. The
log gains a `slide_id` column.

This assumes the published path equals the path in the repo, which is true
when Pages builds the branch from its root, with Jekyll or without. A site built
from `docs/` would not publish `units/` at all.

## 5. Solution slides

**A slide can tighten its item's policy, never loosen it.** In an `open` deck,
a `data-kind="solution"` slide is `tutor`:

- `read_material` returns it with `TUTOR_INSTRUCTION`;
- a search hit on it is marked, as for a tutor item today;
- `get_material`'s outline gives its title without an excerpt, and carries
  the instruction when the deck has such a slide.

Only `solution` does this. No slide can ask for `private`: the repo is public,
so that would promise something false.

**A question slide** stays `open`, and its result adds a line saying that it
is a question posed in class and which slide has the solution. The assistant
then knows not to work it through unasked.

**Holding a solution back means not adding the slide until after class.** It
waits in the private unit XML, and `--solution` (section 8) writes it into the
deck. *Rejected:* a release date in LLM Grader. The mirror and
every student can read the public branch, so hiding the slide in the MCP, or
stripping it from the site in CI, would still leave it one click away.

## 6. Linking slides and questions

**A reference is `<unit>/<question>`**, such as `multipath/two-path-resolution`.

- **Unit:** a new optional `<id>` on `<unit>` in `llmgrader_config.xml`. It
  follows the pattern of the other ids and is unique, including against
  material units. Without one, the unit's name as a slug works
  (`unit-3-multipath-and-fading`).
- **Question:** the qtag as a slug: lower case, with each run of other
  characters becoming one hyphen. `Two-path resolution` gives
  `two-path-resolution`, so qtags stay readable in the portal's menu.
  `llmgrader_validate` warns when two qtags in a unit share a slug.

One resolver serves the build, the MCP and the portal's links, so a reference
that works in one works in all. *Rejected:* full unit names (long, with double
spaces), the `<destination>` file name (nobody expects renaming a file to
break a link), and a new permanent id on every question (a second name for
what a qtag already identifies).

`data-question` may hold several references separated by spaces, and may be on
any slide: on a concept slide it means "this teaches what that question asks".

- `get_question` gains `slides`, each with its item, page, `slide_id`, kind,
  title and `view_url`, and `portal_url`, the link from section 7. It never
  waits for the mirror: with no copy yet, `slides` is left out.
- `read_material` gains `questions`, each with its unit, qtag and
  `portal_url`. A past exam, which only the MCP serves, has no `portal_url`.

**References that match nothing are reported and do not stop the build.** The
build stops today on config errors. This is different: a deck is often written
before its questions, and a draft of lecture 9 should not block an upload for
lecture 3. On the portal, an unmatched reference is left out.

## 7. A link that opens one question

`https://<portal>/c/introwireless/q/multipath/two-path-resolution`

- The server resolves it and serves the normal page with that question
  selected. A reference that matches nothing opens the course with a message
  naming what was not found, never a different question in silence.
- As the student changes question, the address follows without reloading. A
  refresh keeps their place, and any question can be shared by copying the
  address.
- **Sign-in returns to the same page.** `/auth/login` takes `next`, accepted
  only as a path on this portal, so it cannot redirect elsewhere.
- **The two-tab fix.** A save re-reads storage and replaces only the question
  being edited, and a tab picks up other questions' changes as they happen.
  With the same question open in two tabs, the last edit wins.

Every course gets this with no change. *Rejected:* `?unit=&question=`. It is
longer in a QR code and makes the page's JavaScript do the resolving.

## 8. Questions and solutions on the course's own pages

A question slide holds a reference, and a command writes the text in:

```html
<section id="two-port-power-question" data-kind="question">
  <h1>Question: power through a two-port</h1>
  <div data-question="free-space/two-port-power"><!-- llmgrader:question free-space/two-port-power 5c1e0b7a94d2 (generated: edit the unit XML) -->
  ...the question and its points...
<!-- /llmgrader:question --></div>
  <div data-question-link="free-space/two-port-power"></div>
</section>
```

**Decision, 2026-12-27: static text is the normal way.** The first version of
this plan rejected question HTML in the public repo, because it is a second
copy to keep up to date. That is reversed:

- **A lecture must not depend on the portal.** If it is down today, the slide
  shows a link and no question.
- **Solutions belong on slides too**, and the portal can never serve those.
- **The tutor and search then read what the student sees**, from the deck.

The objection still holds, and this is the answer to it: nobody writes the copy
by hand, each copy records what was written, and `--check` fails when one no
longer matches the unit XML. What `--check` cannot do is run itself, so
`create_soln_pkg` and `llmgrader_mcp_build` also print a warning for each copy
out of date. It is a warning, since a stale slide should not block an upload.

`--check` compares the deck with the local XML, not with the portal. After an
edit, the slide changes on a push and the portal on an upload, so do both.

### The command

`llmgrader_fill_questions` runs in the private repo, like `create_soln_pkg`.

```
llmgrader_fill_questions                  # questions in every deck
llmgrader_fill_questions free-space       # one deck, by its folder's name
llmgrader_fill_questions free-space --solution free-space/two-port-power
llmgrader_fill_questions free-space --remove-solution free-space/two-port-power
llmgrader_fill_questions --check          # writes nothing, fails if out of date
llmgrader_fill_questions --dry-run        # says what would change
```

- **It finds everything in the two configs.** `llmgrader_config.xml` maps units
  to XML; in `llmgrader_mcp_config.xml`, the mirror `<items>` patterns and the
  `<code>` root give the deck folders. `--config` and `--root ID=PATH` work as
  in `llmgrader_mcp_build`. With no config in the current directory, it stops
  and says to run from the solutions repo. It does not search parent folders,
  and the public repo never names the private one.
- A deck is recognised by its contents (section 1), and a reference is resolved
  by `question_refs.py` (section 6).
- It calls no model, uses no network, and never commits or pushes.

**A question.** Every `data-question` `<div>` on a `data-kind="question"` slide
gets the question text and the points line, with the class names the script
uses, so one set of CSS rules serves both. It must name exactly one question.

**A solution** is written only by `--solution`, which names one question and may
be repeated. With no solution slide for that question in the deck, one is
inserted directly after the question slide, with `data-kind="solution"`,
`data-question` on the `<section>`, and a heading made from the question
slide's ("Question: X" becomes "Solution: X"). Otherwise the part between the
markers is refreshed.

- **The slide's id** is the question slide's, with a final `-question` replaced
  by `-solution`: `two-port-power-question` gives `two-port-power-solution`. An
  id without that ending gets `-solution` added. An existing solution slide is
  found by `data-kind` and `data-question`, never by id.
- **A solution slide with no markers was written by hand.** The command leaves
  it alone, says so, and never adds a second one.
- A plain run refreshes a solution already in the deck. It never adds one.
- **A required question is refused**, unless `--allow-required` is given. No
  `<required>` element counts as required, as it does on the portal. If a
  question becomes required while its solution is in a deck, a plain run and
  `--check` report it and do not refresh it.
- Adding one prints that it becomes public on the next push, and stays in the
  git history.
- `--remove-solution` deletes the slide and the figures only it used. It prints
  that earlier commits still hold it. If the slide has hand-written notes or
  other changes outside the markers, it refuses without `--force`.

**What is never written, in any mode:** rubric and grading-note text, and HTML
comments found in the XML, which may be notes to the author.

### Keeping the rest of the deck intact

- **Everything outside the markers stays byte for byte the same**, line endings
  included. The parser only finds positions; the file is edited as text and
  never written back from a parsed tree.
- **The opening marker holds a short hash of the text between the markers**,
  with line endings normalised, since git changes them on Windows. A hash that
  does not match means a hand edit, and the deck is left alone without
  `--force`. A hash that matches different XML means out of date. The hash
  covers only text that is already public.
- **A deck is written whole or not at all.** Other decks still are, and the exit
  code is 1 if anything was refused.
- **An unknown reference** is reported with the deck, the slide id and the
  question. The rest of the deck is filled: a draft slide may come before its
  question.
- **LaTeX is made safe for HTML.** Inside `\(..\)`, `\[..\]` and `$$..$$`, a bare
  `&`, `<` or `>` is written as an entity, which the browser turns back before
  KaTeX sees it. Without this, `a<b` starts a tag. Outside equations the HTML is
  copied as written, and is refused if its tags do not balance or it has a
  `<section>` or `<script>`, any of which would break the deck.

**Figures.** Each `/pkg_assets/` image in the written text is found through
`<assets>`, copied to `question-figures/` in the deck's folder, and named by a
relative address. The command owns that subfolder, so it can replace and
remove files there without touching a figure drawn for the deck. It deletes only
a figure it had written into the deck and no page uses any more. An image used
only by a solution is not copied until that solution is written. A copy is named
by its whole packaged path (`free_space_images-two_port.png`), so two units'
images never clash; a leading `_` is dropped, for Jekyll.
`--check` compares the images too.

### Slide versions in the XML

A full solution is usually too long for a slide. `<question>` gains two optional
elements, each HTML in CDATA:

| Element | Used in place of |
|---|---|
| `<slide_question>` | `<question_text>` |
| `<slide_solution>` | `<solution>` |

Without one, the full text is used. They hold content, with no layout options;
layout is the deck's CSS. `<slide_solution>` may hold an
`<aside class="notes">`, which reveal.js finds at any depth, so the spoken
explanation stays in the private repo with the solution and returns next
semester.

**They are never loaded into a served question.** Only this command and the
validator read them, so neither can reach the student API, the public
question address, `get_question` or a prompt. `slide_solution` also goes in
`STUDENT_EXCLUDED_FIELDS`, in case someone loads it later, and a test puts
sentinel text in both and looks for it in each of those places.

This replaces `held/` in `introwireless-soln`.

### The script, where nothing was written

`llmgrader-question.js` still fills an empty `data-question` element from the
portal: a deck before its first fill, or a docs page, which the command does
not touch. It already skips an element with content. It gains the link and QR
code for a filled question with no `data-question-link` on the page.

- **The portal's side** is `GET /c/<course>/api/question/<unit>/<question>`,
  returning the unit, qtag, question HTML, parts with points, and the portal
  link. Fields are listed one by one, not filtered from the full question, so
  a solution, rubric or grading note added later cannot leak. Asset addresses
  are made absolute. It is readable from any site, without cookies, since
  everything in it is already public. It returns `<question_text>`, never the
  slide version.
- **Load.** One short request each, cached for a few minutes. It reads memory
  and waits on nothing, which matters with one worker.
- **If the portal does not answer** within a few seconds, the slide shows the
  link alone.
- **The script is copied into the course repo** from the template, so the link
  still appears when the portal is down.
- **The tutor reads the question too.** If the slide has static text, that is
  what it reads, and nothing is added. For an empty element the server fills in
  the text from the package when it serves or searches the slide.

*Rejected:* an iframe of a portal page, which cannot take the deck's style or
fit its height to a slide; a build step in the public repo's CI, which would
need access to the private one; and a separate config for this command, since
the two there are already say everything.

**An answer box in the slide** is not part of this. It raises whose key pays
and how the work reaches a submission.

## 9. Figure settings

A figure is a standalone HTML file whose settings are in its query string. It
says what it accepts in a block that browsers ignore:

```html
<script type="application/json" id="figure-settings">
{"about": "Two or more paths, seen by a receiver of limited bandwidth.",
 "settings": {
   "scene": {"values": {"room": "five paths", "wall": "two paths"}, "default": "room"},
   "bw":    {"min": 10, "max": 1000, "unit": "MHz", "default": 400, "about": "bandwidth"},
   "cm":    {"min": -25, "max": 25, "unit": "cm", "default": 0, "about": "receiver movement"}}}
</script>
```

A slide names its figure in `data-figure`, with the settings it opens with.
`read_material` returns `figure`: its `url` as the slide shows it, its
`base_url`, `about` and `settings`. The tool's description says to build a link
from `base_url` and those settings and never to invent one. The check tests
each `data-figure` against the figure's own block: the file exists, every
setting is known, and each value is in range.

- `data-figure` is the only copy; the template's script sets the iframe from
  it. For a deck with only an iframe, the iframe's `src` is used.
- A figure may be in another topic's folder (`../multipath/fig-fading.html`),
  since the mirror fetches the whole `units` tree.
- Figure source is not served as a part. It would fill search results with
  drawing code.

*Rejected:* listing the settings in the config or on the slide, away from the
code that reads them, and a tool that builds the link, since assistants can
write a query string.

## 10. Figures shown in the Claude chat

A link sends the student out of the conversation. With MCP Apps, a tool result
can carry an HTML view that opens in the chat. The student asks why the gain
jumps, Claude opens the fading figure at 20 MHz, the student drags the
slider, and Claude can see the setting at the next message.

What the documentation says (checked 2026-12-26):

- Claude on the web and desktop show these views. Its pages disagree about
  phones. ChatGPT documents support; nothing was found for Gemini.
- The HTML comes from our server. A view can send its state to the model for
  the next turn. The `mcp` package we use already supports this
  (`mcp/server/apps.py`).
- **Not confirmed:** how Claude treats scripts loaded from other sites, and
  whether our setup (stateless, POST only, no open streams) is enough.

**So it starts as a trial with one figure**, before any design is fixed: a
`show_figure(course_id, id, slide_id, settings)` tool. The portal takes the
figure from its mirror, writes the figure's own scripts into the page, and
serves it as one self-contained view. That avoids the question of outside
scripts, and the sample figure already needs only one local file.

The trial passes if, on Claude web and desktop, the figure opens at the
requested settings, can be dragged, and tells Claude its current ones, and if
an app that cannot show it still gets a useful text answer with the link. It
sits behind its own environment variable, off by default, so turning it off is
the rollback.

**Whole slides come after, if the trial passes.** They are harder: a slide
needs its deck's styles, equations and scripts, which today come from other
sites. If the trial fails, `figure` with its live link remains, and nothing
else in the plan depends on it.

*Rejected:* embedding the course site in the chat, which Pages' lack of
headers rules out, and having Claude rebuild the figure as an artifact, which
would not be the instructor's figure and could get the physics wrong.

## 11. Authoring

**A new skill, `llmgrader-html-decks`**, rather than a phase of
`llmgrader-course-authoring`: it is a different job, usually in a different,
public repo. It holds the conventions below, a one-slide-at-a-time procedure,
and a `template/` with a small deck and one figure. Its stops:

1. After the outline, before writing slides.
2. After each group of slides, shown in a browser. Whether a slide teaches
   well is the instructor's judgment.
3. Before pushing. The repo is public and the portal follows it, so a push
   reaches students, solutions included.

The installer copies every skill today. It gains a way to install just this
one, so a public slides repo does not carry the exam-grading skill.

**The check is `llmgrader_validate <deck.html or folder>`**: free, and needing
nothing but the deck, so it runs in the public repo.

| Error | Warning |
|---|---|
| Not a deck; over 2 MB | A slide with no id, notes, or `data-kind` |
| A duplicate id | A slide with an `<svg>`, `<canvas>`, `<iframe>`, image or `data-figure` and no `data-describe` |
| An unknown `data-kind` | A question or solution slide with no `data-question` |
| A figure file that is missing, or a setting it does not accept | A figure with no settings block; `data-figure` and the iframe disagreeing |
| | A slide made at run time; no unit |

Whether references match needs the units, so `llmgrader_mcp_build --materials`
checks that in the private repo.

**LLM Grader owns the attributes, the check and a plain template. The course
owns its look**: theme, header strip and shared drawing code. `llmgrader_guide`
gets a sentence saying slides can be pptx or HTML, and that the skill covers
HTML.

---

# Slide conventions

Written to be copied into the `introwireless` repo's `CLAUDE.md`.

> **Decks.** One folder per topic, `units/<topic>/`, holding `index.html` and
> its figures. Topics have names, never numbers: `units/multipath/`. The
> published path is the path in this repo, so a folder is never renamed once
> students have links to it.
>
> **Jekyll copies a deck as it is**, as long as the file has no front matter
> (no `---` block at the top) and no folder or file name starts with `_`.
>
> In `<head>`:
>
> ```html
> <title>Multipath, bandwidth and fading</title>
> <meta name="description" content="Why bandwidth decides which paths separate.">
> <meta name="llmgrader:unit" content="multipath">
> <meta name="llmgrader:portal" content="https://PORTAL/c/introwireless">
> ```
>
> Each slide is a `<section>` with:
>
> | On the slide | Rule |
> |---|---|
> | `id` | Required. Lower case with hyphens. Never changed or reused once pushed. |
> | `data-kind` | Required: `concept`, `figure`, `question` or `solution`. |
> | `data-describe` | Required if the slide has a figure. Say what it shows and what to notice, for someone who cannot see it. |
> | `data-question` | On a `question` slide, on a `<div>` that `llmgrader_fill_questions` fills. On a `solution` slide, or one that teaches the question, on the `<section>`. `multipath/two-path-resolution`: the unit's id, then the qtag in lower case with hyphens. |
> | `data-question-link` | On another empty `<div>` on a `question` slide: the link and a QR code large enough to scan from the back of the room. |
> | `data-figure` | The figure file, with the settings it opens with. The only place they are written. |
> | `<aside class="notes">` | The spoken explanation. |
>
> - One heading per slide, the first thing in it.
> - Put text and equations in the HTML, not in JavaScript. Only what is in the
>   source reaches the tutor.
> - Never copy a question or solution into a slide by hand, or edit between the
>   `llmgrader:` markers. Change the unit XML in the private repo, then run
>   `llmgrader_fill_questions` there.
> - Notes are public, and students' assistants read them. On a question slide,
>   keep the common mistake out of the notes and put it on the solution slide.
> - A solution slide's title does not state the answer.
> - Do not add a solution slide until the class has seen the question. Then run
>   `llmgrader_fill_questions <topic> --solution <topic>/<question>`.
> - Each figure is a standalone HTML file with a `figure-settings` block, and
>   every setting works from the query string. Its scripts are files in this
>   repo, never loaded from another site, so it can be shown in the chat.
> - Run `llmgrader_validate units/<topic>` before pushing.

To follow these, the sample deck needs its `<meta>` tags, settings in slide
3's `data-figure`, slide 4's question replaced by a reference and filled, a settings block in `fig-fading.html`, a new title on the
solution slide, and the "common mistake" sentence moved from slide 4 to 5.

# Config for `introwireless`

In the private `introwireless-soln`, `llmgrader_config.xml` gives each unit an id:

```xml
<unit>
  <id>multipath</id>
  <name>Multipath and Fading</name>
  <source>units/multipath/multipath.xml</source>
  <destination>multipath.xml</destination>
</unit>
```

and `llmgrader_mcp_config.xml` is, in full:

```xml
<llmgrader_mcp>
  <roots>
    <root id="pub" path="../introwireless"/>
  </roots>
  <code repo="https://github.com/sdrangan/introwireless" branch="main" root="pub"/>
  <materials>
    <kind id="slides" description="Lecture slides, with interactive figures"/>
    <kind id="lab" description="Lab instructions and starting files"/>
    <items kind="slides" source="mirror" path="units/*"/>
    <items kind="lab" source="mirror" path="labs/*"/>
  </materials>
</llmgrader_mcp>
```

Only `<id>` is new in either file. The site's address comes from the public
repo's `_config.yml`, which must give both parts, or no slide gets a link:

```yaml
url: "https://sdrangan.github.io"
baseurl: "/introwireless"
```

# What changes

| Where | Change |
|---|---|
| `services/deck_html.py` (built in 2b) | Finds a deck's slides and elements, as offsets into its text |
| `coursemcp/html_deck.py` (new) | On top of it, the text, notes and problems of each slide, and the deck check |
| `coursemcp/code.py` | A snapshot also holds decks and figure settings; the live-slide link |
| `coursemcp/catalog.py` | Mirrored decks as `slides` parts; slide policy; question links; slide links from mirrored decks |
| `coursemcp/server.py` | `slide_id`, `questions`, `figure`, `slides`, `portal_url`; tool descriptions, which now say "look at the image" |
| `coursemcp/usage.py`, `services/mcp_usage.py` | `slide_id` as an argument and a column |
| `services/` (new module) | The reference resolver, used by the portal, the MCP and the build |
| `routes/api.py` | The public one-question address; `slide_solution` in `STUDENT_EXCLUDED_FIELDS` |
| `services/fill_questions.py`, `scripts/llmgrader_fill_questions.py` (new) | Filling, checking and removing questions and solutions in decks |
| `unit.xsd`, `services/authoring_check.py` | `<slide_question>`, `<slide_solution>`: images resolve, tags balance |
| `create_soln_pkg`, `llmgrader_mcp_build` | A warning for each static copy out of date |
| `static/js/llmgrader-question.js` | The link and QR code for a filled question |
| `coursemcp/` (trial) | `show_figure` and its view, behind an environment variable |
| `routes/api.py`, `static/js/app.js`, `menu.js` | The question link, `next`, the two-tab fix |
| `llmgrader_config.xsd` | Optional `<id>` on `<unit>` |
| `services/authoring_check.py` | Deck check; warning for qtags that share a slug |
| Docs | New `docs/admin/mcp/html.md`; `sources.md`, `package.md`, the unit and link docs, `CHANGELOG.md` |
| `agent/` | The new skill, its template (listed in `package-data`), the installer option, a line in the guide |

**Existing courses do nothing.** hwdesign's pptx decks, config and tool results
stay as they are, apart from the added fields. A portal needs the new release,
and `LLMGRADER_MCP_CODE` set to serve decks. claude.ai caches tool
definitions, so reconnect once to see `slide_id`, and again for `show_figure`.

# Phases

One PR each. Each updates its docs and `CHANGELOG.md`.

**1. The one-question link.** Unit `<id>`, the resolver, the route, address
following, `next`, the two-tab fix.
*Tests:* a link by id and by slugged name; a double-spaced unit name; an
unknown question gives a message; `next` refuses another host, `//host` and a
backslash form; UI tests on desktop and phone sizes; an answer typed in tab A
survives an edit in tab B.

**2. Questions on the course's pages.** The public address and
`llmgrader-question.js`, tried on the sample's question slide.
*Tests:* the response has exactly the listed fields, with sentinel text in the
solution, rubric and grading notes never appearing; figure addresses are
absolute; another origin can read it, and no other route; an unknown question;
the script falls back to the link when the portal is down or slow.

**2b. Static questions and solutions.** `llmgrader_fill_questions`, the two XML
elements, the script's change, the warning in the two builds; the docs, the
slide conventions and the `llmgrader-course-authoring` skill. It needs only
phases 1 and 2, and it writes the deck finder that phase 3a then uses. The
MCP's half of section 8 comes with 3a and 3b, since nothing reads a deck yet.
*Tests*, on a made-up solutions repo and public repo side by side: a question is
filled, and a second run changes nothing; the rest of the deck is byte for byte
the same, with LF and with CRLF; a plain run writes no solution text and copies
no solution-only image; no mode writes rubric, grading-note or comment text;
the sentinel test above; a required question's solution is refused, and so is
one with no `<required>`; `--check` fails after the XML or a figure is edited
and passes after a refill; a hand edit is kept; a hand-written solution slide is
kept and not doubled; a 2 by 2 matrix and `a<b` survive, read back through an
HTML parser; an unknown reference names the deck, slide and question; add then
remove gives back the original file.
*First use:* `free-space/two-port-power`.

**3a. Reading decks.** The parser, mirrored decks, `slide_id`, live links, the
usage column. The sample deck becomes `tests/fixtures/html_deck/`, revised to
the conventions.
*Tests:* the five slides' titles, equations, lettered parts and notes; vertical
and hidden slides; duplicate and missing ids; an oversized deck is reported;
inserting a slide leaves every `slide_id` result unchanged; one malformed deck
leaves the rest served; the JSON payload is the last block, for Gemini; the
pptx tests pass untouched.
*Then:* ask an assistant about ten questions on the fixture through the MCP,
written by us, and note any that needed a picture. That decides phase 6.

**3b. Policy and question links.** Slide-level `tutor`, `data-question` both
ways, `portal_url`, the build's report.
*Tests:* a slide with static text returns it once, and one with an empty
element returns the package's; a solution
slide carries the instruction in all three tools and its
neighbours do not; a slide in a `private` item stays unreadable; a reference
with no match is reported and the build succeeds; `get_question` answers at
once with no mirror and while git hangs.

**3c. Figure settings.** The block, `figure` in results, checks on values.
*Tests:* the fixture's settings; an out-of-range value; a figure in another
lecture's folder; a path that leaves the repo is refused; a figure with no
block still gives its link.

**4. A figure in the chat: a trial.** `show_figure` for the sample figure, off
by default. Checked by hand in Claude web, desktop and phone, and in Gemini
for the fallback. Then a short note in this plan: go on to slides, keep
figures only, or drop it.
*Tests:* the view loads nothing from outside; a setting out of range is
refused; no request stays open; with the variable unset the tool is absent.

**5. Authoring.** The template is laid out as a course repo is, with its deck
in `units/<topic>/`. `llmgrader_validate` for decks, the skill and template, the
installer option, a blind skill test.
*Tests:* the template passes the check with no warnings; each row of the check
table has a failing example; the shipped-skills tests.

**6. Slide images**, only if phase 3a shows the need.

Phase 2 uses phase 1's references. Phase 3a needs neither, so it can run
alongside them.

# Where to try it: `introwireless` itself

No separate trial course. The sample deck, as a test fixture, already covers
what a throwaway course would, and a real lecture shows what a sample cannot:
whether the conventions are bearable to write.

1. **Create the course repos now**, public `introwireless` and private
   `introwireless-soln`, with a skeleton listing the planned units. The older
   `wirelesscomm` and `wirelesscomm-soln` stay as they are, as sources to
   draw on.
2. **Write one unit first**, multipath and fading, since the sample is a start
   on it: one deck, one figure, two or three questions.
3. **Take each phase through that unit** as it lands, first in the local
   portal. The course's needs come back here as changes to the plan.
4. **Write the other lectures after phase 3b**, when the conventions have
   survived one unit. Until then they are free to change.

Two things are permanent from the start: the `<course_id>`,
`introwireless`, and each slide id once a student has the link. Loading the course
into the live portal lists it in the course picker that hwdesign students see.
The in-chat trial needs a portal Claude can reach, so that is the point where
it has to happen, or a second test portal has to be set up.

# Left out, and not blocked

- **The grader inside a slide, with a class code.** Phase 2 puts the question
  there; an answer box would sit beneath it.
- **A live summary of common mistakes.** It would need a class session on the
  portal. Nothing here records who opened a link.
- **Replacing the portal's interface.** Links resolve on the server, so they
  would survive it.

# Questions for Sundeep

1. **Answering on a phone.** Is the QR code for reading the question, or for
   answering it? Answers stay on the phone, and grading them needs the
   portal's shared key or the student's own typed in there. *Proposed:* reading
   it now; leave answering for the class-code idea.
2. **Notes reach the assistant.** Is it right that the spoken explanation is
   public and quotable? *Proposed:* yes, with the common mistake kept on the
   solution slide.
3. **Solutions by not pushing.** *Settled 2026-12-27:* solutions stay in
   `introwireless-soln`, and `--solution` adds one after class.
4. **The figure description is required** on every slide with a figure, as the
   substitute for an image. Is that a fair amount of writing? *Proposed:* yes.
   Claude can draft it, and you correct it.
