# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Shared set-up for the property tests of the OLD editor's core (RMCE 0.35.6).

ISOLATION FIRST: log._home is pointed at a temp folder before any other campaign_editor module is imported, so the
real settings / logs (old/CampaignEditor) are never written. Every game copy lives in a fresh temp folder; the real
game copies under D:/Dev/games/rmce-old-test are only READ (an audit hook refuses any write there)."""

import os
import shutil
import sys
import tempfile

OLD = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
if OLD not in sys.path:
    sys.path.insert(0, OLD)

from campaign_editor import log  # noqa: E402

HOME = tempfile.mkdtemp(prefix="rmce_prop_home_")
log._home = HOME
log._path = None

from campaign_editor import settings  # noqa: E402
settings._data = None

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


def _steam():
    """The Steam folder (the real games): never written by a test."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            return [winreg.QueryValueEx(k, "SteamPath")[0]]
    except (ImportError, OSError):
        return []

REAL = games_folder(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REAL_SETTINGS = os.path.join(OLD, "CampaignEditor")
FORBIDDEN = [os.path.normcase(os.path.abspath(p)) for p in (
    os.path.dirname(REAL), REAL_SETTINGS, *_steam())] + [p for p in (os.environ.get("RMCE_FORBIDDEN") or "").split(os.pathsep) if p]

_WRITE_EVENTS = {"os.remove", "os.rename", "os.replace", "os.mkdir", "os.rmdir", "shutil.copyfile",
                 "shutil.copytree", "shutil.rmtree", "shutil.move", "os.truncate", "os.chmod", "os.utime"}


def _forbidden(p):
    try:
        a = os.path.normcase(os.path.abspath(os.fsdecode(p)))
    except Exception:
        return False
    return any(a == f or a.startswith(f + os.sep) for f in FORBIDDEN)


def _hook(ev, args):
    if ev == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        mode = str(args[1] or "r") if len(args) > 1 else "r"
        flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
        writing = any(c in mode for c in "wax+") or bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
        if writing and _forbidden(args[0]):
            raise PermissionError("property test: write refused into a protected folder: %r" % (args[0],))
    elif ev in _WRITE_EVENTS:
        # a copy only writes its destination (reading the real game copies is allowed)
        targets = args[1:2] if ev in ("shutil.copyfile", "shutil.copytree") else args
        for a in targets:
            if isinstance(a, (str, bytes, os.PathLike)) and _forbidden(a):
                raise PermissionError("property test: %s refused in a protected folder: %r" % (ev, a))


sys.addaudithook(_hook)

# sanity: the isolation really holds
assert log.home() == HOME, (log.home(), HOME)
assert os.path.normcase(os.path.abspath(log.path())).startswith(os.path.normcase(HOME))

from campaign_editor.minimod import make as make_minimod, write as mm_write  # noqa: E402

ROME = os.path.join(REAL, "Rome Total War Gold")
M2 = os.path.join(REAL, "Medieval II Total War")

# what the edits read and write - nothing more, so a copy per example stays small and fast
ROOT_FILES = ["descr_sm_factions.txt", "descr_names.txt", "export_descr_unit.txt", "export_descr_buildings.txt",
              "descr_character.txt", "descr_cultures.txt", "descr_religions.txt", "descr_model_strat.txt",
              "descr_banners.txt", "descr_ex.txt"]
BASE_FILES = ["descr_regions.txt", "map_regions.tga", "map_features.tga", "map_ground_types.tga", "map_heights.tga",
              "descr_terrain.txt"]
CAMP_FILES = ["descr_strat.txt", "descr_events.txt", "descr_win_conditions.txt",
              "descr_regions_and_settlement_name_lookup.txt", "campaign_script.txt"]

_TEMPLATES = {}
TEMPLATE_ROOT = tempfile.mkdtemp(prefix="rmce_prop_tpl_")


def _copy(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst)


def _template(kind):
    """A small game folder built once per run; every example copies it."""
    if kind in _TEMPLATES:
        return _TEMPLATES[kind]
    t = os.path.join(TEMPLATE_ROOT, kind)
    if kind == "mini":
        game = os.path.join(t, "game")
        os.makedirs(game)
        mm_write(os.path.join(game, "RomeTW.exe"), "exe")
        make_minimod(game)
    elif kind in ("rome", "rome_rex", "m2"):
        src_game = M2 if kind == "m2" else ROME
        exe = "medieval2.exe" if kind == "m2" else "RomeTW.exe"
        game = os.path.join(t, "game")
        os.makedirs(game)
        with open(os.path.join(game, exe), "wb") as f:
            f.write(b"exe")
        sd = os.path.join(src_game, "data")
        dd = os.path.join(game, "data")
        for n in ROOT_FILES:
            if n == "descr_ex.txt" and kind != "rome_rex":
                continue
            p = os.path.join(sd, n)
            if os.path.isfile(p):
                _copy(p, os.path.join(dd, n))
        for n in BASE_FILES:
            p = os.path.join(sd, "world", "maps", "base", n)
            if os.path.isfile(p):
                _copy(p, os.path.join(dd, "world", "maps", "base", n))
        for n in CAMP_FILES:
            p = os.path.join(sd, "world", "maps", "campaign", "imperial_campaign", n)
            if os.path.isfile(p):
                _copy(p, os.path.join(dd, "world", "maps", "campaign", "imperial_campaign", n))
        eng = os.path.join(sd, "text", "english")
        if os.path.isdir(eng):
            for n in os.listdir(eng):
                if n.lower().endswith(".txt"):
                    _copy(os.path.join(eng, n), os.path.join(dd, "text", "english", n))
        if kind == "m2":     # Medieval II reads its strings from .strings.bin only when no .txt: copy the campaign's
            for n in os.listdir(eng) if os.path.isdir(eng) else []:
                if n.lower().endswith(".strings.bin") and n.lower().split(".")[0] in (
                        "expanded", "imperial_campaign_regions_and_settlement_names", "campaign_descriptions"):
                    _copy(os.path.join(eng, n), os.path.join(dd, "text", "english", n))
    else:
        raise ValueError(kind)
    _TEMPLATES[kind] = game
    return game


CAMPAIGN = {"mini": "test", "rome": "imperial_campaign", "rome_rex": "imperial_campaign", "m2": "imperial_campaign"}


def available(kind):
    if kind == "mini":
        return True
    if kind == "m2":
        return os.path.isfile(os.path.join(M2, "data", "descr_sm_factions.txt")) and \
            os.path.isfile(os.path.join(M2, "data", "world", "maps", "campaign", "imperial_campaign",
                                        "descr_strat.txt"))
    return os.path.isfile(os.path.join(ROME, "data", "world", "maps", "campaign", "imperial_campaign",
                                       "descr_strat.txt"))


def fresh_game(kind):
    """(root, game folder): a fresh copy of the template; root also holds an 'outside' folder with a sentinel file
    that no write may touch."""
    root = tempfile.mkdtemp(prefix="rmce_prop_%s_" % kind)
    game = os.path.join(root, "game")
    shutil.copytree(_template(kind), game)
    os.makedirs(os.path.join(root, "outside"))
    with open(os.path.join(root, "outside", "sentinel.txt"), "wb") as f:
        f.write(b"do not touch\r\n")
    return root, game


BACKUPS = ("CampaignEditor_backups", "faction_tool_backups")


def tree(root, skip_backups=True):
    """{relative path: bytes} of every file under root (the backups folders left out when skip_backups)."""
    out = {}
    for d, dirs, fs in os.walk(root):
        if skip_backups and os.path.normcase(d) == os.path.normcase(root):
            dirs[:] = [x for x in dirs if x not in BACKUPS]
        for n in fs:
            p = os.path.join(d, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, root).replace("\\", "/")] = f.read()
    return out


def diff_trees(a, b):
    """[(path, what)] where a and b differ."""
    out = []
    for k in sorted(set(a) | set(b)):
        if k not in a:
            out.append((k, "added"))
        elif k not in b:
            out.append((k, "removed"))
        elif a[k] != b[k]:
            out.append((k, "changed"))
    return out


def first_diff(x, y):
    """A short exact description of where two byte strings first differ."""
    n = next((i for i in range(min(len(x), len(y))) if x[i] != y[i]), min(len(x), len(y)))
    return "len %d vs %d, first difference at byte %d: %r vs %r" % (len(x), len(y), n, x[max(0, n - 40):n + 40],
                                                                   y[max(0, n - 40):n + 40])


def _cleanup():
    for d in (TEMPLATE_ROOT, HOME):
        shutil.rmtree(d, ignore_errors=True)


import atexit  # noqa: E402
atexit.register(_cleanup)
