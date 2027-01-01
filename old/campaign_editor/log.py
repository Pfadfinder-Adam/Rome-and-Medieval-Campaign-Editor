# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The tool's own log and its folder. The exe is meant to lie in the game's folder (beside RomeTW.exe /
medieval2.exe - it then finds the game and every mod by itself); beside it, in a folder of its own, CampaignEditor/
(not among the game's files - the user), the tool keeps what is its own:

    CampaignEditor_logs/           its log (CampaignEditor.log), the logs zips (Save logs) and sessions/: on every
                                   close the session's part of the log and the game's newest system.log.txt
    CampaignEditor_settings.json   what it keeps between starts
    CampaignEditor_addons/         add-ons someone added (addons.library_dir)

Versions up to 0.33 kept them right beside the exe: there they keep working until the user says yes to moving them
in (move_into_own_folder - asked once a version by the window). When run from the source the same lie beside
campaign_editor.py; where the exe's folder cannot be written (Program Files) in %APPDATA%/RTW-M2TW-Campaign-Editor. Older versions' files (RTW-M2TW-Campaign-Editor-files/,
faction_tool.log, faction_tool_settings.json) are moved in once, nothing lost. Kept small: over 1 MB the log
moves to CampaignEditor.log.old."""

import datetime
import os
import traceback

LIMIT = 1 << 20
_path = None
_home = None
SHORT = "CampaignEditor"
LOGS = SHORT + "_logs"                           # beside the exe: the log, the logs zips, the sessions
LOG_NAME = SHORT + ".log"
SETTINGS_NAME = SHORT + "_settings.json"
SESSIONS = "sessions"
GAME_LOG = "game_system.log.txt"                 # the game's own system.log.txt as a session keeps it
KEPT = "game_logs_kept.txt"                      # in a session: which game logs it holds (path|size|time)
KEEP_SESSIONS = 30
SESSIONS_CAP = 40 * 1024 * 1024                  # the sessions folder at most (a game's log can grow to 60 MB)
APPDATA_NAME = "RTW-M2TW-Campaign-Editor"
OWN = SHORT                                      # the folder of its own beside the exe: CampaignEditor/
BESIDE = (LOGS, SETTINGS_NAME, SHORT + "_addons")  # what versions up to 0.33 kept right beside the exe

FOLDER = "RTW-M2TW-Campaign-Editor-files"      # 0.9.2 - 0.28: the tool's folder beside the exe
OLD_FOLDERS = ("RTW-Campaign-Editor-files",)     # its name before 0.9.2
OLD_LOG = "faction_tool.log"
OLD_SETTINGS = "faction_tool_settings.json"


def exe_dir():
    """The folder of the exe (from the source: of campaign_editor.py)."""
    from . import bundle
    exe = bundle.exe()
    if exe:
        return os.path.dirname(exe)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def beside_exe():
    """[names] of the tool's own files an older version left right beside the exe (among the game's files)."""
    d = exe_dir()
    return [n for n in BESIDE if os.path.exists(os.path.join(d, n))]


def _candidates():
    d = exe_dir()
    own = os.path.join(d, OWN)
    yield d if beside_exe() and not os.path.isdir(own) else own     # an older version's place keeps working
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    yield os.path.join(base, APPDATA_NAME)
    yield os.path.join(base, "RTW Faction Tool")                    # where older versions fell back to


def _move(src, dst):
    try:
        if os.path.isfile(src) and not os.path.exists(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.replace(src, dst)
    except OSError:
        pass


def _same(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _copy_old_settings(home):
    """The settings an older version kept in the user's APPDATA copied to home, when home has none yet."""
    dst = os.path.join(home, SETTINGS_NAME)
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    for d in (os.path.join(base, "RTW Faction Tool"), os.path.join(base, APPDATA_NAME)):
        if _same(d, home):
            continue
        for old in (SETTINGS_NAME, OLD_SETTINGS, os.path.join(FOLDER, OLD_SETTINGS)):
            src = os.path.join(d, old)
            if not os.path.isfile(src) or os.path.exists(dst):
                continue
            try:
                import shutil
                shutil.copy2(src, dst)
            except OSError:
                pass


def _names(folder):
    try:
        return os.listdir(folder)
    except OSError:
        return []


def _remove_empty(folder):
    try:
        os.rmdir(folder)
    except OSError:
        pass


def _move_logs(d, home):
    """The log and its .old an older version kept in d into home's logs folder, under their new names."""
    for old, new in ((OLD_LOG, LOG_NAME), (OLD_LOG + ".old", LOG_NAME + ".old")):
        _move(os.path.join(d, old), os.path.join(home, LOGS, new))


def _move_old_folder(d, home):
    """An older version's own folder d into home's places: the settings, the logs and the logs zips made by Save logs;
    the folder goes once it is empty."""
    old_logs = os.path.join(d, "logs")
    _move(os.path.join(d, OLD_SETTINGS), os.path.join(home, SETTINGS_NAME))
    _move_logs(old_logs, home)
    for n in _names(old_logs):
        _move(os.path.join(old_logs, n), os.path.join(home, LOGS, n))
    _move_logs(d, home)
    _remove_empty(old_logs)
    _remove_empty(d)


def _move_old(home, beside=None):
    """Older versions' files into the new places once: the folder RTW-M2TW-Campaign-Editor-files (its settings,
    its logs/ with faction_tool.log and the zips), faction_tool.log / faction_tool_settings.json beside the exe
    (beside: the exe's folder, home's own when not given), and the settings an older version kept in the user's
    APPDATA ('RTW Faction Tool', 'RTW-M2TW-Campaign-Editor') when the exe's folder was not writable - copied, so
    nothing set there is lost."""
    beside = beside or home
    _copy_old_settings(home)
    for folder in (FOLDER,) + OLD_FOLDERS:
        d = os.path.join(beside, folder)
        if os.path.isdir(d):
            _move_old_folder(d, home)
    _move(os.path.join(beside, OLD_SETTINGS), os.path.join(home, SETTINGS_NAME))
    _move_logs(os.path.join(beside, "logs"), home)
    _move_logs(beside, home)


def _merge_into(src, dst):
    """src moved to dst; a folder dst has already gets the pieces it does not have, nothing written over ->
    whether src went. A piece dst has too keeps src there (OSError from removing it)."""
    if not os.path.exists(dst):
        os.replace(src, dst)
        return True
    if not os.path.isdir(src):
        return False
    for sub in os.listdir(src):
        if not os.path.exists(os.path.join(dst, sub)):
            os.replace(os.path.join(src, sub), os.path.join(dst, sub))
    os.rmdir(src)
    return True


def move_into_own_folder():
    """The tool's files an older version left right beside the exe moved into CampaignEditor/ (the user said yes) ->
    [names moved]. A name the folder has already is merged in piece by piece, nothing written over; what the system
    keeps (a file in use) stays where it is - the tool then goes on with its own folder."""
    global _home, _path
    d = exe_dir()
    own = os.path.join(d, OWN)
    os.makedirs(own, exist_ok=True)
    moved = []
    for n in beside_exe():
        try:
            if _merge_into(os.path.join(d, n), os.path.join(own, n)):
                moved.append(n)
        except OSError:
            continue
    _home, _path = None, None                    # found again: the own folder now
    from . import settings
    settings._data = None
    return moved


def _take(d):
    """d made the tool's place: its logs folder, older versions' files moved in, the log opened - OSError when we may
    not write there."""
    os.makedirs(os.path.join(d, LOGS), exist_ok=True)
    # before the probe below makes an empty log; an older version's files lie beside the exe
    _move_old(d, os.path.dirname(d) if os.path.basename(d) == OWN else d)
    with open(os.path.join(d, LOGS, LOG_NAME), "a", encoding="utf-8"):
        pass


def home():
    """The tool's own place (the first one we may write to): the settings and the logs folder lie there."""
    global _home
    if _home is not None:
        return _home
    for d in _candidates():
        try:
            _take(d)
        except OSError:
            continue
        _home = d
        break
    return _home


def logs_dir():
    """Where the log, the logs zips and the sessions go: <the tool's place>/CampaignEditor_logs."""
    h = home()
    return os.path.join(h, LOGS) if h else None


def path():
    """The log file's path."""
    global _path
    if _path is None and home():
        _path = os.path.join(_home, LOGS, LOG_NAME)
    return _path


def exe_game():
    """The game folder the exe lies in (beside RomeTW.exe / medieval2.exe / REX.exe / M2EX.exe), or None."""
    from .newmod import is_game
    d = exe_dir()
    return d if is_game(d) else None


_session_start = None


def session_start():
    """Mark where this session's part of the log begins (called at start)."""
    global _session_start
    p = path()
    try:
        _session_start = (os.path.getsize(p) if p and os.path.exists(p) else 0,
                          datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S"))
    except OSError:
        _session_start = (0, datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S"))


def _keep_own_log(out, offset):
    """This session's part of the tool's log into out (the log moved to .old meanwhile: all of it)."""
    p = path()
    if not p or not os.path.exists(p):
        return
    with open(p, "rb") as fh, open(os.path.join(out, LOG_NAME), "wb") as o:
        fh.seek(offset if offset <= os.path.getsize(p) else 0)
        o.write(fh.read())


def _keep_game_logs(out, files, seen):
    """The game's logs into out, named as the GAME's (a tester read its errors in the session folder as the editor's
    own). Only what a report would send (its start, the middle's errors once each, its end - a tester: the logs grew
    to 61 MB), and not again when the game's log has not changed since a session kept it."""
    from . import report
    for i, f in enumerate(files):
        mark = "%s|%d|%d" % (os.path.abspath(f), os.path.getsize(f), int(os.path.getmtime(f)))
        if mark in seen:
            continue
        name = GAME_LOG if i == 0 else "game_system.log.%d.txt" % i
        with open(os.path.join(out, name), "w", encoding="utf-8", newline="") as o:
            o.write(report._read_tail(f))
        with open(os.path.join(out, KEPT), "a", encoding="utf-8") as o:
            o.write(mark + "\n")


def save_session(game=None, mod_dir=None):
    """On close: CampaignEditor_logs/sessions/<start time>/ gets this session's part of the log and copies of the
    game's newest system.log.txt (the mod's own first) - no button needed; the oldest sessions beyond
    KEEP_SESSIONS go. Returns the folder, or None. Never raises."""
    try:
        import shutil
        from . import report
        logs = logs_dir()
        if not logs or _session_start is None:
            return None
        offset, stamp = _session_start
        root = os.path.join(logs, SESSIONS)
        out = os.path.join(root, stamp)
        os.makedirs(out, exist_ok=True)
        _keep_own_log(out, offset)
        seen = _seen_game_logs(root)
        _keep_game_logs(out, report.game_logs(game, mod_dir, keep=2) if game else [], seen)
        olds = sorted(n for n in os.listdir(root) if os.path.isdir(os.path.join(root, n)))
        for n in olds[:-KEEP_SESSIONS]:
            shutil.rmtree(os.path.join(root, n), ignore_errors=True)
        _cap_sessions(root, out)
        return out
    except Exception:
        return None


def _seen_game_logs(root):
    """The game's logs the sessions already keep: 'path|size|mtime' lines of their game_logs_kept.txt."""
    out = set()
    try:
        for n in os.listdir(root):
            p = os.path.join(root, n, KEPT)
            if not os.path.isfile(p):
                continue
            with open(p, encoding="utf-8", errors="replace") as fh:
                out |= {l.strip() for l in fh if l.strip()}
    except OSError:
        pass
    return out


def _cap_sessions(root, keep):
    """The oldest sessions go while the folder is over SESSIONS_CAP (the newest one, keep, always stays)."""
    import shutil
    sizes = []
    for n in sorted(os.listdir(root)):
        d = os.path.join(root, n)
        if os.path.isdir(d):
            sizes.append((d, sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(d) for f in fs)))
    total = sum(sz for _, sz in sizes)
    for d, sz in sizes:
        if total <= SESSIONS_CAP or os.path.normcase(d) == os.path.normcase(keep):
            continue
        shutil.rmtree(d, ignore_errors=True)
        total -= sz


def write(text):
    """Append a time-stamped entry; never raises (a log must not break the tool)."""
    try:
        p = path()
        if not p:
            return
        if os.path.exists(p) and os.path.getsize(p) > LIMIT:
            os.replace(p, p + ".old")
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(p, "a", encoding="utf-8") as fh:
            fh.write("%s  %s\n" % (stamp, str(text).rstrip().replace("\n", "\n    ")))
    except Exception:
        pass


def error(text, exc=True):
    """An error, with the traceback being handled if there is one."""
    tb = traceback.format_exc() if exc else ""
    write("ERROR " + str(text) + ("\n" + tb if tb and not tb.startswith("NoneType: None") else ""))


def tail(limit=200000):
    """The end of the log for showing in the window."""
    p = path()
    if not p or not os.path.exists(p):
        return ""
    with open(p, encoding="utf-8", errors="replace") as fh:
        data = fh.read()
    return data[-limit:]


# ---------------------------------------------------------------------------
# The game's logs, packed with ours for a report
# ---------------------------------------------------------------------------
def pack(zip_path, game, mod_dir=None, extra_words=()):
    """Write zip_path with faction_tool.log (+ .old) and the game's logs, the person's names cut out as in a sent
    report (report.scrub). Returns [names put in]."""
    import zipfile
    from . import report
    files = report.found(game, mod_dir)
    texts = report.contents(files, report.hidden_words(files, extra_words))
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in texts:
            z.writestr(name, text)
    return [name for name, _ in texts]
