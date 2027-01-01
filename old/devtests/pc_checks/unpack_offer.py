# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""PC check: Medieval II packed copy -> Load offers the unpack; on 'Unpack it' the game's own unpacker runs on the
copy and the game loads. Never on the Steam folder. Usage: python unpack_offer.py <game folder copy> <log dir>"""
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
from campaign_editor import log  # noqa: E402
log._home = tempfile.mkdtemp(prefix="rmce_home_")

from campaign_editor import gui  # noqa: E402

game = os.path.abspath(sys.argv[1])
assert "steam" not in game.lower(), "never the Steam folder"
asked, shown = [], []
gui.ask = lambda title, text, **kw: asked.append(text) or True
for name in ("showinfo", "showerror", "showwarning"):
    setattr(gui.messagebox, name, lambda t, m, _n=name, **k: shown.append((_n, m)))

app = gui.App()
app.withdraw()
app.v_path.set(os.path.join(game, "data"))
app._load()
started = time.time()
while time.time() - started < 1800 and not app.mod:
    app.update()
    time.sleep(0.5)
    if shown and shown[-1][0] == "showerror":
        break
print("ASKED:", *asked, sep="\n---\n")
print("SHOWN:", shown)
print("LOADED:", app.mod.data if app.mod else None, "after %d s" % (time.time() - started))
app.destroy()
