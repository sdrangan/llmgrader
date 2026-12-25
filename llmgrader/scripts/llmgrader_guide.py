#!/usr/bin/env python3
"""Print the guide for setting up a course on LLM Grader with a coding agent.

    llmgrader_guide            # the guide, as Markdown
    llmgrader_guide --path     # where the installed guide is

The guide ships with the package (``llmgrader/agent/guide.md``), so it always
matches the installed version. docs/admin/agent/start.md is the same text for
the docs site. See plans/portal_repo.md, 3.3.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

GUIDE = Path(__file__).resolve().parents[1] / "agent" / "guide.md"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="llmgrader_guide",
        description="Print the guide for setting up a course on LLM Grader with a coding agent.",
    )
    parser.add_argument("--path", action="store_true", help="print where the guide is, not the guide")
    args = parser.parse_args(argv)

    if args.path:
        print(GUIDE)
        return 0
    text = GUIDE.read_text(encoding="utf-8")
    # A console that cannot encode a character must not stop the guide
    # halfway (cp1252 on Windows when piped).
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
