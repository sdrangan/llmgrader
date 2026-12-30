"""Shows a grade: in the terminal while it is made, and as a page.

The model wrote the feedback, and it can quote the student's files, so none of it is trusted: the terminal gets
no control characters, and the page gets no HTML from it.
"""
from __future__ import annotations

import html
import os
import re
import shutil
import sys
import textwrap
import time

MATH = "https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-mml-chtml.js"
QUIET = 10          # seconds with nothing new before a line says that it is still going, outside a terminal


def plain(text: str) -> str:
    """Text with nothing in it that could move the cursor, change a colour or hide a line."""
    text = str(text).replace("\r\n", "\n").replace("\t", "    ")
    return "".join(c for c in text if c == "\n" or (c.isprintable() or c.isspace()) and c not in "\r\x0b\x0c\x85")


def wrapped(text: str, indent: str = "  ") -> str:
    """Text for a terminal, with its own line breaks kept."""
    width = max(40, min(100, shutil.get_terminal_size().columns)) - len(indent)
    return "\n".join(indent + piece if piece else "" for line in plain(text).strip().split("\n")
                     for piece in (textwrap.wrap(line, width, break_long_words=False, break_on_hyphens=False,
                                                 subsequent_indent=" " * (len(line) - len(line.lstrip())))
                                   or [""]))


STAGES = {"files": "Reading your files", "explanation": "Writing the explanation", "feedback": "Writing the feedback"}


def stage(job: dict) -> str:
    """What the portal says that it is doing."""
    if job.get("status") == "queued":
        return "Waiting to start"
    progress = job.get("progress") or {}
    if progress.get("stage") == "rubric":
        return f"Checking rubric item {progress.get('item', 1)} of {progress.get('items', '?')}"
    return STAGES.get(progress.get("stage"), "Thinking" if progress else "Grading")


class Live:
    """What is printed while a grade is made. In a terminal, a line at the bottom keeps moving. Elsewhere,
    as when an agent runs this, there is a line for each new stage, and one now and then."""

    def __init__(self, title: str, out=None, clock=time.monotonic):
        self.out, self.clock = out or sys.stdout, clock
        self.tty = self.out.isatty()
        if self.tty and os.name == "nt":
            os.system("")           # makes an old Windows console understand the codes below
        self.title, self.began = title, clock()
        self.label, self.said, self.at = "", "", self.began
        self.thought, self.shown = "", 0
        self.turn = 0

    def _elapsed(self) -> str:
        seconds = int(self.clock() - self.began)
        return f"{seconds // 60}:{seconds % 60:02d}"

    def update(self, job: dict) -> None:
        self.label = stage(job)
        self._think(plain(job.get("thinking") or ""), done=False)
        self.tick()

    def tick(self) -> None:
        if self.tty:
            self.turn += 1
            line = "  " + "|/-\\"[self.turn % 4] + f" {self.title}: {self.label}  {self._elapsed()}"
            self.out.write("\r\x1b[K" + line[:max(20, shutil.get_terminal_size().columns - 1)])
        elif self.label != self.said or self.clock() - self.at >= QUIET:
            self.said, self.at = self.label, self.clock()
            self.out.write(f"  {self._elapsed()}  {self.label}\n")
        self.out.flush()

    def _think(self, text: str, done: bool) -> None:
        """Print the thinking that is new, in whole lines."""
        if not text:
            return
        if not text.startswith(self.thought):       # the portal asked the model again
            self.shown = 0
        self.thought = text
        new = text[self.shown:]
        end = len(new) if done else max(new.rfind("\n"), new.rfind(". ") + 1)
        if end <= 0 or not new[:end].strip():
            return
        self.shown += end
        lines = wrapped(new[:end], "  | ")
        if self.tty:
            lines = "\r\x1b[K" + "\n".join(f"\x1b[2m{line}\x1b[0m" for line in lines.split("\n"))
        self.at = self.clock()
        self.out.write(lines + "\n")

    def finish(self, job: dict) -> None:
        """The job ended: print what is left of the thinking."""
        self._think(plain(job.get("thinking") or ""), done=True)

    def close(self) -> None:
        if self.tty:
            self.out.write("\r\x1b[K")
        self.out.flush()


# ------------------------------------------------------------------- the page

_INLINE = re.compile(r"(?P<code>`[^`\n]+`)|(?P<math>\\\(.+?\\\)|\\\[.+?\\\])", re.S)
_RULE = re.compile(r"\s*\|?(\s*:?-+:?\s*\|)*\s*:?-+:?\s*\|?\s*")
_ITEM = re.compile(r"(\s*)([-*+]|\d+[.)])\s+(.*)")


def _words(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"\[([^\]\n]+)\]\((https://[^\s()<>]+)\)", r'<a href="\2" rel="noreferrer">\1</a>', text)
    text = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", text)
    return re.sub(r"(?<![\w*])\*(?=[^\s*])([^*\n]+?)(?<=[^\s*])\*(?![\w*])", r"<em>\1</em>", text)


def inline(text: str) -> str:
    out, at = [], 0
    for m in _INLINE.finditer(text):
        out.append(_words(text[at:m.start()]))
        out.append(f"<code>{html.escape(m['code'][1:-1])}</code>" if m["code"] else html.escape(m["math"]))
        at = m.end()
    return "".join([*out, _words(text[at:])])


def _cells(line: str) -> list[str]:
    """A table's row. The portal writes a | inside a cell as \\|, also in code and in math."""
    cells = re.split(r"(?<!\\)\|", line.strip().removeprefix("|"))
    if len(cells) > 1 and not cells[-1].strip():
        cells.pop()
    return [c.strip().replace("\\|", "|") for c in cells]


def _table(head: list[str], rows: list[list[str]]) -> str:
    def row(cells, tag):
        cells = (cells + [""] * len(head))[:len(head)]
        return "<tr>" + "".join(f"<{tag}>{inline(c)}</{tag}>" for c in cells) + "</tr>"
    return "\n".join(["<table>", row(head, "th"), *(row(r, "td") for r in rows), "</table>"])


def markdown(text: str) -> str:
    """The little Markdown that feedback uses, as HTML. All else stays text."""
    out: list[str] = []
    lists: list[tuple[int, str]] = []       # the open lists: (indent, tag)
    words: list[str] = []

    def end_words():
        if words:
            out.append(f"<p>{inline(chr(10).join(words))}</p>")
            words.clear()

    def end_lists(indent: int = -1):
        while lists and lists[-1][0] > indent:
            out.append(f"</li></{lists.pop()[1]}>")

    lines = plain(text).split("\n")
    n = 0
    while n < len(lines):
        line = lines[n]
        n += 1
        if line.strip().startswith("```"):
            end_words()
            block = []
            while n < len(lines) and not lines[n].strip().startswith("```"):
                block.append(lines[n])
                n += 1
            n += 1
            out.append(f"<pre>{html.escape(chr(10).join(block))}</pre>")
        elif "|" in line and n < len(lines) and "|" in lines[n] and _RULE.fullmatch(lines[n]):
            end_words()
            end_lists()
            rows = []
            n += 1
            while n < len(lines) and "|" in lines[n]:
                rows.append(_cells(lines[n]))
                n += 1
            out.append(_table(_cells(line), rows))
        elif item := _ITEM.fullmatch(line):
            end_words()
            indent, tag = len(item[1]), "ul" if item[2] in "-*+" else "ol"
            end_lists(indent)
            if lists and lists[-1][0] == indent and lists[-1][1] == tag:
                out.append("</li>")
            else:
                if lists and lists[-1][0] == indent:
                    end_lists(indent - 1)
                lists.append((indent, tag))
                start = item[2][:-1]
                out.append(f"<{tag}>" if tag == "ul" or int(start) == 1 else f'<ol start="{int(start)}">')
            out.append(f"<li>{inline(item[3])}")
        elif not line.strip():
            end_words()
        elif heading := re.fullmatch(r"(#{1,6})\s+(.*)", line):
            end_words()
            end_lists()
            out.append(f"<h4>{inline(heading[2])}</h4>")
        else:
            if lists and not line.startswith(" ") and out and not words and not lines[n - 2].strip():
                end_lists()
            words.append(line.strip())
    end_words()
    end_lists()
    return "\n".join(out)


STYLE = """
:root { color-scheme: light dark; --line: #8885; --quiet: #777 }
body { font: 16px/1.55 system-ui, sans-serif; max-width: 48rem; margin: 2rem auto; padding: 0 1rem }
h1 { font-size: 1.5rem } h2 { font-size: 1.25rem; margin-top: 2.5rem; border-top: 1px solid var(--line); padding-top: 1rem }
h3 { font-size: 1rem; margin-bottom: 0 } h4 { margin: 1rem 0 .3rem }
table { border-collapse: collapse; margin: 1rem 0; display: block; overflow-x: auto }
th, td { border: 1px solid var(--line); padding: .3rem .6rem; text-align: left; vertical-align: top }
img { max-width: 100% } details { margin: 1rem 0 }
.score { font-size: 1.1rem; font-weight: 600 } .about { color: var(--quiet); font-size: .85rem; overflow-wrap: anywhere }
pre, code { font-family: ui-monospace, Consolas, monospace; font-size: .9em }
pre { overflow-x: auto; border: 1px solid var(--line); padding: .6rem; border-radius: 4px }
"""


def page(title: str, sections: list[dict]) -> str:
    """The feedback as one HTML file. A section has heading, score, about (lines), feedback,
    explanation and, for a typed one, answer."""
    body = [f"<h1>{html.escape(plain(title))}</h1>"]
    for s in sections:
        body += [f"<h2>{html.escape(plain(s['heading']))}</h2>", f'<p class="score">{html.escape(plain(s["score"]))}</p>',
                 "<h3>Feedback</h3>", markdown(s["feedback"])]
        if s["explanation"].strip():
            body += ["<h3>Explanation</h3>", markdown(s["explanation"])]
        if s.get("answer", "").strip():
            body += [f"<details><summary>Your answer, as it was graded</summary><pre>{html.escape(plain(s['answer']))}</pre></details>"]
        body += [f'<p class="about">{"<br>".join(html.escape(plain(a)) for a in s["about"])}</p>']
    return document(title, "\n".join([*body, '<p class="about">Graded on the course portal. This page is not a submission.</p>']))


def document(title: str, text: str) -> str:
    # Only for a page with math, and only to draw it: without the network, the formulas stay as they were typed.
    math = f'<script async src="{MATH}"></script>\n' if re.search(r"\\\(|\\\[", text) else ""
    return (f'<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{html.escape(plain(title))}</title>\n<style>{STYLE}</style>\n{math}</head>\n<body>\n{text}\n</body>\n</html>\n")


def questions(title: str, origin: str, asked: list[dict]) -> str:
    """The unit's questions, to read beside the editor. Each has heading, points, how, text and address.

    The text is the course's own HTML, as the portal shows it to every student. Its figures stay on the portal."""
    body = [f"<h1>{html.escape(title)}</h1>"]
    for q in asked:
        text = re.sub(r"""(\s(?:src|href)\s*=\s*["'])/(?!/)""", lambda m: m[1] + origin + "/", q["text"])
        body += [f"<h2>{html.escape(q['heading'])}</h2>", f'<p class="score">{html.escape(q["points"])}</p>', text,
                 f'<p class="about">{html.escape(q["how"])}' + (
                     f'<br><a href="{html.escape(q["address"])}">This question on the portal</a>' if q["address"] else "") + "</p>"]
    return document(title, "\n".join(body))
