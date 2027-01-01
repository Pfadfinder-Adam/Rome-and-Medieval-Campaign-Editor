# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""A separate mod folder for the new faction, so the base game and the base mod
are never touched. Rome: <game>/<name>, started with -mod:<name>; Medieval II:
<game>/mods/<name>, started with mods/<name>/<name>.cfg ([features] mod = ...).

Medieval II takes one mod folder and falls back to the game's own data for
every file that folder lacks. REX chains by path (-mod:HLR/x reads x, then HLR,
then the game), but a mod beside HLR (-mod:x) does not
read HLR. So a mod built on HLR holds all of HLR: every file is copied (the window's
default), or, asked for, everything but the text files (what the tool edits)
is a hard link - the same file on disk under a second name, no extra space.
A mod built on the plain game holds only what changes (a THIN mod): nothing is
copied, the editor writes the mod's own copy of a game file at its first
change (ModData.under, Plan.borrowed) and the map's other layers at the
first change of the map (Plan._whole_map_folders - the game then builds
map.rwm there; never a campaign's texts or scripts). slim() still takes a whole older copy back to the files that differ.

Hard links need the new folder on the same drive (NTFS); otherwise, or with
copy_all, every file is copied."""

import json
import os
import re
import shutil
import struct

from .plan import BACKUP_DIRS

MARKER = "CampaignEditor_mod.json"
OLD_MARKERS = ("faction_tool_mod.json",)          # written by older versions: still read
# written by the tool, so real copies; the rest is linked - but the game's own caches: it rewrites map.rwm and its
# *.db files in place (OUTPUT_BUFFER opens them "wb"), which writes
# THROUGH a hard link into the base mod's file
COPY_EXT = {".txt", ".json", ".xml", ".nut", ".lua", ".ini", ".cfg", ".csv", ".yml", ".yaml", ".bat", ".cmd",
            ".rwm", ".db"}
# the player's own state the game keeps in a mod's folder (its saves, preferences, replays): a new
# mod starts without the base's
PLAYER_DIRS = {"saves", "preferences", "replays"}
GAME_EXES = ("REX.exe", "RomeTW-ALX.exe", "RomeTW-BI.exe", "RomeTW.exe", "M2EX.exe", "medieval2.exe", "kingdoms.exe")
RE_NAME = re.compile(r"^[A-Za-z0-9_\-]+$")


def game_root_of(data_dir):
    """(game folder, base mod folder name or None for the plain game) for a data folder."""
    base = os.path.dirname(os.path.abspath(data_dir))
    if any(os.path.isfile(os.path.join(base, e)) for e in GAME_EXES):
        return base, None
    return os.path.dirname(base), os.path.basename(base)


def game_of(data_dir):
    """The game folder a data folder belongs to (Medieval II: <game>/mods/<mod>/data)."""
    game = game_root_of(data_dir)[0]
    if os.path.basename(game).lower() == "mods" and is_game(os.path.dirname(game)):
        game = os.path.dirname(game)
    return game


def is_game(folder):
    return bool(folder) and any(os.path.isfile(os.path.join(folder, e)) for e in GAME_EXES)


def list_mods(game):
    """[(label, data folder)] of what a game folder holds: the game's own data, the
    expansions (bi, alexander), every mod folder with a data folder of its own (whole, or holding only the files it
    changes - the rest comes from the game's data, as the game reads it), and Medieval II's mods/<name>/data.
    Sorted: the game first."""
    out = []
    if not game or not os.path.isdir(game):
        return out
    if os.path.isfile(os.path.join(game, "data", "descr_sm_factions.txt")):
        out.append(("(the game's own data)", os.path.join(game, "data")))
    found = []
    for parent, prefix in ((game, ""), (os.path.join(game, "mods"), "mods/")):
        if not os.path.isdir(parent):
            continue
        for n in sorted(os.listdir(parent), key=str.lower):
            if n in BACKUP_DIRS or (not prefix and n.lower() in ("data", "mods")):
                continue
            d = os.path.join(parent, n, "data")
            if os.path.isfile(os.path.join(d, "descr_sm_factions.txt")) or \
                    any(os.path.isdir(os.path.join(d, x)) for x in ("text", "world", "Text", "World")):
                found.append((prefix + n, d))
    return out + found


def marker(mod_dir):
    """The mod folder's mark (made by New mod folder): CampaignEditor_mod.json; an older version's mark is renamed
    to it on the first read (the same content)."""
    for name in (MARKER,) + OLD_MARKERS:
        p = os.path.join(mod_dir, name)
        try:
            with open(p, encoding="utf-8") as f:
                got = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(got, dict):                 # another version's mark: not one this version reads
            continue
        if name != MARKER and not os.path.exists(os.path.join(mod_dir, MARKER)):
            try:
                os.replace(p, os.path.join(mod_dir, MARKER))
            except OSError:
                pass
        return got
    return None


M2_EXES = ("M2EX.exe", "medieval2.exe", "kingdoms.exe")


def is_medieval2(game):
    """A Medieval II game folder: its mods live in mods/<name> and start with a .cfg."""
    return bool(game) and any(os.path.isfile(os.path.join(game, e)) for e in M2_EXES)


def mod_target(data_dir, name):
    """Where a new mod folder goes: <game>/<name> for Rome (started with -mod:<name>),
    <game>/mods/<name> for Medieval II (started with mods/<name>/<name>.cfg)."""
    game = game_of(data_dir)
    return os.path.join(game, "mods", name) if is_medieval2(game) else os.path.join(game, name)


def free_name(data_dir, name):
    """name, or name_2, name_3 ... - the first no folder of the game's mods has yet (the New mod folder window
    proposed M2_New when it was there already and said so only after Create - a tester)."""
    got, n = name, 1
    while os.path.exists(mod_target(data_dir, got)):
        n += 1
        got = "%s_%d" % (name, n)
    return got


def _cfg(base_dir, base_name, name):
    """Medieval II's <name>.cfg: the base mod's own with its folder renamed, else a plain one."""
    if base_name and os.path.isdir(base_dir):
        rx = re.compile(r"mods[/\\]%s\b" % re.escape(base_name), re.I)
        for n in sorted(os.listdir(base_dir)):
            if n.lower().endswith(".cfg"):
                with open(os.path.join(base_dir, n), "rb") as f:
                    text = f.read().decode("latin-1")
                if rx.search(text):
                    return rx.sub("mods/" + name, text)
    # [io] file_first: the mod's loose files are read before the game's packs (data/packs/*.pack hold every vanilla
    # file) - without it medieval2.exe started with this .cfg keeps reading the packed copies of the files the mod
    # changed; M2EX takes it as its default (io.file_first)
    return ("[features]\r\nmod = mods/%s\r\n\r\n[io]\r\nfile_first = true\r\n\r\n[log]\r\n"
            "to = mods/%s/system.log.txt\r\nlevel = * error\r\n" % (name, name))


def _m2_start(game, base_dir, base_name, name):
    """{file name: text} of a Medieval II mod's start files: the .cfg and a .bat that
    starts the game with it (the game's exe from the game folder, two levels up)."""
    exe = next((e for e in M2_EXES if os.path.isfile(os.path.join(game, e))), "medieval2.exe")
    # M2EX's own start files (Teutonic.bat ...) name the mod folder on the command line, not a .cfg
    how = ("--features.mod=mods/%s" % name if exe.lower() == "m2ex.exe"
           else "@mods\\%s\\%s.cfg" % (name, name))
    return {"%s.cfg" % name: _cfg(base_dir, base_name, name),
            "Start_%s.bat" % name: 'cd /d "%%~dp0..\\.."\r\nstart "" %s %s\r\n' % (exe, how)}


def _game_exe(game):
    return next((e for e in GAME_EXES if os.path.isfile(os.path.join(game, e))), "RomeTW.exe")


def _bats(base_dir, base_name, name, game):
    """Start scripts: the base mod's own, with -mod:<base> turned into -mod:<name>."""
    out = {}
    if base_name and os.path.isdir(base_dir):
        rx = re.compile(r"(-mod:)%s\b" % re.escape(base_name), re.I)
        for n in os.listdir(base_dir):
            if not n.lower().endswith((".bat", ".cmd")):
                continue
            with open(os.path.join(base_dir, n), "rb") as f:
                text = f.read().decode("latin-1")
            if rx.search(text):
                out["Start_%s.bat" % name] = rx.sub(lambda m: m.group(1) + name, text)
                break
    if not out:
        # a mod made from Barbarian Invasion or Alexander starts that game, as REX's own
        # "Barbarian Invasion.bat" (-bi) and "Alexander.bat" (-alx) do; without it REX reads the mod over
        # the plain game's data (the user's bi_Empire_east: imperial_campaign parsed with BI's factions)
        flag = {"bi": " -bi", "alexander": " -alx"}.get((base_name or "").lower(), "") \
            if _game_exe(game) == "REX.exe" else ""
        # the game's folder from where the .bat lies (cd ..\. counted from wherever it was started: a shortcut
        # or another folder started the engine away from the game)
        out["Start_%s.bat" % name] = 'cd /d "%%~dp0.."\r\nstart %s%s -nm -show_err -mod:%s\r\n' % (
            _game_exe(game), flag, name)
    return out


RWM_DIR = "world/maps/base"      # where the game saves a thin mod's built map
# with a mod's own world/maps folder the game looks for these on the mod's disk only, never in its own data
# (the maps path is the mod's once the folder is there; the game reads them only when
# it finds them there): Medieval II's music by region, the custom tiles, the exact heights - a thin mod gets
# the game's copies with that folder
ON_DISK_ONLY = ("descr_sounds_music_types.txt", "custom_tiles_db.txt", "map_heights.hgt")


def create_mod(data_dir, name, copy_all=False, progress=None):
    """Make <game>/<name> from the mod (or plain game) that data_dir belongs to.
    Returns (new data folder, summary dict)."""
    if not RE_NAME.match(name or ""):
        raise ValueError("the mod name may use letters, digits, _ and - (like HLR_Saba)")
    _, base_name = game_root_of(data_dir)
    game = game_of(data_dir)
    m2 = is_medieval2(game)
    target = mod_target(data_dir, name)
    if os.path.exists(target):
        raise ValueError("%s already exists - pick another name, or load its data folder to add to it" % target)
    if base_name and base_name.lower() == name.lower():
        raise ValueError("the new mod needs a name other than its base")
    base_dir = os.path.dirname(os.path.abspath(data_dir)) if base_name else game
    # the plain game: a thin mod - nothing copied (an empty text folder marks its data folder, ModData.thin_mod);
    # a mod: the whole mod folder
    sources = [] if not base_name else [(base_dir, target)]
    stats = {"linked": 0, "copied": 0, "renamed": 0, "bytes_copied": 0, "thin": not base_name}
    link_ok = [not copy_all]
    os.makedirs(target)
    if not base_name:
        os.makedirs(os.path.join(target, "data", "text"))
        # the game keeps its built map (map.rwm) in the mod's world/maps/base when the campaign folder holds none of
        # its sources; with no such folder it cannot save it ('WORLD_MAP failed to open save file' in its log, the
        # map built again at every start - the tester's thin mod)
        os.makedirs(os.path.join(target, "data", RWM_DIR))
        from .moddata import _ci
        for n in ON_DISK_ONLY:
            src = _ci(os.path.join(game, "data", *RWM_DIR.split("/")), n)
            if src:
                shutil.copy2(src, os.path.join(target, "data", *RWM_DIR.split("/"), os.path.basename(src)))
                stats["copied"] += 1
    # a Medieval II mod kept in packs (a Kingdoms campaign: mods/americas/packs) names its packed files under its own
    # folder ('mods/americas/data/...'); the game reads a mod's packs only under the mod's folder - copied as they
    # were, the new mod found none of them and crashed at the start: each pack's names are moved to the new folder
    scopes = None
    if m2 and base_name:
        scopes = tuple(os.path.relpath(d, game).replace(os.sep, "/") for d in (base_dir, target))
    try:
        starts = _m2_start(game, base_dir, base_name, name) if m2 else _bats(base_dir, base_name, name, game)
        for src_root, dst_root in sources:
            for dirpath, dirnames, filenames in os.walk(src_root):
                dirnames[:] = [d for d in dirnames if d not in BACKUP_DIRS
                               and not (dirpath == src_root and d.lower() in PLAYER_DIRS)]
                rel = os.path.relpath(dirpath, src_root)
                out_dir = os.path.normpath(os.path.join(dst_root, rel))
                os.makedirs(out_dir, exist_ok=True)
                for n in filenames:
                    if n in (MARKER,) + OLD_MARKERS or n.lower().endswith((".bat", ".cmd") + ((".cfg",) if m2 else ())) \
                            and dirpath == base_dir:
                        continue                  # the start files are written for the new name below
                    src = os.path.join(dirpath, n)
                    names = [n]
                    # files named after the base mod (HLR.idx, HLR.dat): also under the new name
                    if base_name and re.match(r"^%s\." % re.escape(base_name), n, re.I):
                        names.append(name + n[len(base_name):])
                    for dn in names:
                        try:
                            if scopes and n.lower().endswith(".pack") and \
                                    _rescoped(src, os.path.join(out_dir, dn), scopes, stats):
                                continue
                            _put(src, os.path.join(out_dir, dn), link_ok, stats)
                        except OSError as e:
                            # one file that will not copy (a path too long, a name the system cannot take - a
                            # tester under Wine got '[WinError 2] File not found' and no folder at all): left out
                            # and named, the rest is made
                            stats.setdefault("skipped", []).append(
                                (os.path.relpath(src, base_dir).replace("\\", "/"), e.strerror or str(e)))
                            continue
                        if dn != n:
                            stats["renamed"] += 1
                    total = stats["linked"] + stats["copied"]
                    if progress and total % 500 == 0:
                        progress(total)
        for n, text in starts.items():
            with open(os.path.join(target, n), "wb") as f:
                f.write(text.encode("latin-1"))
        # no engine settings files (REX / M2EX's descr_ex / descr_caps_ex): a mod without them runs on the engine's
        # defaults, exactly as with every line switched off - the editor writes one when a setting is changed (the
        # faction limit, Campaign rules), and Check mod files' 'Copy them in' brings the whole list (the user,
        # the mod holds only what was changed; replaces the earlier 'put them in at once')
        with open(os.path.join(target, MARKER), "w", encoding="utf-8") as f:
            json.dump({"base": base_name or "(game)", "linked": link_ok[0]}, f, indent=2)
    except Exception:
        shutil.rmtree(target, ignore_errors=True)
        raise
    if len(stats.get("skipped", ())) and not (stats["linked"] + stats["copied"]):
        shutil.rmtree(target, ignore_errors=True)       # nothing at all could be copied: no empty folder left
        rel, why = stats["skipped"][0]
        raise OSError("no file of %s could be copied (the first: %s - %s)" % (base_name, rel, why))
    stats["target"] = target
    stats["base"] = base_name or "(game)"
    stats["hard_links"] = link_ok[0]
    return os.path.join(target, "data"), stats


CACHE_EXT = (".rwm", ".db")                       # the game's caches it rewrites in place (COPY_EXT)


def unshare_caches(mod_dir):
    """A mod made of hard links by an older version links the game's caches too (map.rwm, the *.db files): the game
    rewrites them in place, so a run of this mod wrote into the base mod's own files. Each such file still shared is
    made the mod's own copy (the same bytes; only the link goes). Only for a mod New mod folder made with links.
    -> [paths made its own]. Never raises."""
    m = marker(mod_dir)
    if not m or not m.get("linked"):
        return []
    out = []
    for dirpath, dirnames, filenames in os.walk(mod_dir):
        dirnames[:] = [d for d in dirnames if d not in BACKUP_DIRS]
        for n in filenames:
            if not n.lower().endswith(CACHE_EXT):
                continue
            p = os.path.join(dirpath, n)
            try:
                if os.stat(p).st_nlink < 2:
                    continue
                tmp = p + ".CampaignEditor_tmp"
                shutil.copy2(p, tmp)
                os.replace(tmp, p)
                out.append(p)
            except OSError:
                try:
                    os.remove(p + ".CampaignEditor_tmp")
                except OSError:
                    pass
    return out


def _rescoped(src, dst, scopes, stats):
    """A pack whose files are named under the old mod folder written at dst with them under the new one: True when
    written so (False: none of its names is under the old folder - copied as it is)."""
    from .gamepacks import rescope_pack
    try:
        moved = rescope_pack(src, dst, *scopes)
    except (OSError, ValueError, struct.error) as e:
        raise OSError("%s: its files could not be named after the new folder (%s)" % (os.path.basename(src), e))
    if not moved:
        return False
    stats["copied"] += 1
    stats["bytes_copied"] += os.path.getsize(dst)
    stats["packs_renamed"] = stats.get("packs_renamed", 0) + 1
    return True


def _put(src, dst, link_ok, stats):
    if link_ok[0] and os.path.splitext(src)[1].lower() not in COPY_EXT:
        try:
            os.link(src, dst)
            stats["linked"] += 1
            return
        except OSError:
            link_ok[0] = False          # another drive or no NTFS: copy from here on
    shutil.copy2(src, dst)
    stats["copied"] += 1
    stats["bytes_copied"] += os.path.getsize(dst)


def slim(data_dir):
    """For a mod built on the plain game: remove every file still identical to
    the game's own (the game falls back to those anyway). Returns the count."""
    removed = 0
    for p in untouched_copies(data_dir):
        os.remove(p)
        removed += 1
    for dirpath, dirnames, filenames in os.walk(data_dir, topdown=False):
        if dirpath != data_dir and not os.listdir(dirpath) and \
                os.path.relpath(dirpath, data_dir).replace(os.sep, "/").lower() != RWM_DIR:
            os.rmdir(dirpath)
    return removed


def untouched_copies(data_dir):
    """The files of a mod built on the plain game that are the game's own, byte
    for byte - copies nobody changed (an older editor put whole campaign folders
    in): the game reads them from its own data anyway, and a copy in the mod
    only shadows what the modder puts elsewhere (the user). Kept:
    the map layers beside a changed one (Plan.MAP_LAYERS - the game builds
    map.rwm from the mod's whole map) and the select pictures beside a changed
    campaign file (the game reads them only from the mod's campaign folder). [] for any other mod (a copy of a mod
    holds its base on purpose)."""
    from .plan import Plan
    target = os.path.dirname(os.path.abspath(data_dir))
    m = marker(target)
    if not m or m.get("base") != "(game)":
        return []
    game = os.path.dirname(target)
    if os.path.basename(game).lower() == "mods" and is_game(os.path.dirname(game)):
        game = os.path.dirname(game)                  # Medieval II: <game>/mods/<name>
    layer = lambda n: n.lower() in Plan.MAP_LAYERS or n.lower().endswith(".hgt")    # noqa: E731
    out = []
    for dirpath, dirnames, filenames in os.walk(data_dir):
        dirnames.sort()
        same, changed_map = [], False
        for n in sorted(filenames):
            p = os.path.join(dirpath, n)
            orig = os.path.join(game, "data", os.path.relpath(p, data_dir))
            if os.path.isfile(orig) and _same(p, orig):
                same.append(n)
            elif layer(n):
                changed_map = True
        rel_dir = os.path.relpath(dirpath, data_dir).replace(os.sep, "/").lower()
        rwm = rel_dir == RWM_DIR
        # a campaign folder of the mod's own holding a changed file: the game looks for every faction's select picture
        # and the mini-map only there (Plan._campaign_pictures_follow) - the game's copies stay
        own_camp = rel_dir.startswith("world/maps/campaign/") and len(same) < len(filenames)
        out += [os.path.join(dirpath, n) for n in same if not (changed_map and layer(n))
                and not (rwm and n.lower() in ON_DISK_ONLY)
                and not (own_camp and (Plan.RE_SELECT_PICTURE.match(n) or Plan.RE_RADAR_PICTURE.match(n)))]
    return out


def untouched_plan(mod, found=None):
    """A Plan taking the untouched copies out of the mod (Check mod files' 'Take them out'): each one backed up,
    Restore puts them back."""
    from .plan import Plan
    plan = Plan(mod, "(check)", "untouched_copies")
    for p in untouched_copies(mod.data) if found is None else found:
        plan.delete(p, "the game's own file byte for byte - the game reads its own")
    return plan


def _same(a, b):
    try:
        if os.path.samefile(a, b):
            return True
    except OSError:
        return False
    if os.path.getsize(a) != os.path.getsize(b):
        return False
    with open(a, "rb") as fa, open(b, "rb") as fb:
        while True:
            x, y = fa.read(1 << 20), fb.read(1 << 20)
            if x != y:
                return False
            if not x:
                return True


def ever_started(folder, game=None):
    """Whether a mod folder shows it ran in the game: a save in its saves/ folder, or a game log (system.log.txt in
    the mod, the game folder or their logs/) naming it ('Mod: <name>'). A tester threw a test mod away believing it
    tested - the game had run the plain campaign; Delete this mod's folder asks once more for a mod never started."""
    name = os.path.basename(os.path.normpath(folder))
    saves = os.path.join(folder, "saves")
    if os.path.isdir(saves) and any(n.lower().endswith(".sav") for n in os.listdir(saves)):
        return True
    rx = re.compile(r"\bmod\s*[:=]\s*(?:mods[/\\])?%s\b|-mod:\s*%s\b|mods[/\\]%s\b"
                    % ((re.escape(name),) * 3), re.I)
    places = [folder, os.path.join(folder, "logs")] + ([game, os.path.join(game, "logs")] if game else [])
    for place in places:
        if not os.path.isdir(place):
            continue
        for n in os.listdir(place):
            if n.lower().startswith("system.log") and n.lower().endswith(".txt"):
                try:
                    with open(os.path.join(place, n), "rb") as fh:
                        if rx.search(fh.read(400000).decode("latin-1", "replace")):
                            return True
                except OSError:
                    pass
    return False


def deletable_mod_folder(data_dir):
    """The mod folder Tools > Delete this mod... may delete for a loaded data folder: <game>/<mod> (Rome) or
    <game>/mods/<mod> (Medieval II). ValueError in plain words for the game's own data, an expansion's (bi,
    alexander) or a folder that is not inside a game - those are never deleted."""
    data = os.path.abspath(data_dir)
    folder = os.path.dirname(data)
    if is_game(folder):
        raise ValueError("this is the game's own data folder, not a mod - it is never deleted")
    if os.path.basename(folder).lower() in ("bi", "alexander", "data") or os.path.basename(data).lower() != "data":
        raise ValueError("%s is the game's own (an expansion), not a mod folder - it is never deleted" % folder)
    parent = os.path.dirname(folder)
    game = os.path.dirname(parent) if os.path.basename(parent).lower() == "mods" else parent
    if not is_game(game):
        raise ValueError("%s does not lie in a game folder (<game>/<mod> or <game>/mods/<mod>) - not deleted" % folder)
    return folder

