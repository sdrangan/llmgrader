---
title: Developer Guide
parent: LLM Grader
nav_order: 5
has_children: true
---

# Developer Guide

This section is for contributors and maintainers working on the `llmgrader` codebase itself.
A developer will not typically create a separate course material repository, but rather work in the `llmgrader` repository itself.

Topics here focus on repository-level development workflows, local tooling, editor integration, and contributor-facing setup rather than day-to-day course
authoring.

Use the links below to jump into the current developer topics:

* [Developer set-up](./setup.md)
* [Unit testing and CI/CD](./pytest.md)
* [The model registry](./models.md) — adding or retiring a model
* [How the course MCP works](./mcp.md) — the request path, the tools, the package build, and why it is not RAG
* [The student's lab tool](./labtool.md) — testing `llmgrader-lab`, and releasing it to PyPI
* [Shipping a change](./shipping.md) — what a push to `main` does
