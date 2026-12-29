---
title: Shipping a change
parent: Developer Guide
nav_order: 6
has_children: false
---

# Shipping a Change

**A push to `main` ships it.** There is no tag, no release and no approval. If the tests pass:

- [`ci.yml`](../../.github/workflows/ci.yml) asks Render to redeploy the maintainer's portal, which installs
  `llmgrader@main`.
- [`lab-tool.yml`](../../.github/workflows/lab-tool.yml) uploads `llmgrader-lab` to PyPI, if its version is
  not there yet. See [The student's lab tool](./labtool.md).

If they fail, nothing ships, and the portal keeps what it has.

A deploy restarts the portal, and a grade in progress is lost. While students are working, pin the portal: in its
`requirements.txt`, change `@main` to a tag or a commit. Change it back to ship again.

## Setting it up, once

1. In Render, copy the URL under the service's **Settings → Deploy Hook**. In this repository on GitHub, save it as
   the Actions secret `RENDER_DEPLOY_HOOK`. Without it, the job only warns.
2. In Render, set the **Build Command** to:

   ```bash
   pip uninstall -y llmgrader; pip install -r requirements.txt
   ```

   pip keeps an installed copy whose version number is the same, even if `main` has changed, and Render can keep
   installed packages between builds.
3. In the portal repository, `requirements.txt` has `llmgrader[serve] @ git+https://github.com/sdrangan/llmgrader@main`.

## When to tag a version

Other people's portals and courses pin a version. When there is something they should have, raise `version` in
`pyproject.toml`, name the section in `CHANGELOG.md`, and publish a release on GitHub with the tag `v<version>`.
