# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The whole PC check of the editor, one step after another; the result in REPORT.md. 0.35.6 (and every release
after it) is done only when every step is green. Nothing waits for a person: every question is answered by script
and every window is off the screen. Usage (Run-all.bat): python run_all.py [--quick]"""
import datetime
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from paths import GAMES, OLD  # noqa: E402

PY = sys.executable
QUICK = "--quick" in sys.argv
ROME = os.path.join(GAMES, "Rome Total War Gold")
M2 = os.path.join(GAMES, "Medieval II Total War")
M2P = os.path.join(GAMES, "Medieval II packed")
SEEDS = (1,) if QUICK else (1, 2)
STEPS = "150" if QUICK else "300"

STEPS_LIST = [
    ("unit tests (old/tests)", [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]),
    ("ruff", [PY, "-m", "ruff", "check", "."]),
    ("load every game and mod, 0 clicks", [PY, "devtests/pc_checks/load_all.py", ROME, M2]),
    ("Medieval II in .pack files: unpack offer answered no", [PY, "devtests/pc_checks/load_all.py", M2P, "--packed"]),
    ("3D map + Model viewer (OpenGL), Rome", [PY, "devtests/pc_checks/gl_views.py", ROME]),
    ("3D map + Model viewer (OpenGL), Medieval II", [PY, "devtests/pc_checks/gl_views.py", M2]),
    ("scenario per function + wrong game", [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "devtests/scenario"]),
    ("property tests (edit chains, Undo/Redo, Restore)",
     [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "devtests/property"]),
]
for game in ("rome", "m2", "m2packed"):
    for seed in SEEDS:
        for fast in ([], ["--fast"]):
            if game == "m2packed" and fast:
                continue
            extra = ["--unpack", "no"] if game == "m2packed" else []
            STEPS_LIST.append(("chaos %s seed %d%s" % (game, seed, " fast" if fast else ""),
                               [PY, "devtests/chaos/run.py", "--game", game, "--seed", str(seed), "--steps", STEPS]
                               + fast + extra))

settings = os.path.join(OLD, "CampaignEditor", "CampaignEditor_settings.json")
kept = None
if os.path.exists(settings):                     # old/tests write the real settings: put back at the end
    with open(settings, "rb") as fh:
        kept = fh.read()
env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")   # os._exit drops a buffer
rows, logs = [], os.path.join(HERE, "out", "run_all")
os.makedirs(logs, exist_ok=True)
start = time.time()
try:
    for i, (name, cmd) in enumerate(STEPS_LIST, 1):
        t = time.time()
        log = os.path.join(logs, "%02d.txt" % i)
        print("[%d/%d] %s ..." % (i, len(STEPS_LIST), name), flush=True)
        with open(log, "wb") as fh:
            # every step on a Windows desktop of its own, never shown: no window, focus, mouse or key of the
            # person at the PC is touched (hidden_desktop.py); the windows are off the screen there too
            code = subprocess.call([PY, os.path.join(HERE, "hidden_desktop.py")] + cmd, cwd=OLD, stdout=fh,
                                   stderr=subprocess.STDOUT, env=env)
        with open(log, "rb") as fh:
            tail = fh.read().decode("utf-8", "replace").strip().splitlines()[-1:] or [""]
        rows.append((name, code == 0, time.time() - t, tail[0][:150], log))
        print("    %s  %s" % ("GREEN" if code == 0 else "RED", tail[0][:150]), flush=True)
finally:
    if kept is not None:
        with open(settings, "wb") as fh:
            fh.write(kept)
green = all(ok for _, ok, _, _, _ in rows) and len(rows) == len(STEPS_LIST)
head = subprocess.run(["git", "log", "-1", "--format=%h %s"], cwd=OLD, capture_output=True, text=True).stdout.strip()
out = ["# PC check of the old editor - %s" % ("GREEN" if green else "RED"), "",
       "%s, code %s, %.0f min%s." % (datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), head,
                                     (time.time() - start) / 60, " (quick)" if QUICK else ""), "",
       "| # | Step | Result | Time | Last line |", "|---|---|---|---|---|"]
for i, (name, ok, sec, tail, log) in enumerate(rows, 1):
    out.append("| %d | %s | %s | %.0f s | %s |" % (i, name, "green" if ok else "**RED**", sec,
                                                     tail.replace("|", "/")))
out += ["", "Each step's whole output: out/run_all/<number>.txt."]
with open(os.path.join(HERE, "REPORT.md"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(out) + "\n")
print("\n".join(out))
sys.exit(0 if green else 1)
