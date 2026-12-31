"""Prepare the comparison of the repository tool with web_search on a course's project (plans/private_projects.md, step 2).

    python tools/compare_project_tools.py ../hwdesign-soln/project/final/project.xml

Free, and the course's files are not changed.  It writes a copy of the unit to local_data/project_tools/,
with the repository tool and without the notes on how to use web search.  Then it prints the commands to run.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

OUT = Path("local_data/project_tools")

#: hwdesign's notes on web search, and what takes their place.
NOTES = [
    (r"- You must use the web_search tool to read the repository\..*?(?=\n\s*- )",
     "- Start from the README (or results.md) and follow it to the sources and reports.  If the link is to a folder, read "
     "only that folder."),
    (r"If you cannot open the repository at all.*?the link is correct\.  ", ""),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("unit", type=Path)
    text = (unit := parser.parse_args().unit).read_text(encoding="utf-8")
    changes = [(r"<tool>\s*web_search\s*</tool>", "<tool>repository</tool>"), *NOTES]
    for pattern, new in changes:
        text, count = re.subn(pattern, lambda _: new, text, flags=re.S)
        if count != 1:
            raise SystemExit(f"{unit}: expected one match and found {count}: {pattern}")
    if left := re.findall(r"web.search|raw\.githubusercontent|URLs you tried", text):
        raise SystemExit(f"{unit}: still mentions {left}. Change NOTES in this script.")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / unit.name).write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {OUT / unit.name}")


if __name__ == "__main__":
    main()
