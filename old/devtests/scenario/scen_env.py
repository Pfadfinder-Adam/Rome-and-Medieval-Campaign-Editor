# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The scenario tests' environment (imported once, by conftest.py and the tests).

Isolation:
- log._home is set to a temp folder BEFORE any other campaign_editor module is imported, so the real
  old/CampaignEditor settings and logs are never written (checked by test_isolation in test_scenarios.py).
- The game copies under D:/Dev/games/rmce-old-test/<game> are only READ. Per session a small part of the game's
  data (the text files the editor writes, the imperial campaign, base map, text/) is copied once into
  runs/<session>/pristine_<game>; every test gets its own fresh copy of that (runs/<session>/<test>/).
- The game folder of a run holds empty placeholder files named like the game's exes (RomeTW.exe / REX.exe,
  medieval2.exe / M2EX.exe) - the editor tells the game and the engine by these names. Nothing is ever started.
"""

import hashlib
import os
import shutil
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
OLD = os.path.normpath(os.path.join(HERE, "..", ".."))
if OLD not in sys.path:
    sys.path.insert(0, OLD)

def games_folder(devtests):
    """The folder with the test copies of the games: env RMCE_TEST_GAMES, else the line in devtests/games_path.txt
    (this PC's own, not in git)."""
    if os.environ.get("RMCE_TEST_GAMES"):
        return os.environ["RMCE_TEST_GAMES"]
    try:
        with open(os.path.join(devtests, "games_path.txt"), encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        raise SystemExit("Set RMCE_TEST_GAMES or write the test games folder in devtests/games_path.txt") from None

GAMES = games_folder(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RUNS = os.environ.get("RMCE_SCENARIO_RUNS", os.path.join(GAMES, "runs"))
os.makedirs(RUNS, exist_ok=True)
SESSION = os.path.join(RUNS, time.strftime("scen_%Y%m%d_%H%M%S_") + str(os.getpid()))
os.makedirs(SESSION)

# ---- isolation of the editor's own folder: before anything else of campaign_editor is imported ----
from campaign_editor import log  # noqa: E402

HOME = os.path.join(SESSION, "_editor_home")
os.makedirs(os.path.join(HOME, log.LOGS))
log._home = HOME
from campaign_editor import settings  # noqa: E402

settings._data = None
REAL_HOME = os.path.join(OLD, "CampaignEditor")

GAMES = {
    "rome": {"base": os.path.join(GAMES, "Rome Total War Gold"), "exes": ("RomeTW.exe", "REX.exe")},
    "m2": {"base": os.path.join(GAMES, "Medieval II Total War"), "exes": ("medieval2.exe", "M2EX.exe")},
}
CAMPAIGN = "imperial_campaign"
# what of data/ is copied (besides every file lying directly in data/)
SUBDIRS = ("text", os.path.join("world", "maps", "base"), os.path.join("world", "maps", "campaign", CAMPAIGN),
           "banners", "descr_building_battle")


def game_ready(game):
    d = os.path.join(GAMES[game]["base"], "data")
    return os.path.isfile(os.path.join(d, "descr_sm_factions.txt")) and \
        os.path.isfile(os.path.join(d, "world", "maps", "campaign", CAMPAIGN, "descr_strat.txt"))


def _copy_subset(game, dst):
    src = os.path.join(GAMES[game]["base"], "data")
    os.makedirs(os.path.join(dst, "data"))
    for e in GAMES[game]["exes"]:
        open(os.path.join(dst, e), "wb").close()         # an empty placeholder: never started
    for n in os.listdir(src):
        p = os.path.join(src, n)
        if os.path.isfile(p):
            shutil.copy2(p, os.path.join(dst, "data", n))
    for rel in SUBDIRS:
        p = os.path.join(src, rel)
        if os.path.isdir(p):
            shutil.copytree(p, os.path.join(dst, "data", rel))
    # the campaign's map.rwm: the game builds it, the editor removes it when a map file changes - kept out so a
    # Restore compares byte-exact (the editor drops a rebuilt map.rwm on Undo by design: plan._drop_built_maps)
    for d in (os.path.join(dst, "data", "world", "maps", "base"),
              os.path.join(dst, "data", "world", "maps", "campaign", CAMPAIGN)):
        r = os.path.join(d, "map.rwm")
        if os.path.exists(r):
            os.remove(r)


_PRISTINE = {}


def pristine(game):
    if not game_ready(game):
        pytest.skip("%s data not ready: %s" % (game, GAMES[game]["base"]))
    if game not in _PRISTINE:
        dst = os.path.join(SESSION, "pristine_" + game)
        _copy_subset(game, dst)
        _PRISTINE[game] = dst
    return _PRISTINE[game]


def snapshot(root):
    """{relative path (case folded on Windows): sha1} of every file under root, the editor's backups left out."""
    out = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in ("CampaignEditor_backups", "faction_tool_backups")]
        for n in files:
            p = os.path.join(d, n)
            with open(p, "rb") as fh:
                # Windows: a name's case is not part of the file (the game finds it either way) - a Restore may give
                # back export_vnvs.txt as export_VnVs.txt
                out[os.path.normcase(os.path.relpath(p, root)).replace("\\", "/")] = hashlib.sha1(fh.read()).hexdigest()
    return out


class Run:
    """One test's own copy of a game: .root (the game folder), .data, .mod (ModData), .before (snapshot)."""

    def __init__(self, game, root):
        from campaign_editor.moddata import ModData
        self.game, self.root = game, root
        self.data = os.path.join(root, "data")
        self.campaign = CAMPAIGN
        self.mod = ModData(self.data)
        self.before = snapshot(root)
        self.m2 = game == "m2"

    def fresh(self):
        from campaign_editor.moddata import ModData
        self.mod = ModData(self.data)
        return self.mod

    def path(self, rel):
        return os.path.join(self.data, *rel.split("/"))

    def strat(self):
        return self.mod.campaign_file(self.campaign, "descr_strat.txt")

    def lines(self, path):
        """The file's lines as the game reads them (UTF-16 text files decoded), without line ends."""
        with open(path, "rb") as fh:
            raw = fh.read()
        if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
            text = raw.decode("utf-16")
        else:
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("latin-1")
        return text.splitlines()

    def apply(self, plan):
        """plan.apply() -> its backup folder; the mod is read afresh."""
        bdir = plan.apply()
        assert bdir and os.path.isdir(bdir), "no backup made"
        self.fresh()
        return bdir

    def changed(self):
        now = snapshot(self.root)
        return sorted(k for k in set(now) | set(self.before) if now.get(k) != self.before.get(k))

    def restore_and_check(self, bdir):
        """Undo this write / Restore a backup (both call plan.restore_to): every file byte-exact as before."""
        from campaign_editor.plan import restore_to
        restore_to(self.fresh(), bdir)
        diff = self.changed()
        assert diff == [], "not byte-exact after Restore: %s" % diff[:20]


