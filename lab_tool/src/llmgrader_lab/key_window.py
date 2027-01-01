"""The small window where the student pastes a key. ``set_key`` runs it in a process of its own, as ``set_key --window``.

It prints one line, READY, once it is on the screen. A Python without tkinter, or a computer without a screen, ends
before that, and ``set_key`` then asks in a terminal. Nothing that is pasted is printed.
"""
from __future__ import annotations

import sys

from . import keys
from .common import Stop

CLOSES_AFTER = 3000         # ms that "Saved" stays


def show() -> int:
    try:
        import tkinter as tk
        if sys.platform == "win32":
            sharp()
        root = tk.Tk()
    except Exception:       # no tkinter, no screen, or a broken Tcl
        return 3
    fill(root)
    root.update()
    print(keys.READY, flush=True)
    root.mainloop()
    return 0 if root.saved else 1


def sharp() -> None:
    """Without this, Windows enlarges the window as a blurred picture on a screen with a high resolution."""
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


def fill(root) -> None:
    """Put everything in the window. ``root.saved`` says whether a key was saved."""
    import tkinter as tk
    from tkinter import ttk

    root.saved = False
    root.title(keys.TITLE)
    root.resizable(False, False)
    box = ttk.Frame(root, padding=20)
    box.grid()
    ttk.Label(box, text="Paste your API key from OpenAI or Anthropic, and press Save.").grid(sticky="w")
    entry = ttk.Entry(box, width=56, show="\u2022", name="key")
    entry.grid(sticky="ew", pady=(8, 4))
    said = tk.StringVar(root, "You see dots in place of the key. It is saved on this computer, outside your repositories.")
    ttk.Label(box, textvariable=said, wraplength=460, name="said").grid(sticky="w", pady=(0, 10))

    def save(key: str) -> None:
        if root.saved:
            return
        try:
            said.set(keys.save(key))
        except Stop as e:
            said.set(str(e))
            entry.delete(0, "end")
            entry.focus_set()
            return
        except OSError as e:
            said.set(f"The key could not be saved: {e.strerror or e}")
            return
        root.saved = True
        entry.delete(0, "end")
        root.after(CLOSES_AFTER, root.destroy)

    def paste(event) -> str:
        entry.focus_set()
        entry.event_generate("<<Paste>>")
        return "break"

    ttk.Button(box, text="Save", name="save", command=lambda: save(entry.get())).grid(sticky="e")
    for provider, value in keys.in_windows().items():
        if keys.saved_or_none().get(provider) != value:
            ttk.Button(box, text=f"Use the {keys.VARIABLES[provider]} that is set in Windows", name=f"use_{provider}",
                       command=lambda value=value: save(value)).grid(sticky="w", pady=(8, 0))
    entry.bind("<Return>", lambda event: save(entry.get()))
    entry.bind("<Button-2>" if sys.platform == "darwin" else "<Button-3>", paste)

    root.update_idletasks()
    x, y = ((root.winfo_screenwidth() - root.winfo_reqwidth()) // 2, (root.winfo_screenheight() - root.winfo_reqheight()) // 3)
    root.geometry(f"+{x}+{y}")
    # An agent's editor is in front. A new window often opens behind it.
    root.attributes("-topmost", True)
    root.lift()
    entry.focus_force()
