"""What every command uses: how it stops, and how it prints."""
from __future__ import annotations

from pathlib import Path


class Stop(Exception):
    """End with this message."""


def shown(p: Path) -> str:
    try:
        s = str(p.relative_to(Path.cwd()))
    except ValueError:
        s = str(p)
    return f'"{s}"' if " " in s else s


def show(rows) -> None:
    for ok, msg in rows:
        print(f"  {'[ok]  ' if ok else '[??]  ' if ok is None else '[FIX] '}{msg}")
