"""Read a real repository as a project's grade would, and say what GitHub accepts.  Free: no model is called.

    python tools/try_repository.py https://github.com/you/project              # a public one
    python tools/try_repository.py https://github.com/you/project --private    # asks for the token, hidden

It settles what no test can (plans/private_projects.md, step 1): whether GitHub takes a
fine-grained token at each address that the portal uses.  The token is typed in the terminal,
and is never printed or saved.
"""

from __future__ import annotations

import argparse
import getpass
import sys
import time

from llmgrader.services import lab_submission
from llmgrader.services.repository import open_repository, find_link
from llmgrader.services.lab_submission import SubmissionError


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("answer", help="a link, or an answer with a link in it")
    parser.add_argument("--private", action="store_true", help="ask for a token")
    parser.add_argument("--read", nargs="*", metavar="PATH", help="files to read. Without it, the first one that can be read")
    parser.add_argument("--lines", type=int, default=30, help="how much of the list to print")
    args = parser.parse_args()

    asked: list[tuple[str, int, float]] = []
    real = lab_submission.http_get

    def http_get(session, url, *rest):
        started = time.monotonic()
        status, body = real(session, url, *rest)
        asked.append((url.split("/")[2], status, time.monotonic() - started))
        return status, body
    lab_submission.http_get = http_get

    failed = False
    try:
        sent = None
        if args.private:
            link = find_link(args.answer)
            sent = {"repository": f"{link.owner}/{link.repo}", "token": getpass.getpass("Token (hidden): ").strip()}
        started = time.monotonic()
        with open_repository(args.answer, sent, started + 300) as repo:
            print(f"Opened and listed in {time.monotonic() - started:.1f} s\n")
            lines = repo.overview().split("\n")
            print("\n".join(lines[:args.lines]))
            if len(lines) > args.lines:
                print(f"... and {len(lines) - args.lines} more lines")
            print()
            for path in args.read or list(repo.tree.files)[:10]:
                text, image = repo.read_file(path)
                print(f"{path}: {'an image' if image else f'{len(text):,} characters'}" if repo.read and
                      repo.read[-1].path == path else text)
                if repo.read and not args.read:
                    break
            print("\n" + repo.submission().summary())
    except SubmissionError as exc:
        print(f"Stopped: {exc}")
        failed = True
    print("\nWhat GitHub answered:")
    for host, status, seconds in asked:
        print(f"  {status}  {host}  {seconds:.1f} s")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
