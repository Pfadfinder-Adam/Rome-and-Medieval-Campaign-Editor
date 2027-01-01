# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Send a report: the logs (the tool's, the game's system.log.txt, the newest REX crash report), a few words of what
happened and the pictures the user picked go to the editor's author in one click - no account needed.

Anonymous: before anything is packed, every text loses what names the person - the Windows user name (in paths and
as a word), the computer's name, e-mail addresses, Steam IDs, Windows SIDs, IP addresses, the player's name of REX's
crash report (its file name carries it) and whatever words the user asks to hide. The user sees exactly what goes
(Show what is sent) and nothing leaves without the Send button.

The report goes to a small relay (a Cloudflare Worker, worker/report-relay.js in the repo): it keeps the GitHub
token on its side (never in the exe), checks the size and the rate, and files the zip into the author's private
reports repo. The tool only knows the relay's address."""

import base64
import io
import json
import os
import platform
import re
import time
import zipfile

from . import log

# the relay's address (worker/README.md); a settings value 'report_url' overrides it (a test relay)
REPORT_URL = "https://rtw-m2tw-campaign-editor-reports.rmce.workers.dev/"
TEXT_CAP = 1536 * 1024          # a log's newest 1.5 MB (the game's system.log.txt can grow to hundreds of MB)
PICTURE_CAP = 3 * 1024 * 1024   # a picked picture that goes as it is (no Pillow to make it smaller)
BIG_PICTURE_CAP = 40 * 1024 * 1024   # ... one made smaller on the way (small_picture)
PICTURE_SIDE = 2560             # a screenshot's longer side at most, in the report
PICTURE_KEEP = 400 * 1024       # a picture this small goes as it is
PICTURES = 10                   # the zip's 4 MB is the real cap (ZIP_CAP)
ZIP_CAP = 4 * 1024 * 1024       # the relay refuses more
PICTURE_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")

HIDDEN = "<hidden>"
_PATH_USER = re.compile(r"(?i)((?:[A-Z]:)?[\\/]+(?:Users|Documents and Settings|home)[\\/]+)([^\\/\r\n\"'<>|:*?]+)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_STEAM = re.compile(r"\b7656119\d{10}\b")
_SID = re.compile(r"\bS-1-5-21(?:-\d+){3,4}\b")
_IP = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])")
STALE_DUMP = 15 * 60          # seconds between the game's log and a crash report of the same run, at most
_NICK = re.compile(r"^report-(.+)-(\d+)-(\d{2}_\d{2}_\d{2}(?:-\d+)?)\.txt$")
_COMMON = {"user", "admin", "administrator", "owner", "public", "default", "guest", "pc", "desktop", "home"}


def own_words():
    """This computer's names that may stand in a log: the user and computer names Windows (or Linux) gives."""
    out = []
    for k in ("USERNAME", "USER", "LOGNAME", "COMPUTERNAME", "USERDOMAIN"):
        v = (os.environ.get(k) or "").strip()
        if v and v not in out:
            out.append(v)
    try:
        n = platform.node()
        if n and n not in out:
            out.append(n)
    except Exception:
        pass
    return out


def scrub(text, words=()):
    """text without what names the person: paths' user folders, e-mails, Steam IDs, SIDs, IP addresses and each
    of words (as a whole word, any case; words of fewer than 3 letters and everyday ones like 'user' only inside
    paths, or the whole log would be cut up)."""
    text = _PATH_USER.sub(lambda m: m.group(1) + HIDDEN, text)
    text = _EMAIL.sub("<e-mail>", text)
    text = _STEAM.sub("<steam id>", text)
    text = _SID.sub("<sid>", text)
    text = _IP.sub("<ip>", text)
    for w in sorted({w.strip() for w in words if w and w.strip()}, key=len, reverse=True):
        if len(w) < 3 or w.lower() in _COMMON:
            continue
        text = re.sub(r"(?i)(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(w), HIDDEN, text)
    return text


HEAD_CAP = 512 * 1024           # a long log's start: the game reading the mod's files (where load errors are)
MIDDLE_CAP = 256 * 1024         # ... its errors and warnings from the part left out
# ... and the test mod's own lines ([CE_CONDITIONS], [CE_SPECIAL]...: what the test asks the game - a report
# lost them in the 4 MB of the middle left out)
IMPORTANT = re.compile(rb"\[(?:error|fatal|warning|critical)\]|\bERROR\b|\bWARNING\b|ASSERT|[Ee]xception|crash|"
                       rb"\[CE_[A-Z_]+\]")


def _lines(fh, left):
    """The next `left` bytes of fh, line by line (a line of over 1 MB in pieces)."""
    while left > 0:
        line = fh.readline(min(left, 1 << 20))
        if not line:
            return
        left -= len(line)
        yield line


def _says_more(line):
    """Whether the line after an error is the game's own word on it ("Script Error in ... line 702" / "Population of
    2600 is too high for a village"): no new entry, no line of the call stack."""
    return bool(line.strip()) and not re.match(rb"^\d\d:\d\d:\d\d", line) and not line.lstrip().startswith(b"at ")


def _middle_errors(lines, cap):
    """{error or warning line: how many times} of lines, in the order they came, about cap bytes at most; the time at
    a line's start does not count, and what the game says of it on the next line is kept with it."""
    seen, kept = {}, 0
    lines = iter(lines)
    line = next(lines, None)
    while line is not None:
        after = next(lines, None)
        if not IMPORTANT.search(line):
            line = after
            continue
        key = re.sub(rb"^[\d:.]+\s*", b"", line.strip())[:300]
        if after is not None and _says_more(after):
            key += b"  |  " + after.strip()[:300]
            after = next(lines, None)
        if key in seen:
            seen[key] += 1
        elif kept < cap:
            seen[key] = 1
            kept += len(key) + 1
        line = after
    return seen


def _read_tail(path, cap=TEXT_CAP):
    """A log as text, at most about cap bytes: all of it when small; else its start (HEAD_CAP - the game reading the
    mod's files at the start of the campaign is where a mod's mistakes show), the error and warning lines of the
    middle left out (MIDDLE_CAP, each kind once with how many times) and its newest part. What was cut is said."""
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        if size <= cap:
            return fh.read().decode("utf-8", errors="replace")
        head_cap, middle_cap = min(HEAD_CAP, cap // 3), min(MIDDLE_CAP, cap // 6)
        head = fh.read(head_cap)
        head = head[:head.rfind(b"\n") + 1] or head
        tail_size = max(cap - head_cap - middle_cap, cap // 4)
        tail_at = max(len(head), size - tail_size)
        fh.seek(len(head))
        errors = _middle_errors(_lines(fh, tail_at - len(head)), middle_cap)
        fh.seek(tail_at)
        tail = fh.read()
    if tail_at > len(head):
        tail = tail.split(b"\n", 1)[-1]
    middle = b"\n".join(k + (b"  (x%d)" % n if n > 1 else b"") for k, n in errors.items())
    said = "\n[... %d KB in the middle left out - its %d error / warning line(s) kept below, each once ...]\n" % (
        (tail_at - len(head)) // 1024, len(errors))
    return "".join((head.decode("utf-8", errors="replace"), said, middle.decode("utf-8", errors="replace"),
                    "\n[... the newest part ...]\n", tail.decode("utf-8", errors="replace")))


def game_logs(game, mod_dir=None, keep=3):
    """The game's system.log.txt files worth sending, newest first: the mod's own (its folder and its logs/), the
    game folder's and its logs/, and those of every other mod in the game folder (Rome: <game>/<mod>/, Medieval II:
    <game>/mods/<mod>/; also bi/ and alexander/) - the game writes the log where the mod was started from, so it is
    looked for everywhere one level down; at most `keep`, the mod's own always first."""
    seen, mine, others = set(), [], []

    def add(folder, own=False):
        for f in (os.path.join(folder, "system.log.txt"), os.path.join(folder, "logs", "system.log.txt")):
            k = os.path.normcase(os.path.abspath(f))
            if k in seen or not os.path.isfile(f):
                continue
            seen.add(k)
            (mine if own else others).append(f)
    if mod_dir:
        add(mod_dir, own=True)
    add(game)
    for parent in (game, os.path.join(game, "mods")):
        try:
            names = sorted(os.listdir(parent))
        except OSError:
            continue
        for n in names:
            d = os.path.join(parent, n)
            if os.path.isdir(d) and n.lower() not in ("data", "faction_tool_backups", "campaigneditor_backups"):
                add(d)
    newest = lambda fs: sorted(fs, key=lambda f: -os.path.getmtime(f))
    return (newest(mine) + newest(others))[:keep]


def _age(path):
    """'5 minutes ago', '3 hours ago', '2 days ago'."""
    import time
    s = max(0, time.time() - os.path.getmtime(path))
    for size, word in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if s >= size:
            n = int(s // size)
            return "%d %s%s ago" % (n, word, "s" if n != 1 else "")
    return "just now"


LOG_HOWTO = ("The game writes system.log.txt only while its log is on. REX and M2EX keep it on. The original games "
             "need two lines in the preference file they start with (Rome: RomeTW.preference.cfg - or the mod's "
             ".cfg; Medieval II: medieval2.preference.cfg - or the mod's .cfg), under [log]:\n"
             "    [log]\n    to = logs/system.log.txt\n    level = * error\n"
             "Start the game again, do what went wrong, then send the report: the log is in the game's (or the "
             "mod's) logs folder.")


def _last_game():
    """With no mod loaded: the game folder the exe lies in, else the one used last, or None."""
    try:
        from . import settings
        return log.exe_game() or settings.get("game") or None
    except Exception:
        return None


def _crash_report(game, log_times):
    """[the newest crash report of <game>/reports (REX)], or [] when it is not of the game's last run: the log is
    written to its end at the crash, so one far from every log's time is an old one of another day and mod (it went
    with half the reports). With no log: at most two days old."""
    reports = os.path.join(game, "reports")
    if not os.path.isdir(reports):
        return []
    txts = [os.path.join(reports, n) for n in os.listdir(reports) if n.lower().endswith(".txt")]
    txts = [f for f in txts if os.path.isfile(f)]
    if not txts:
        return []
    latest = max(txts, key=os.path.getmtime)
    when = os.path.getmtime(latest)
    stale = abs(when - max(log_times)) > STALE_DUMP if log_times else time.time() - when > 2 * 86400
    if stale:
        return []
    m = _NICK.match(os.path.basename(latest))
    name = "report-%s-%s.txt" % (m.group(2), m.group(3)) if m else os.path.basename(latest)
    return [(latest, "reports/" + name, "the newest crash report (REX)")]


def _kept_session_log():
    """[the game's log the last closed session kept], or []."""
    sess = os.path.join(log.logs_dir() or "", log.SESSIONS)
    try:
        names = sorted(os.listdir(sess), reverse=True)
    except OSError:
        return []
    for n in names:
        for kept in (log.GAME_LOG, "system.log.txt"):       # (sessions before 0.30 kept it as system.log.txt)
            f = os.path.join(sess, n, kept)
            if os.path.isfile(f):
                return [(f, "sessions/%s/system.log.txt" % n,
                         "the game's log kept when the editor closed (%s)" % _age(f))]
    return []


def found(game=None, mod_dir=None):
    """[(path, name in the zip, what it is)] of the logs a report can carry: the tool's log (+ .old), the game's
    system.log.txt (game folder, mod folder, their logs/), the newest crash report of <game>/reports (REX) - its
    name without the player's name. The game's log not found where it lies now: the copy the last session kept."""
    game = game or _last_game()
    out = []
    p = log.path()
    for f, what in ((p, "the editor's log"), ((p or "") + ".old", "the editor's older log")):
        if p and os.path.isfile(f):
            out.append((f, os.path.basename(f), what))
    if game:
        for f in game_logs(game, mod_dir):
            rel = os.path.relpath(f, game).replace("\\", "/")
            out.append((f, rel if not rel.startswith("..") else "mod_system.log.txt",
                        "the game's log, written %s" % _age(f)))
        out += _crash_report(game, [os.path.getmtime(f) for f, n, _ in out if n.endswith("system.log.txt")])
    if not any(n.endswith("system.log.txt") for _, n, _ in out):
        out += _kept_session_log()
    return out


def hidden_words(files, extra=()):
    """The words to hide: this computer's names, the players' names REX crash reports carry, the user's own."""
    words = own_words() + [w for w in extra if w]
    for f, _, _ in files:
        m = _NICK.match(os.path.basename(f))
        if m:
            words.append(m.group(1))
    return words


# what was sent already (a tester: "if the program has sent this log, it does not send it again"): a finished log
# (the game's, a crash report, the editor's older log) by its path, size and time; the editor's own growing log by
# how far it was sent - the next report carries only what came after.
def _mark(f):
    return "%s|%d|%d" % (os.path.normcase(os.path.abspath(f)), os.path.getsize(f), int(os.path.getmtime(f)))


def already_sent(f):
    """The report number a log went with already (unchanged since), or None."""
    from . import settings
    try:
        return (settings.get("reports_sent_logs") or {}).get(_mark(f))
    except OSError:
        return None


def _files_mark(mod):
    """What says the mod's file list changed, fast (no walk through its files): its data folder, the folder's own
    time and the newest of the editor's backups (every write makes one) and of Restore."""
    from .plan import BACKUP_DIRS
    root = os.path.dirname(os.path.abspath(mod.data))
    times = []
    for p in [mod.data] + [os.path.join(root, b) for b in BACKUP_DIRS]:
        try:
            times.append(int(os.path.getmtime(p)))
            if p != mod.data:
                times += [int(os.path.getmtime(os.path.join(p, n))) for n in os.listdir(p)]
        except OSError:
            pass
    return "%s|%d" % (os.path.normcase(os.path.abspath(mod.data)), max(times or [0]))


def files_sent(mod):
    """The report number the mod's file list went with, the mod unchanged by the editor since (a report: send
    it again only when something changed, like the logs), or None."""
    from . import settings
    if mod is None:
        return None
    try:
        return (settings.get("reports_sent_files") or {}).get(_files_mark(mod))
    except OSError:
        return None


def remember_files_sent(mod, rid):
    from . import settings
    marks = dict(settings.get("reports_sent_files") or {})
    marks[_files_mark(mod)] = rid
    settings.put("reports_sent_files", dict(list(marks.items())[-50:]))


def remember_sent_logs(files, rid):
    """After a report went: its finished logs and how far the editor's log was sent."""
    from . import settings
    marks = dict(settings.get("reports_sent_logs") or {})
    for f, name, _ in files:
        try:
            if os.path.normcase(os.path.abspath(f)) == os.path.normcase(os.path.abspath(log.path() or "")):
                settings.put("reports_log_sent_upto", {"path": os.path.abspath(f), "offset": os.path.getsize(f),
                                                      "rid": rid})
            else:
                marks[_mark(f)] = rid
        except OSError:
            pass
    settings.put("reports_sent_logs", dict(list(marks.items())[-200:]))


def _editor_log_part(f):
    """The editor's log from where the last report left off (with a line saying so), or None for all of it."""
    from . import settings
    upto = settings.get("reports_log_sent_upto") or {}
    try:
        if os.path.normcase(upto.get("path") or "") != os.path.normcase(os.path.abspath(f)):
            return None
        off = int(upto.get("offset") or 0)
        if not 0 < off <= os.path.getsize(f):
            return None                          # the log moved to .old meanwhile: all of it
        with open(f, "rb") as fh:
            fh.seek(off)
            new = fh.read()
        return "[... the log before this went with report %s ...]\n" % upto.get("rid", "?") + \
            new.decode("utf-8", errors="replace")
    except (OSError, ValueError):
        return None


def contents(files, words):
    """[(name in the zip, scrubbed text)] of the picked logs (the editor's own log from where the last report left
    off)."""
    out = []
    for f, name, _ in files:
        try:
            part = _editor_log_part(f) if os.path.basename(f) == log.LOG_NAME else None
            out.append((name, scrub(part if part is not None else _read_tail(f), words)))
        except OSError as e:
            out.append((name + ".error.txt", "could not read it: %s" % scrub(str(e), words)))
    return out


def about(mod=None, version="", words=()):
    """What the report says of the set-up (no names): the editor's version, Windows, the game, the engine, the
    mod's folder name - each of words cut out of it, as out of the logs."""
    info = {"editor": version, "system": platform.platform(terse=True)}
    if mod is not None:
        try:
            from .limits import engine_of, game_kind
            info["game"] = "Medieval II" if game_kind(mod) == "medieval2" else "Rome"
            info["engine"] = engine_of(mod) or "none"
            info["mod"] = os.path.basename(os.path.dirname(os.path.abspath(mod.data)))
        except Exception:
            pass
    return {k: scrub(str(v), words) for k, v in info.items()}


MOD_FILES = "mod_files.txt"
MOD_FILES_CAP = 60000           # lines - a whole game folder picked as the 'mod' stays a list, not megabytes


def mod_files(mod, words=()):
    """The mod's file list for a report (a manifest of names, sizes and dates): every
    file of its data folder and the files beside it (configuration.cfg, a .bat) - path, size, date, and how it stands
    to the game's / REX's manifest by name and size (new = not a file of a clean install, other size = the
    game has it with another size). No contents, no
    reading of the files (a walk, under a second on a big mod). None without a mod."""
    if mod is None or not getattr(mod, "data", None) or not os.path.isdir(mod.data):
        return None
    import time
    root = os.path.dirname(os.path.abspath(mod.data))
    try:
        from .scan import Origins
        origins = Origins.for_mod(mod)
    except Exception:
        origins = None

    def tag(rel, size):
        if origins is None:
            return ""
        low = rel.replace(os.sep, "/").lower()
        known = [e for e in (origins.game.get(low), origins.rex.get(low)) if e]
        if not known:
            return "new"
        return "" if any(e[0] == size for e in known) else "other size"

    rows, total, counts = [], 0, {"new": 0, "other size": 0}

    def add(path, rel):
        nonlocal total
        try:
            st = os.stat(path)
        except OSError:
            return
        total += st.st_size
        t = tag(rel, st.st_size)
        if t:
            counts[t] += 1
        rows.append("%s\t%d\t%s\t%s" % (rel.replace(os.sep, "/"), st.st_size,
                                          time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime)), t))
    try:
        for name in sorted(os.listdir(root)):
            if os.path.isfile(os.path.join(root, name)):
                add(os.path.join(root, name), name)
    except OSError:
        pass
    for here, dirs, names in os.walk(mod.data):
        dirs.sort()
        for name in sorted(names):
            path = os.path.join(here, name)
            add(path, os.path.relpath(path, root))
    head = ["The mod's files (no contents): path, size in bytes, last changed, and against %s: new = not a file "
            "of a clean install (Medieval II keeps its own data in .pack files, so files unpacked from them are new "
            "too), other size = the game has it with another size, empty = the game's size." % (
                origins.label() if origins is not None else "no game manifest (none found)"),
            "%d files, %d MB; %d new, %d other size." % (len(rows), total // (1024 * 1024), counts["new"],
                                                         counts["other size"]), ""]
    if len(rows) > MOD_FILES_CAP:
        head.append("(only the first %d of %d listed)" % (MOD_FILES_CAP, len(rows)))
        rows = rows[:MOD_FILES_CAP]
    return scrub("\n".join(head + rows) + "\n", words)


# where the game fell, by the functions of a crash report's call stack (M2EX writes them with its symbols) - the
# reports said only 'a crash report was written' while the log said 'No crash'
CRASH_PLACES = [
    (r"AI_GLOBAL_PRODUCTION_CONTROLLER::pr_(?:region_production_type_get_new|add_new_controllers)",
     "as the campaign started, in the AI's look at a town's neighbours: a land region next to a faction's town has "
     "no town and no owner (its town stood on a tile the game puts no town on, and the game skipped the region). "
     "Drag that town (Map) to flat open land; Check names every such town"),
    (r"BattleModels::Load|LoadBattleModels",
     "while it read the battle models (data/unit_models/battle_models.modeldb): the file is damaged or not in the "
     "form the game reads (a hand edit or a tool that wrote it). Put the mod's earlier battle_models.modeldb back; "
     "Check says whether the editor can read it"),
    (r"\bload_game\b",
     "while it loaded a saved game: a save made before the campaign map was changed (regions, borders, towns) or "
     "by another build of the engine cannot be loaded. Start the campaign anew instead of loading that save"),
]
_FRAME = re.compile(r"^\s*0x[0-9A-Fa-f]+\s+0x[0-9A-Fa-f]+\s+(.+?)\+[0-9A-Fa-f]+\b", re.M)


def crash_place(path):
    """Plain words of where a crash report's call stack says the game fell, or ''; the first function of the game
    when no known place matches."""
    try:
        with open(path, "rb") as fh:
            text = fh.read(256 * 1024).decode("latin-1")
    except OSError:
        return ""
    at = text.find("Stack")
    funcs = _FRAME.findall(text[at:] if at >= 0 else text)
    stack = "\n".join(funcs)
    for pattern, words in CRASH_PLACES:
        if re.search(pattern, stack):
            return words
    own = [f for f in funcs if not re.match(r"(?:RaiseException|CxxThrowException|BaseThreadInitThunk|"
                                            r"RtlUserThreadStart|static int|boost::)", f)]
    return "in %s" % own[0].strip() if own else ""


def doctor(files):
    """The crash doctor's headline (gamelog.verdict) of the newest game log among files ([(path, name, what)]),
    or ''. With a crash report of that run among files, the stop is said with where the game fell (crash_place)
    - not 'No crash in the game's log' - and the error of the log that crashes it later after it."""
    from . import gamelog
    logs = [f for f, n, _ in files if n.endswith("system.log.txt") and os.path.isfile(f)]
    dumps = [f for f, n, _ in files if n.startswith("reports/") and os.path.isfile(f)]
    head = ""
    if logs:
        try:
            text = _read_tail(max(logs, key=os.path.getmtime), cap=8 * 1024 * 1024)
            v = gamelog.verdict(text)
            head = v["headline"] if v else ""
        except Exception:
            head = ""
    if not dumps:
        return head
    if head.startswith("The game stopped"):
        if "no words of its own" in head or "names no cause" in head:     # the crash report knows where it was
            place = crash_place(dumps[0])
            return head + (" - " + place if place else "")
        return head
    place = crash_place(dumps[0])
    out = "The game stopped: a crash report was written%s" % (" - " + place if place else "")
    later = head.partition("the one that crashes it later: ")[2]
    if later:
        out += ". The game's log: %s" % later
    return out


def build_zip(texts, message="", contact="", info=None, pictures=(), words=(), doctor=""):
    """The report's zip as bytes: report.txt (the crash doctor's word first, what happened, the contact, the set-up),
    the scrubbed logs, the pictures (as they are - the user picked them)."""
    info = dict(info or {})
    head = ["The game's log says: %s" % scrub(doctor, words), ""] if doctor else []
    head += ["What happened:", scrub(message.strip(), words) or "(not said)", "",
            "Contact (given by the sender): %s" % (contact.strip() or "none"), ""]
    head += ["%s: %s" % (k, scrub(str(v), words)) for k, v in info.items()]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("report.txt", "\n".join(head) + "\n")
        for name, text in texts:
            z.writestr(name, text)
        for p in list(pictures)[:PICTURES]:
            name, data = small_picture(p)
            z.writestr("pictures/" + scrub(name, words), data)
    return buf.getvalue()


def size_words(size):
    """A log's size in the report window, with what of it goes (the user: a 5400 KB game log looked too
    big to send - it goes cut and packed, about a twentieth)."""
    if size <= TEXT_CAP:
        return "%d KB, packed smaller" % (size // 1024) if size > 64 * 1024 else "%d KB" % (size // 1024)
    return "%d KB - goes cut to its start, its errors and its end (%d KB at most), packed smaller" % (
        size // 1024, TEXT_CAP // 1024)


def small_picture(path):
    """(name, bytes) of a picked picture for the zip - made small enough that a few screenshots fit the 4 MB the
    service takes (the user: 'I could not add the game's log and two screenshots'): one over
    PICTURE_KEEP goes as a JPEG of at most PICTURE_SIDE pixels (quality 85 - a 3 MB PNG screenshot becomes about
    300 KB, its words still readable); a small one, or with no Pillow, as it is."""
    name = os.path.basename(path)
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) <= PICTURE_KEEP:
        return name, data
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                ground = Image.new("RGB", im.size, (255, 255, 255))
                ground.paste(im, mask=im.split()[-1])
                im = ground
            elif im.mode != "RGB":
                im = im.convert("RGB")
            im.thumbnail((PICTURE_SIDE, PICTURE_SIDE))
            out = io.BytesIO()
            im.save(out, "JPEG", quality=85, optimize=True)
    except Exception:
        return name, data
    if out.tell() >= len(data):
        return name, data
    return os.path.splitext(name)[0] + ".jpg", out.getvalue()


def picture_problem(path):
    """Why a picked picture cannot go, or None."""
    if not path.lower().endswith(PICTURE_EXT):
        return "%s is not a picture (png, jpg, bmp, gif, webp)" % os.path.basename(path)
    try:
        import PIL  # noqa: F401  - pictures are made smaller on the way (small_picture)
        cap = BIG_PICTURE_CAP
    except ImportError:
        cap = PICTURE_CAP
    if os.path.getsize(path) > cap:
        return "%s is over %d MB" % (os.path.basename(path), cap // (1024 * 1024))
    return None


def url():
    from . import settings
    return (settings.get("report_url") or REPORT_URL).strip()


def ssl_context():
    """The certificates to trust when sending: Windows' own store AND the certifi bundle inside the exe - an old
    Windows or an antivirus that checks web traffic may lack the root the report service's certificate comes from
    ('SSL: CERTIFICATE_VERIFY_FAILED' - a player's report did not go)."""
    import ssl
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except Exception:
        pass
    return ctx


def _post(path, payload, version="", timeout=60, what="the report service"):
    """One JSON POST to the relay (path '' = a new report, 'answers', 'reply'); its JSON answer. RuntimeError in
    plain words when it did not go."""
    import urllib.error
    import urllib.request
    where = url()
    if not where:
        raise RuntimeError("the report service is not set up in this version yet - save the zip instead and send "
                           "it on Discord or GitHub")
    if path:
        where = where.rstrip("/") + "/" + path
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(where, data=body, method="POST", headers={
        "Content-Type": "application/json", "User-Agent": "RTW-M2TW-Campaign-Editor/%s (+pfa)" % version})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_context()) as r:
            return json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            why = json.loads(e.read().decode("utf-8")).get("error") or e.reason
        except Exception:
            why = e.reason
        raise RuntimeError("%s said no (%s): %s" % (what, e.code, why))
    except (urllib.error.URLError, OSError, ValueError) as e:
        why = getattr(e, "reason", e)
        if "SSL" in str(why) or "CERTIFICATE" in str(why).upper():
            raise RuntimeError("the connection to the report service was refused by a security check on this PC "
                               "(%s) - often an antivirus that checks web traffic. Save the zip instead and send "
                               "it on Discord or GitHub." % why)
        raise RuntimeError("could not reach the report service (%s) - is the internet on?" % why)


def send(data, message="", contact="", info=None, timeout=60, full=False):
    """The zip to the relay; the report's number it answers (like R-YYYYMMDD-XXXXXX), with full=True (number, issue)
    - the issue lets the editor ask for answers later. Raises RuntimeError in plain words when it did not go."""
    if len(data) > ZIP_CAP:
        raise RuntimeError("the report is %d KB, over the %d KB the service takes - leave a picture or a log out"
                           % (len(data) // 1024, ZIP_CAP // 1024))
    answer = _post("", {"message": message[:4000], "contact": contact[:200], "info": info or {},
                        "zip": base64.b64encode(data).decode("ascii")}, (info or {}).get("editor", ""), timeout)
    if not answer.get("id"):
        raise RuntimeError("the report service gave no report number: %s" % answer.get("error", answer))
    if full:
        return answer["id"], int(answer.get("issue") or 0)
    return answer["id"]


# --- answers to my reports: the editor keeps the numbers it sent; the relay gives back the author's comments on them
# (the reporter cannot see the private reports repo). The number is random and known only to the sender.
RE_SENT = re.compile(r"Report sent: (R-\d{8}-[0-9A-F]{6})")
RE_ID = re.compile(r"^R-\d{8}-[0-9A-F]{6}$")
CHECK_EVERY = 3 * 3600          # seconds between the checks on start
KEEP_SENT = 30                  # the relay answers 30 numbers at a time


def remember_sent(rid, issue=0, kind="bug", title=""):
    """A sent report into the settings list (newest first) - Answers to my reports asks for these."""
    import time
    from . import settings
    rows = [r for r in (settings.get("reports_sent") or []) if isinstance(r, dict) and r.get("id") != rid]
    rows.insert(0, {"id": rid, "issue": int(issue or 0), "kind": kind, "title": (title or "")[:120],
                    "at": time.strftime("%Y-%m-%d %H:%M")})
    settings.put("reports_sent", rows[:KEEP_SENT])


def _own_logs():
    """The texts of the editor's log and its older one."""
    out = []
    folder = log.logs_dir()
    for name in (log.LOG_NAME, log.LOG_NAME + ".old"):
        try:
            with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as fh:
                out.append(fh.read())
        except (OSError, TypeError):
            pass
    return out


def sent_reports(log_texts=None):
    """Every report this editor sent: the settings list, plus numbers in the log ('Report sent: R-...') from versions
    before the list was kept. [{id, issue, kind, title, at}], newest first."""
    from . import settings
    rows = [dict(r) for r in (settings.get("reports_sent") or []) if isinstance(r, dict) and RE_ID.match(
        str(r.get("id", "")))]
    have = {r["id"] for r in rows}
    for rid in RE_SENT.findall("\n".join(_own_logs() if log_texts is None else log_texts)):
        if rid not in have:
            have.add(rid)
            rows.append({"id": rid, "issue": 0, "kind": "", "title": "", "at": rid[2:10]})
    return rows[:KEEP_SENT]


def answers(rows, version="", timeout=30):
    """The relay's answers for the reports: {id: {issue, state ('open' / 'closed'), reason ('completed' /
    'not_planned' / ''), messages [{from 'author' | 'you', text, at}]}}. Raises RuntimeError like send."""
    got = _post("answers", {"reports": [{"id": r["id"], "issue": int(r.get("issue") or 0)} for r in rows]},
                version, timeout)
    out = got.get("answers") or {}
    return out if isinstance(out, dict) else {}


def send_reply(rid, issue, message, data=None, version="", timeout=60):
    """The reporter's answer to the author, a comment on the same report (data: a zip of new pictures / logs)."""
    payload = {"id": rid, "issue": int(issue or 0), "message": message[:4000]}
    if data:
        if len(data) > ZIP_CAP:
            raise RuntimeError("the files are %d KB, over the %d KB the service takes" % (len(data) // 1024,
                                                                                       ZIP_CAP // 1024))
        payload["zip"] = base64.b64encode(data).decode("ascii")
    got = _post("reply", payload, version, timeout)
    if not got.get("ok"):
        raise RuntimeError("the report service did not take the reply: %s" % got.get("error", got))


def state_words(a):
    """A report's state in plain words."""
    if not a:
        return "no answer yet"
    if a.get("state") == "closed":
        return "closed - not planned" if a.get("reason") == "not_planned" else "closed - fixed / done"
    return "open"


def news(all_answers, seen):
    """The reports with something new since they were last looked at: more author messages than seen, or the state
    changed. seen = {id: {'n': author messages, 'state': 'open|closed reason'}} (settings 'reports_seen')."""
    out = []
    for rid, a in (all_answers or {}).items():
        n = sum(1 for m in a.get("messages", []) if m.get("from") == "author")
        st = "%s %s" % (a.get("state", ""), a.get("reason", ""))
        old = (seen or {}).get(rid) or {}
        if not isinstance(old, dict) or not isinstance(old.get("n", 0), int):    # another version's form
            old = {}
        if n > old.get("n", 0) or (old and st != old.get("state")) or (not old and a.get("state") == "closed"):
            out.append(rid)
    return out


def mark_seen(all_answers, ids=None):
    """Remember what was shown, so it is no longer 'new'."""
    from . import settings
    seen = dict(settings.get("reports_seen") or {})
    for rid, a in (all_answers or {}).items():
        if ids is None or rid in ids:
            seen[rid] = {"n": sum(1 for m in a.get("messages", []) if m.get("from") == "author"),
                         "state": "%s %s" % (a.get("state", ""), a.get("reason", ""))}
    settings.put("reports_seen", seen)
