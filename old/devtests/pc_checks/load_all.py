# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""PC check: every game and mod on the test copies loads with no person at the PC (every question answered by
script, nothing on the screen). Prints what was asked and every failure. Usage: python load_all.py <game copy>..."""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import harness  # noqa: E402


def answer(kind, title, text, options):
    """'Not now' on Found on Load and every other question: a load check writes nothing."""
    if kind == "ask_choice":
        return options.get("cancel") if options.get("cancel") is not None else options.get("default", 0)
    if kind in ("ask", "askyesno", "askokcancel", "askretrycancel"):
        return False
    if kind == "askyesnocancel":
        return None
    if kind == "askquestion":
        return "no"
    return None


H = harness.install(answer=answer)
from campaign_editor import gui  # noqa: E402

packed = "--packed" in sys.argv     # a game still in .pack files: the unpack offer answered no, not loaded
sys.argv = [a for a in sys.argv if a != "--packed"]
folders = []
for game in sys.argv[1:]:
    folders.append(os.path.join(game, "data"))
    for root in (game, os.path.join(game, "mods")):
        if os.path.isdir(root):
            for n in sorted(os.listdir(root)):
                d = os.path.join(root, n, "data")
                if os.path.isdir(d) and os.path.isdir(os.path.join(d, "world")):
                    folders.append(d)
app = gui.App()
H.watch(app)
for data in folders:
    seen = len(H.dialogs), len(H.failures)
    app.v_path.set(data)
    t = time.time()
    app.load_clicked()
    while time.time() - t < (15 if packed else 180) and (app.mod is None or os.path.normcase(app.mod.data) != os.path.normcase(data)):
        app.update()
        time.sleep(0.05)
        if len(H.failures) > seen[1]:
            break
    for _ in range(40):
        app.update()
        time.sleep(0.05)
    ok = app.mod is not None and os.path.normcase(app.mod.data) == os.path.normcase(data)
    print("%-6s %5.1fs %s" % ("LOADED" if ok else "NOT", time.time() - t, data))
    if not ok and not packed:
        H.fail("not loaded", data)
    for d in H.dialogs[seen[0]:]:
        print("    asked %s: %s -> %r" % (d["kind"], d["text"][:160].replace("\n", " "), d["answer"]))
    for f in H.failures[seen[1]:]:
        print("    FAILURE %s: %s" % (f["what"], f["detail"][:600]))
if packed:      # a refusal in plain words on a packed game is the right answer, not a failure
    H.failures[:] = [f for f in H.failures if f["what"] != "error box" or "Traceback" in f["detail"]]
print("windows closed by the watchdog:", H.closed)
print("TOTAL failures:", len(H.failures))
H.stop()
app.destroy()
os._exit(1 if H.failures else 0)
