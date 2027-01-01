# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Forts and watchtowers of a campaign's descr_strat.txt: moved, removed and added on the Map (Edit forts &
watchtowers), both games.

A fort / watchtower is one line: `watchtower 53 152` (Barbarian Invasion, in its region section after the
diplomacy), `fort 263 330 cerin_amroth_fort culture middle_eastern permanent name Cerin Amroth` (Medieval II
mods, in a faction's block). Their exact form differs by game and mod, and neither vanilla Rome nor vanilla Medieval
II has one, so a new one copies a line of the same kind the campaign already has - the nearest one, only its tile
changed, put right after it (same section, same owner). Without such a line it is written in the regions section at
the end of the file, the form both exes read there (RomeTW.exe / medieval2.exe strings: region, road_level,
farming_level, famine_threat, fort, watchtower; Medieval II's fort wants a type and a culture - wooden_fort is the
exe's own) and Barbarian Invasion uses for its 53 watchtowers:
    region Britannia_Inferior / road_level 0 / farming_level 0 / famine_threat 0 / watchtower 53 152
A region the section lists already gets the line under its block. The region needs a town (the game: 'it doesn't
have a settlement').
A moved one keeps its line, only the tile changes; a removed one loses its line.

Rome's wonders (landmarks) go the same way: `landmark pharos 178, 21` near the top of descr_strat.txt (its
landmarks section), the type one of descr_sm_landmarks.txt (its strat model, picture, battle map). A new one is
written in that form after the last landmark line. Medieval II's exe reads no landmark lines (no such word in it)."""

import re

from .strat import RE_FORT, Strat

KINDS = ("fort", "watchtower")
LANDMARK = "landmark"
RE_XY_PART = re.compile(r"^(\s*(?:fort|watchtower|landmark)\s+(?:[A-Za-z_]\w*\s+)?)(-?\d+)(\s*,?\s*)(-?\d+)")


def landmark_types(mod):
    """The wonder types of descr_sm_landmarks.txt (Rome), [] when the mod has none."""
    p = mod.find("descr_sm_landmarks.txt")         # the mod's own, else the game's under a thin mod
    if not p:
        return []
    out = []
    for line in mod.load(p).texts():
        t = line.split(";")[0].split()
        if len(t) >= 2 and t[0] == "type":
            out.append(t[1])
    return out


def _landmark_at(f):
    """The line after which a new landmark goes: the last landmark, else the landmarks section's comment, else
    before the first resource line."""
    from .strat import RE_FORT as RF
    from .textio import strip_comment
    last = None
    for i in range(len(f.raw)):
        m = RF.match(strip_comment(f.text(i)))
        if m and m.group(1) == LANDMARK:
            last = i
    if last is not None:
        return last
    for i in range(len(f.raw)):
        t = f.text(i)
        if "landmarks section" in t:
            return i
        if t.split()[:1] == ["resource"]:
            return i - 1
    return -1


def read(mod, campaign):
    """[strat.Fort] of the campaign (every line of the file, the diplomacy part too)."""
    return Strat(mod.load(mod.campaign_file(campaign, "descr_strat.txt"))).forts


# A fort or watchtower right beside a town or another fort / watchtower: plain Rome with REX skipped one ('watchtower
# positioned on an invalid tile', the in-game tester's run 2202 - a watchtower next to a fort); Barbarian Invasion's 53
# watchtowers all stand 2 tiles or more from a town and from each other. Wonders may stand beside a town (vanilla).
APART = 2


def problem(mod, campaign, xy, taken=(), kind=None, apart_from=None):
    """None, or why a fort / watchtower (kind; a wonder: LANDMARK, None: either) may not stand on tile xy: on land,
    not on a town, port or another one; a fort or watchtower not right beside a town or another one (apart_from: the
    tiles of the forts and watchtowers for that, when taken holds wonders too - a wonder may stand beside one)."""
    x, y = xy
    img = mod.region_map(campaign)
    if not (0 <= x < img.width and 0 <= y < img.height):
        return "off the map"
    if mod.is_sea(campaign, (x, y)):
        return "not on the sea"
    if tuple(xy) in {tuple(t) for t in mod.city_tiles(campaign).values()}:
        return "a town stands there"
    if img.get(x, y) in ((0, 0, 0), (255, 255, 255)):
        return "a town or port stands there"
    if tuple(xy) in {tuple(t) for t in taken}:
        return "another fort or watchtower stands there"
    if kind in KINDS:
        near = [t for t in mod.city_tiles(campaign).values() if max(abs(t[0] - x), abs(t[1] - y)) < APART]
        if near:
            return "right beside a town - the game skips a fort or watchtower there (keep a tile between)"
        if any(max(abs(t[0] - x), abs(t[1] - y)) < APART for t in (taken if apart_from is None else apart_from)):
            return "right beside another fort or watchtower - the game skips it (keep a tile between)"
    return mod.land_problem(campaign, (x, y))


def example(forts, kind, xy):
    """The line a new `kind` at xy copies: the nearest one of that kind, or None."""
    same = [f for f in forts if f.kind == kind]
    if not same:
        return None
    return min(same, key=lambda f: (f.xy[0] - xy[0]) ** 2 + (f.xy[1] - xy[1]) ** 2)


def moved_line(text, xy):
    """The fort line with its tile changed, the rest (spacing, comma, type, culture, name, comment) kept."""
    return RE_XY_PART.sub(lambda m: "%s%d%s%d" % (m.group(1), xy[0], m.group(3), xy[1]), text, count=1)


def apply(plan, campaign, changes):
    """changes = {'moved': {line: (x, y)}, 'removed': [line], 'added': [{'kind', 'xy'}]} (JSON keys may be
    strings; line = the line's index in descr_strat.txt as read). Run before the resources (whose lines lie
    above the forts)."""
    if not changes:
        return
    moved = {int(k): tuple(v) for k, v in (changes.get("moved") or {}).items()}
    removed = {int(k) for k in changes.get("removed") or []}
    added = list(changes.get("added") or [])
    if not (moved or removed or added):
        return
    mod = plan.mod
    f = plan.edit(mod.campaign_file(campaign, "descr_strat.txt"))
    now = Strat(f).forts
    by_line = {fo.line: fo for fo in now}
    for k in list(moved) + list(removed):
        if k not in by_line:
            raise ValueError("no fort or watchtower on line %d of descr_strat.txt (the file changed?)" % (k + 1))
    final = [moved.get(fo.line, fo.xy) for fo in now if fo.line not in removed] + [tuple(a["xy"]) for a in added]

    def others(xy):
        rest = list(final)
        rest.remove(tuple(xy))
        return rest
    wonders = [tuple(a["xy"]) for a in added if a["kind"] == LANDMARK]

    def forts_near(xy):
        """others(xy) without the new wonders: the Map lets a wonder stand beside a fort or watchtower (it judges a
        wonder with no kind), so Apply does not refuse the fort or watchtower for it."""
        rest = others(xy)
        for w in wonders:
            if w in rest:
                rest.remove(w)
        return rest

    for line, xy in moved.items():
        fo = by_line[line]
        why = problem(mod, campaign, xy, others(xy), fo.kind, forts_near(xy))
        if why:
            raise ValueError("the %s at %d, %d cannot go to %d, %d: %s" % (fo.kind, fo.xy[0], fo.xy[1], xy[0], xy[1],
                                                                           why))
        block = _block_region(f, line)
        if block and _region_at(mod, campaign, xy) not in (None, block):
            # in the regions section the line belongs to its region's block: moved into another region it moves
            # there (removed here, added there - the game skips one under the wrong region)
            removed.add(line)
            added.append({"kind": fo.kind, "xy": list(xy), "copy": line})
            continue
        f.set(line, moved_line(f.text(line), xy))
        plan.note(f, "%s moved from %d, %d to %d, %d" % (fo.kind, fo.xy[0], fo.xy[1], xy[0], xy[1]))
    inserts = []                                   # (after line, text)
    blocks = {}                                    # a region block made in this run: its header -> its insert

    def put(after, text):
        """An insert; a second line for a region block this run makes joins that block (one block a region)."""
        head = text.split("\n")[:-1]
        key = "\n".join(head)
        if head and key in blocks:
            k = blocks[key]
            inserts[k] = (inserts[k][0], inserts[k][1] + "\n" + text.split("\n")[-1])
            return
        if head:
            blocks[key] = len(inserts)
        inserts.append((after, text))
    for a in added:
        kind, xy = a["kind"], tuple(a["xy"])
        if kind == LANDMARK:
            why = problem(mod, campaign, xy, others(xy))
            if why:
                raise ValueError("a new wonder at %d, %d: %s" % (xy[0], xy[1], why))
            if a.get("type") not in landmark_types(mod):
                raise ValueError("'%s' is not a wonder of descr_sm_landmarks.txt" % a.get("type"))
            inserts.append((_landmark_at(f), "landmark\t%s\t%d,\t%d" % (a["type"], xy[0], xy[1])))
            plan.note(f, "new wonder %s at %d, %d" % (a["type"], xy[0], xy[1]))
            continue
        if kind not in KINDS:
            raise ValueError("'%s' is neither a fort nor a watchtower" % kind)
        why = problem(mod, campaign, xy, others(xy), kind, forts_near(xy))
        if why:
            raise ValueError("a new %s at %d, %d: %s" % (kind, xy[0], xy[1], why))
        ex = by_line[a["copy"]] if a.get("copy") is not None else \
            example([fo for fo in now if fo.line not in removed], kind, xy)
        if ex is None:
            after, text = region_line(mod, campaign, f, kind, xy)
            put(after, text)
            plan.note(f, "new %s at %d, %d (in the regions section at the end of the file)" % (kind, xy[0], xy[1]))
            continue
        start = Strat(f).diplomacy_start
        if start is not None and ex.line >= start:
            # the regions section after the diplomacy (Barbarian Invasion's watchtowers): the line goes under the
            # block of the region its tile lies in, not beside the nearest one (that one may be the next region's -
            # BI with REX: 'watchtower region Sarmatia(157:104) does not match up to region name(Thracia), skipping')
            after, text = region_line(mod, campaign, f, kind, xy)
            put(after, "\n".join(text.split("\n")[:-1] + [moved_line(f.text(ex.line), xy)]))
            plan.note(f, "new %s at %d, %d (in its region's block, the line copied from the one at %d, %d)" % (
                kind, xy[0], xy[1], ex.xy[0], ex.xy[1]))
            continue
        inserts.append((ex.line, moved_line(f.text(ex.line), xy)))
        plan.note(f, "new %s at %d, %d (its line copied from the one at %d, %d%s)" % (
            kind, xy[0], xy[1], ex.xy[0], ex.xy[1], ", %s's" % ex.owner if ex.owner else ""))
    # bottom up, so the lines above keep their places
    ops = [(line, "del", None) for line in removed] + [(line, "add", text) for line, text in inserts]
    for line, op, text in sorted(ops, key=lambda o: (-o[0], o[1] == "del")):
        if op == "del":
            fo = by_line[line]
            del f.raw[line]
            plan.note(f, "%s at %d, %d removed" % (fo.kind, fo.xy[0], fo.xy[1]))
        else:
            f.raw[line + 1:line + 1] = [f.make(t) for t in text.split("\n")]


def follow_repaint(plan, campaign, painted):
    """A report (the web): a fort / watchtower in the regions section whose tile a repaint gives another region
    goes into that region's block (the game skips a line under the wrong region: 'does not match up to region
    name'); painted into the sea, it is said (the game skips it there too). painted {(x, y): region or the sea}."""
    from .regionedit import SEA
    from .textio import strip_comment
    mod = plan.mod
    path = mod.campaign_file(campaign, "descr_strat.txt")
    if not path or not painted:
        return
    f = plan.edit(path)
    moves = []
    for fo in Strat(f).forts:
        if fo.kind not in KINDS:
            continue
        new = painted.get(tuple(fo.xy))
        block = _block_region(f, fo.line)
        if new is None or block is None or new == block:
            continue
        if new == SEA:
            plan.warn(f, "the %s at %d, %d stands on sea now - the game skips it; move or remove it on the Map" % (
                fo.kind, fo.xy[0], fo.xy[1]))
            continue
        moves.append((fo, new))
    for fo, new in sorted(moves, key=lambda m: -m[0].line):
        text = f.text(fo.line)
        del f.raw[fo.line]
        n = len(f.raw)
        lines = [strip_comment(f.text(i)).split() for i in range(n)]
        keys = ("road_level", "farming_level", "famine_threat", "fort", "watchtower")
        start = Strat(f).diplomacy_start or 0
        at = None
        for i, t in enumerate(lines):
            if i >= start and t[:2] == ["region", new] and f.text(i)[:1] not in (" ", "\t"):
                at, j = i, i + 1
                while j < n and (not lines[j] or lines[j][0] in keys):
                    if lines[j]:
                        at = j
                    j += 1
                break
        if at is not None:
            f.raw[at + 1:at + 1] = [f.make(text.strip())]
        else:
            end = n - 1
            while end >= 0 and not f.text(end).strip():
                end -= 1
            f.raw[end + 1:end + 1] = [f.make(t) for t in ("", "region %s" % new, "road_level 0", "farming_level 0",
                                                           "famine_threat 0", text.strip())]
        plan.note(f, "%s at %d, %d: its land is %s now - its line moved into %s's block" % (
            fo.kind, fo.xy[0], fo.xy[1], new, new))


def _block_region(f, line):
    """The region whose block in the regions section (after the diplomacy) holds line, else None."""
    from .textio import strip_comment
    start = Strat(f).diplomacy_start
    if start is None or line < start:
        return None
    for i in range(line, start - 1, -1):
        t = strip_comment(f.text(i)).split()
        if t[:1] == ["region"] and len(t) > 1 and f.text(i)[:1] not in (" ", "\t"):
            return t[1]
    return None


def _region_at(mod, campaign, xy):
    img = mod.region_map(campaign)
    return {v["colour"]: k for k, v in mod.regions(campaign).items()}.get(img.get(*xy))


def town_problem(mod, campaign, xy, strat=None):
    """None, or why no fort / watchtower may be written for tile xy in the regions section: no region there, or
    its region has no town (the game: 'You are trying to place a fort or watchtower in this region, but it
    doesn't have a settlement')."""
    img = mod.region_map(campaign)
    by_colour = {v["colour"]: k for k, v in mod.regions(campaign).items()}
    region = by_colour.get(img.get(*xy))
    if not region:
        return "no region there"
    st = strat or Strat(mod.load(mod.campaign_file(campaign, "descr_strat.txt")))
    if st.settlement_of(region) is None:
        return "%s has no town, and the game takes forts and watchtowers only in regions with one" % region
    return None


def region_line(mod, campaign, f, kind, xy):
    """(after which line, text) for a new fort / watchtower the campaign has no line of: under its region's block
    in the regions section at the end of descr_strat.txt (the block made when missing)."""
    from .limits import game_kind
    from .textio import strip_comment
    st = Strat(f)
    why = town_problem(mod, campaign, xy, st)
    if why:
        raise ValueError("a new %s at %d, %d: %s" % (kind, xy[0], xy[1], why))
    img = mod.region_map(campaign)
    region = {v["colour"]: k for k, v in mod.regions(campaign).items()}[img.get(*xy)]
    town = st.settlement_of(region)
    text = "%s\t%d %d" % (kind, xy[0], xy[1])
    if kind == "fort" and game_kind(mod) == "medieval2":
        culture = mod.culture(town.owner) if town.owner and town.owner != "slave" else None
        culture = culture or next((c for c in (mod.culture(n) for n, _ in mod.factions()) if c), "southern_european")
        text += " wooden_fort culture %s" % culture
    n = len(f.raw)
    lines = [strip_comment(f.text(i)).split() for i in range(n)]
    keys = ("road_level", "farming_level", "famine_threat", "fort", "watchtower")
    start = st.diplomacy_start if st.diplomacy_start is not None else 0
    for i, t in enumerate(lines):
        # the regions section's own `region` lines start the line (a settlement block's are indented)
        if i >= start and t[:2] == ["region", region] and f.text(i)[:1] not in (" ", "\t"):
            last, j = i, i + 1
            while j < n and (not lines[j] or lines[j][0] in keys):
                if lines[j]:
                    last = j
                j += 1
            return last, text
    # a new block: before a closing `script` line (Medieval II), else at the end
    at = n - 1
    for i in range(n - 1, -1, -1):
        if lines[i][:1] == ["script"]:
            at = i - 1
            break
    while at >= 0 and not lines[at] and not f.text(at).strip():
        at -= 1
    return at, "\n".join(["", "region %s" % region, "road_level 0", "farming_level 0", "famine_threat 0", text])


def no_example(kind):
    return ("this campaign has no %s line to copy: the line the game wants differs by game and mod (vanilla Rome and "
            "Medieval II have none), so a new one is made only from one the campaign already has" % kind)


__all__ = ["KINDS", "LANDMARK", "landmark_types", "read", "problem", "example", "moved_line", "apply", "no_example",
           "region_line", "town_problem", "RE_FORT"]
