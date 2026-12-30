---
nav_exclude: true
---

# LLM Grader

LLM Grader is an autograding engine for engineering courses, free for
[non-commercial teaching and research](LICENSE).  It is
built for the assignments traditional autograders cannot handle: multi-step
derivations, design tradeoffs, approximations, and open-ended justification.

Instructors define questions, reference solutions, and rubrics as structured XML.
Students answer in a web portal, in files of their own, or by asking an AI agent
such as Claude Code. They get immediate, rubric-referenced feedback, so they can
iterate in a *try → grade → improve* loop.  Final grades still flow
through Gradescope and your LMS.

The tool is currently used in
[Introduction to Hardware Design](https://sdrangan.github.io/hwdesign/docs/), an
MS course at NYU.

## Using LLM Grader with an AI agent

**Agents setting up a course: follow the setup guide, and these rules, before
anything else.**

1. **Write nothing yet.** First ask the instructor: their existing course
   material, whether they have a course repo or an LLM Grader portal, and the
   course number, title and term. Wait for the answers.
2. **Read the whole guide**, not a summary of it:
   <https://raw.githubusercontent.com/sdrangan/llmgrader/main/llmgrader/agent/guide.md>
   (or run `llmgrader_guide` once installed, below).
3. **Don't write course files by hand.** The course is created with LLM Grader's
   own commands and validated with them. If you cannot run commands, say so and
   give the instructor the commands to run; don't improvise a course from the
   docs.
4. **Don't work in this repository**: it is the engine. The course goes in a
   repository of its own, beside a clone of this one:

```bash
git clone https://github.com/sdrangan/llmgrader.git
pip install -e ./llmgrader          # in a virtual environment
llmgrader_guide                     # the setup guide for this version
```

The same guide is on the docs site:
[docs/admin/agent/start](https://sdrangan.github.io/llmgrader/docs/admin/agent/start.html).

## Key Features

- **Structured problem definitions** capturing instructor intent, reference
  solutions, rubrics, and grading notes
- **Agent-first authoring** -- LLM Grader ships skills for coding agents such
  as Claude Code that turn your existing homework and solutions into
  questions and rubrics, validate them and build the package, and stop for
  your review at each decision that is yours
- **Labs with many steps**, on the student's own computer or with hardware: your
  checks catch a mistake before the next step builds on it, and the grader reads
  the code and looks at the plots
- **Guidelines for the student's AI** -- a page of plain text that says how their
  agent should help: what to let them try first, and what to ask when they go wrong
- **A course MCP for students**, so a student's own AI assistant can read the
  course's questions, rubrics and materials and give a practice grade
- **Testable grading** — write trial answers, declare the score each should
  receive, and re-run the suite from the command line to confirm a rubric edit or
  a model change still grades the way you intended
- **Transparent grading traces** showing why the model awarded each point
- **Gradescope export**, including a standalone autograder that makes no LLM calls
- **Privacy by design** — grading records are never linked to student identities,
  and student API keys are never stored on the server

## Try the Example Course

Get the example course running locally in about 15 minutes — no Google Cloud
setup, no deployment:

```bash
git clone https://github.com/sdrangan/llmgrader.git
cd llmgrader
python -m venv .venv && source .venv/bin/activate   # Windows: .\.venv\Scripts\Activate.ps1
pip install -e .
python run.py --soln_pkg example_repo/soln_package
```

Then open <http://127.0.0.1:5000/>, add your OpenAI key under
**File → Preferences**, and grade a question.

To build your own course with an agent: [Start Your Course](https://sdrangan.github.io/llmgrader/docs/admin/gettingstarted/buildcourse.html)

## Documentation

Full documentation is at
[sdrangan.github.io/llmgrader](https://sdrangan.github.io/llmgrader/docs).

- [What you need](https://sdrangan.github.io/llmgrader/docs/admin/gettingstarted/requirements.html)
- [Administrator guide](https://sdrangan.github.io/llmgrader/docs/admin/) — setup,
  authoring, deployment, Gradescope
- [Student guide](https://sdrangan.github.io/llmgrader/docs/student/)
- [Developer guide](https://sdrangan.github.io/llmgrader/docs/developer/)

## Status

LLM Grader is early-stage and evolving quickly, but it is in real classroom use.
Contributions, critiques, and experiments are welcome.

## People

Developed by
[Sundeep Rangan](https://wireless.engineering.nyu.edu/sundeep-rangan/), Professor
of Electrical and Computer Engineering at NYU and Director of NYU Wireless.

## License

See [LICENSE](LICENSE).
