# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""PC check: New mod folder writes a start .bat that starts the right exe with the right mod; Start the game would
run that .bat (launch.start_line). The game is NOT started. Usage: python start_bat.py <game folder copy>"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
from campaign_editor import log  # noqa: E402
log._home = tempfile.mkdtemp(prefix="rmce_home_")
from campaign_editor import launch, newmod  # noqa: E402

game = os.path.abspath(sys.argv[1])
assert "steam" not in game.lower(), "never the Steam folder"
name = "pccheck_bat"
data, info = newmod.create_mod(os.path.join(game, "data"), name)
mod_dir = os.path.dirname(data)
try:
    bats = [n for n in os.listdir(mod_dir) if n.lower().endswith(".bat")]
    print("MOD DIR:", mod_dir)
    for b in bats:
        print("BAT %s:\n%s" % (b, open(os.path.join(mod_dir, b), "rb").read().decode("latin-1")))  # noqa: SIM115
    for c in [n for n in os.listdir(mod_dir) if n.lower().endswith(".cfg")]:
        print("CFG %s:\n%s" % (c, open(os.path.join(mod_dir, c), "rb").read().decode("latin-1")))  # noqa: SIM115
    how = launch.start_line(data)
    print("START LINE:", how)
    print("PROBLEMS:", launch.problems(how, data))
    if "bat" in how:
        print("COMMAND:", launch.bat_command(how["bat"]))
finally:
    shutil.rmtree(mod_dir)                     # the check's own mod folder only
    print("removed", mod_dir)
