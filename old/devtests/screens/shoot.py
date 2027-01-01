# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Pictures of every work of the main window, for one editor version, on one game folder - nothing seen on the
screen (every window see-through), every question answered by script.
Usage: python shoot.py <the version's old/ folder> <game data folder> <out folder> [light|dark]"""
import os
import sys
import time

src, data, out = (os.path.abspath(a) for a in sys.argv[1:4])
look = sys.argv[4] if len(sys.argv) > 4 else "light"
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["RMCE_OLD_SRC"] = src
sys.path.insert(0, os.path.join(HERE, ".."))
import harness  # noqa: E402
import wincap  # noqa: E402


def answer(kind, title, text, options):
    if kind == "ask_choice":
        return options.get("cancel") if options.get("cancel") is not None else options.get("default", 0)
    if kind in ("ask", "askyesno", "askokcancel", "askretrycancel"):
        return False
    return None


H = harness.install(answer=answer, offscreen="invisible")
from campaign_editor import gui, settings  # noqa: E402

settings.put("theme", look)
os.makedirs(out, exist_ok=True)
app = gui.App()
H.watch(app)
app.geometry("1400x900")


def pump(sec):
    t = time.time()
    while time.time() - t < sec:
        app.update()
        time.sleep(0.03)


app.v_path.set(data)
app.load_clicked() if hasattr(app, "load_clicked") else app.load()
t = time.time()
while app.mod is None and time.time() - t < 120:
    pump(0.2)
pump(2)
works = [w for group in gui.App.WORK_ROW for w in group]
for w in ["new", "edit"] + [w for w in works if w not in gui.App.PAGE_WORKS and w != "faction"]:
    try:
        app.v_work.set(w)
        app.work_changed()
        pump(1.5)
        wincap.grab(app).save(os.path.join(out, "%s.png" % w))
        print("shot", w)
    except Exception as e:
        print("work %s: %s" % (w, e))
print("FAILURES:", len(H.failures))
for f in H.failures:
    print(" -", f["what"], ":", f["detail"][:500])
H.stop()
app.destroy()
