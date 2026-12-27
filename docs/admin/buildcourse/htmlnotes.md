---
title: Creating HTML and PDF Files
parent: Developing Your Course
nav_order: 5
has_children: false
---

# Creating HTML and PDF Files

## Overview

From a [unit's XML file](./unitxml.md) you can generate
HTML and PDF versions of the problems and solutions.  
While the questions will be visible in the LLM grader 
portal, you may also wish to distribute questions and/or solutions in separate documents.
Creating these versions will also let you verify the formatting of the problems,
before you upload them to the LLM grader.  

## Ask the agent

> Make a PDF of unit 1 to hand out, and a second one with the solutions.

The agent runs `create_qfile` and gives you the paths. It's free, and it
writes the files beside the unit.

## Where it stops for you

1. **When the files are ready**: their paths -- you open them and check the
   math and figures, which the agent can't see. Sending them to students is
   yours; the solutions file ends in `_soln`.

## 🧾 Command Overview

The HTML and PDF files are generated from the unit XML using the `create_qfile` command:

```bash
create_qfile --input <unit_xml_file> [--config <llmgrader_config.xml>] [--soln] [--pdf]
```

Where:

- `<unit_xml_file>` is the path to a unit XML file (e.g., `unit1/basic_logic.xml`)
- `--config` (optional) points to `llmgrader_config.xml` so `/pkg_assets/...` URLs can be rewritten for standalone HTML/PDF output
- `--soln` (optional) generates a **solution** version
- `--pdf` (optional) also generates a **PDF** from the HTML
- `--print [<id>]` (optional) prints the unit as an exam or handout, from a
  `<print>` block in the unit: see [Printing a Unit as an Exam](./print.md)

If the `--soln` option is not selected, the program will generate
a **student-facing** HTML (no solutions shown). For example,

```bash
create_qfile --input unit1/calculus.xml
```
produces an HTML file:

```bash
unit1/calculus.html
```

If the `--pdf` option is selected, the output will be  `unit1/calculus.pdf` along
with the HTML file.  Similarly, if the `--soln` option is selected:

```bash
create_qfile --input unit1/basic_logic.xml --soln [--pdf]
```

the program will generate `unit1/calculus_soln.html` and/or 
`unit1/calculus_soln.pdf` which contains the questions and solutions.
This version is intended for instructors, TA(s), or students after they have
submitted their solution.

## Asset URLs in Standalone HTML

When unit XML references packaged assets such as:

```html
<img src="/pkg_assets/unit2_images/func.png" alt="Gradient descent figure">
```

the web application serves that URL from the uploaded solution package. For
standalone HTML or PDF output, `create_qfile` rewrites `/pkg_assets/...` to a
local file path using the asset mappings in `llmgrader_config.xml`.

You can pass the config explicitly:

```bash
create_qfile --input unit2/python.xml --config ../llmgrader_config.xml
```

If `--config` is omitted, `create_qfile` searches parent directories of the
input XML file for `llmgrader_config.xml` automatically.

---

Next: [Printing a Unit as an Exam](./print.md)
