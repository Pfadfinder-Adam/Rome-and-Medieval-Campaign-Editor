# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The license window: on the first start (and after the text changed) 'I accept' / 'Quit' before the editor
opens; Tools > License... shows it again with the other programs' notices (eula)."""

import tkinter as tk
from tkinter import ttk

from . import eula

APP = "RTW & M2TW Campaign Editor"


def _text_box(parent, text, bg=None, fg=None):
    t = tk.Text(parent, wrap="word", relief="flat", padx=16, pady=12, font=("", 10), highlightthickness=0,
                height=24, width=96)
    if bg:
        t.configure(background=bg, foreground=fg)
    sb = ttk.Scrollbar(parent, orient="vertical", command=t.yview)
    t.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    t.pack(fill="both", expand=True)
    t.insert("1.0", text)
    t.configure(state="disabled")
    return t


def gate():
    """Before the main window: True when the license was accepted (now or before). Its own small window - the editor
    is not built until the answer is yes. A license file the exe lacks: the text built into the program is asked
    (eula.read); a text that cannot be read at all never locks anyone out: logged, let through."""
    from . import log
    try:
        text = eula.read()
    except OSError as e:
        log.write("License: the text could not be read (%s) - not asked" % e)
        return True
    if eula.accepted(text):
        return True
    root = tk.Tk()
    root.title("%s - License" % APP)
    answer = {"yes": False}
    ttk.Label(root, text="Please read the license. The editor opens after you accept it.",
              padding=(16, 12, 16, 0), font=("", 11, "bold")).pack(anchor="w")
    bar = ttk.Frame(root, padding=10)
    bar.pack(side="bottom", fill="x")

    def yes():
        answer["yes"] = True
        eula.accept(text)
        log.write("License accepted (%s)" % eula.fingerprint(text))
        root.destroy()

    ttk.Button(bar, text="I accept", command=yes).pack(side="right")
    ttk.Button(bar, text="Quit", command=root.destroy).pack(side="right", padx=(0, 8))
    box = ttk.Frame(root)
    box.pack(fill="both", expand=True)
    _text_box(box, text)
    root.protocol("WM_DELETE_WINDOW", root.destroy)
    root.mainloop()
    if not answer["yes"]:
        log.write("License not accepted - the editor closes")
    return answer["yes"]


def open_license(app):
    """Tools > License...: the editor's license and the other programs' notices (App.license_window)."""
    from . import theme
    parts = []
    for name in eula.FILES:
        try:
            parts.append(eula.read(name).strip())
        except OSError as e:
            parts.append("%s could not be read: %s" % (name, e))
    w = tk.Toplevel(app)
    w.title("License")
    w.transient(app)
    w.geometry("760x600")
    bar = ttk.Frame(w, padding=8)
    bar.pack(side="bottom", fill="x")
    ttk.Button(bar, text="Close", command=w.destroy).pack(side="right")
    p = theme.palette()
    _text_box(w, ("\n\n" + "-" * 60 + "\n\n").join(parts) + "\n", p["bg"], p["fg"])
    return w
