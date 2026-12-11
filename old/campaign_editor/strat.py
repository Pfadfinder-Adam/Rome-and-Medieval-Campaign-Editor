# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""descr_strat.txt: faction blocks, settlements, characters, diplomacy."""

import re

from .textio import strip_comment, tokens

RE_XY = re.compile(r"\bx\s+(-?\d+)\s*,\s*y\s+(-?\d+)")


def _head(line):
    t = tokens(line)
    return t[0] if t else ""


def _heads(lines):
    """_head of every line, in one pass (the index asked each line's first word over and over: a big mod's Check
    built it a thousand times)."""
    out = []
    add = out.append
    for line in lines:
        i = line.find(";")
        t = (line if i < 0 else line[:i]).replace(",", " ").split(None, 1)
        add(t[0] if t else "")
    return out


class Settlement:
    def __init__(self, start, end, region, owner):
        self.start, self.end = start, end          # line range [start, end)
        self.region = region
        self.owner = owner
        # the town's own garrison, no captain: 'garrisoned_army' + its 'unit' lines inside the block (both games'
        # engines read it - a tester's Medieval II map held 900 towns so; Rome: 'must add at least one unit to the
        # garrison army of %s'). garrison_at = the garrisoned_army line or None; garrison_units = its unit lines
        self.garrison_at, self.garrison_units, self.garrison, self.garrison_end = None, [], [], None
        self.garrison_entries = []          # the same units with their exp / armour / weapon (unit_entry)


def unit_of(line):
    """'unit   Town Militia   exp 0 armour 0 weapon_lvl 0' -> 'Town Militia'."""
    body = strip_comment(line).strip()[len("unit"):].strip()
    return re.split(r"\s+exp\s+\d+", body)[0].strip()


# A unit as the editor carries it in a garrison or an army: its type alone ('Town Militia'), or with the line's
# experience, armour and weapon when any is above 0 ('Town Militia|3|1|0') - so a change to an army keeps what each
# unit had (they were written back as 0 0 0) and the right click can set them. One place for the whole web.
SEP = "|"
RE_STATS = re.compile(r"\bexp\s+(\d+)(?:\s+armour\s+(\d+))?(?:\s+weapon_lvl\s+(\d+))?")
LIMITS = {"exp": 9, "armour": 3, "weapon": 3}


def unit_entry(line):
    """'unit  Town Militia  exp 3 armour 1 weapon_lvl 0' -> 'Town Militia|3|1|0' ('Town Militia' when all are 0)."""
    m = RE_STATS.search(strip_comment(line))
    stats = tuple(int(x or 0) for x in m.groups()) if m else (0, 0, 0)
    return with_stats(unit_of(line), *stats)


def entry_type(entry):
    return str(entry).split(SEP, 1)[0]


def entry_stats(entry):
    """(exp, armour, weapon) of an entry; 0 0 0 for a bare type."""
    parts = str(entry).split(SEP)[1:4]
    out = []
    for i in range(3):
        try:
            out.append(int(parts[i]))
        except (IndexError, ValueError):
            out.append(0)
    return tuple(out)


def with_stats(entry, exp=None, armour=None, weapon=None):
    """The entry with these numbers (None keeps its own), held within the game's ranges (exp 0-9, 0-3, 0-3)."""
    e, a, w = entry_stats(entry)
    e, a, w = [max(0, min(top, int(v if v is not None else old)))
               for v, old, top in ((exp, e, 9), (armour, a, 3), (weapon, w, 3))]
    t = entry_type(entry)
    return t if (e, a, w) == (0, 0, 0) else "%s%s%d%s%d%s%d" % (t, SEP, e, SEP, a, SEP, w)


def entry_label(entry):
    """'Town Militia (exp 3, armour 1)' - the words a list or a tip shows."""
    e, a, w = entry_stats(entry)
    bits = [("exp %d" % e) if e else "", ("armour %d" % a) if a else "", ("weapon %d" % w) if w else ""]
    bits = [b for b in bits if b]
    return entry_type(entry) + (" (%s)" % ", ".join(bits) if bits else "")


def unit_line(entry, lead="\t\t", gap="\t\t\t\t"):
    """The descr_strat line of an entry: 'unit<lead>Type<gap>exp E armour A weapon_lvl W'."""
    e, a, w = entry_stats(entry)
    return "unit%s%s%sexp %d armour %d weapon_lvl %d" % (lead, entry_type(entry), gap, e, a, w)


def garrison_lines(lines, start, end, heads=None):
    """(index of a settlement block's 'garrisoned_army' line, [indexes of the unit lines after it], the index after
    the last of them) or (None, [], None). A repeated 'garrisoned_army' line (a tester's map has one) belongs to it.
    heads: _heads(lines), when the caller has it."""
    if heads is None:
        heads = _heads(lines[start:end])
        off = start
    else:
        off = 0
    for k in range(start, end):
        if heads[k - off] == "garrisoned_army":
            units, j, last = [], k + 1, k
            while j < end:
                h = heads[j - off]
                if h and h not in ("unit", "garrisoned_army"):
                    break
                if h:
                    last = j
                    if h == "unit":
                        units.append(j)
                j += 1
            return k, units, last + 1
    return None, [], None


class Character:
    def __init__(self, start, end, line, owner):
        self.start, self.end = start, end
        self.line = line
        self.owner = owner
        m = RE_XY.search(line)
        self.xy = (int(m.group(1)), int(m.group(2))) if m else None
        body = strip_comment(line).strip()
        body = body[len("character"):].lstrip(", \t")
        parts = [p.strip() for p in body.split(",")]
        self.sub_faction = None
        if parts and parts[0].startswith("sub_faction"):
            self.sub_faction = parts[0].split()[1] if len(parts[0].split()) > 1 else None
            parts = parts[1:]
        self.name = parts[0] if parts else ""
        self.kind = parts[1] if len(parts) > 1 else ""
        self.role = next((p for p in parts[2:4] if p in ("leader", "heir")), None)

    @property
    def named(self):
        return self.kind == "named character"


# forts and watchtowers: 'fort 263 330 cerin_amroth_fort culture middle_eastern permanent name Cerin Amroth'
# (Medieval II; REX adds 'permanent' and 'name ...'), Rome also 'fort x, y'
# forts / watchtowers (both games) and Rome's wonders: `landmark pharos 178, 21` (the type between)
RE_FORT = re.compile(r"^\s*(fort|watchtower|landmark)\s+(?:([A-Za-z_]\w*)\s+)?(-?\d+)\s*,?\s*(-?\d+)(.*)$")
FORT_HEADS = ("fort", "watchtower", "landmark")      # the first word of every line RE_FORT can match


class Fort:
    def __init__(self, i, line, owner):
        m = RE_FORT.match(strip_comment(line))
        self.line, self.text, self.owner = i, line, owner
        self.kind = m.group(1)
        self.type = m.group(2) or ""                     # a landmark's type (descr_sm_landmarks.txt)
        self.xy = (int(m.group(3)), int(m.group(4)))
        rest = m.group(5).split()
        self.permanent = "permanent" in rest
        self.name = " ".join(rest[rest.index("name") + 1:]).strip('"') if "name" in rest else ""


# the lines that open the diplomacy section: Rome core_attitudes, Medieval II faction_standings
DIPLOMACY_HEADS = ("core_attitudes", "faction_standings", "faction_relationships")


class FactionBlock:
    def __init__(self, name, start, end, header):
        self.name, self.start, self.end, self.header = name, start, end, header
        self.settlements = []
        self.characters = []


class Strat:
    """An index over a loaded descr_strat.txt TextFile. Rebuild it after editing."""

    def superfaction(self, name):
        """The faction name's block names as its superfaction (Rome: the Roman houses' romans_senate), or None."""
        fb = self.faction(name)
        for i in range(fb.start + 1, fb.end) if fb else ():
            t = tokens(strip_comment(self.lines[i]))
            if t and t[0] in ("settlement", "character", "character_record", "relative", "army", "navy", "fleet"):
                break
            if len(t) > 1 and t[0] == "superfaction":
                return t[1]
        return None

    def __init__(self, f):
        self.f = f
        lines = f.texts()
        self.lines = lines
        heads = self._heads = _heads(lines)       # each line's first word, worked out once
        self.playable = self._list("playable")
        self.unlockable = self._list("unlockable")
        self.nonplayable = self._list("nonplayable")
        self.diplomacy_start = next((i for i, h in enumerate(heads) if h in DIPLOMACY_HEADS), len(lines))
        # the block of the last faction stops at the comment banner before the diplomacy section
        stop = self.diplomacy_start
        while stop > 0 and (lines[stop - 1].strip() == "" or lines[stop - 1].lstrip().startswith(";")):
            stop -= 1
        starts = [(i, tokens(lines[i])) for i, h in enumerate(heads[:self.diplomacy_start]) if h == "faction"]
        self.factions = []
        for n, (i, t) in enumerate(starts):
            end = starts[n + 1][0] if n + 1 < len(starts) else stop
            # a faction's banner comments belong to the next block
            e = end
            while e > i + 1 and (lines[e - 1].strip() == "" or lines[e - 1].lstrip().startswith(";")):
                e -= 1
            fb = FactionBlock(t[1], i, e, lines[i])
            self._scan_block(fb)
            self.factions.append(fb)
        # forts / watchtowers anywhere in the file: a faction's block, the top, or after the diplomacy (Barbarian
        # Invasion lists its 53 watchtowers under the regions there)
        owner_at = {}
        for fb in self.factions:
            for k in range(fb.start, fb.end):
                owner_at[k] = fb.name
        self.forts = [Fort(i, lines[i], owner_at.get(i)) for i, h in enumerate(heads)
                      if h in FORT_HEADS and RE_FORT.match(strip_comment(lines[i]))]

    def _list(self, key):
        heads = self._heads
        for i, h in enumerate(heads):
            if h == key:
                out = []
                j = i + 1
                while j < len(self.lines) and heads[j] != "end":
                    t = tokens(self.lines[j])
                    if t:
                        out.append((j, t[0]))
                    j += 1
                return {"start": i, "end": j, "items": out}
        return None

    def _scan_block(self, fb):
        lines, heads = self.lines, self._heads
        i = fb.start + 1
        marks = []
        while i < fb.end:
            h = heads[i]
            if h == "settlement":
                depth, j, seen = 0, i, False
                while j < fb.end:
                    s = strip_comment(lines[j])
                    depth += s.count("{") - s.count("}")
                    seen = seen or "{" in s
                    j += 1
                    if seen and depth == 0:
                        break
                region = None
                for k in range(i, j):
                    if heads[k] != "region":
                        continue
                    t = tokens(lines[k])
                    if len(t) >= 2:
                        region = t[1]
                        break
                st = Settlement(i, j, region, fb.name)
                st.garrison_at, st.garrison_units, st.garrison_end = garrison_lines(lines, i, j, heads)
                st.garrison = [unit_of(lines[k]) for k in st.garrison_units]
                st.garrison_entries = [unit_entry(lines[k]) for k in st.garrison_units]
                fb.settlements.append(st)
                i = j
                continue
            if h in ("character", "character_record", "relative", "fort", "watchtower"):
                marks.append((i, h))                    # a fort line ends the character before it
            i += 1
        for n, (i, h) in enumerate(marks):
            if h != "character":
                continue
            end = marks[n + 1][0] if n + 1 < len(marks) else fb.end
            # stop before settlements that follow, and leave trailing comments to the next one
            for s in fb.settlements:
                if i < s.start < end:
                    end = s.start
            while end > i + 1 and (lines[end - 1].strip() == "" or lines[end - 1].lstrip().startswith(";")):
                end -= 1
            fb.characters.append(Character(i, end, lines[i], fb.name))

    # ---- queries ----
    def faction(self, name):
        return next((fb for fb in self.factions if fb.name == name), None)

    def settlement_of(self, region):
        for fb in self.factions:
            for s in fb.settlements:
                if s.region == region:
                    return s
        return None

    def owners(self):
        """{region: owner} for every settlement in the file."""
        return {s.region: fb.name for fb in self.factions for s in fb.settlements}

    def taken_tiles(self):
        """Tiles someone stands on at the start: every character, fort and watchtower."""
        return {c.xy for fb in self.factions for c in fb.characters if c.xy} | {x.xy for x in self.forts}

    def characters_at(self, xy):
        return [c for fb in self.factions for c in fb.characters if c.xy == xy]

    def diplomacy_lines(self):
        """[(index, kind, a, value, b)] for core_attitudes / faction_standings / faction_relationships lines."""
        out = []
        for i in range(self.diplomacy_start, len(self.lines)):
            t = tokens(self.lines[i])
            if len(t) >= 4 and t[0] in ("core_attitudes", "faction_standings", "faction_relationships"):
                out.append((i, t[0], t[1], t[2], t[3:]))
        return out


# The faction block's header lines in the order the games read them, each read once at its place - a line out of
# that order is not read, and the block stops there. Medieval II (game/world.cpp, the faction block): ai_label,
# dead_until_resurrected, dead_until_emerged, re_emergent, undiscovered, denari, denari_kings_purse, name_faction.
# Rome (game_rtw/world.cpp): dead_until_resurrected, re_emergent, superfaction, ai_do_not_attack_faction, denari -
# superfaction comes AFTER the dead / re_emergent lines (vanilla has none of its houses start dead, so its files
# never show it). Out of order the game drops the faction's towns at the start ('Faction Destroyed' on turn 1 - the
# editor's own test mod) or stops reading the factions (Kingdoms' Americas: a name_faction line put before denari).
# One list serves both: neither game reads the other's own words.
HEADER_RANK = {"ai_label": 0, "dead_until_resurrected": 1, "dead_until_emerged": 2, "re_emergent": 3,
               "superfaction": 4, "undiscovered": 5, "ai_do_not_attack_faction": 6, "denari": 7,
               "denari_kings_purse": 8, "name_faction": 9}


def header_rank(text):
    t = tokens(strip_comment(text))
    return HEADER_RANK.get(t[0], 0) if t else 0


def ordered_header(lines):
    """The header lines (text, after the 'faction' line) in the games' order; lines of one rank keep theirs."""
    return [x for _, _, x in sorted((header_rank(x), i, x) for i, x in enumerate(lines))]


HEADER_STOP = ("settlement", "character", "character_record", "relative", "army", "navy", "fleet")


def headers_out_of_order(f):
    """[(faction, [line numbers of its header lines])] of the faction blocks of a descr_strat.txt (TextFile) whose
    header lines are not in the games' order (ordered_header puts them right)."""
    out = []
    for fb in Strat(f).factions:
        idx = []
        for i in range(fb.start + 1, fb.end):
            t = tokens(strip_comment(f.text(i)))
            if not t:
                continue
            if t[0] in HEADER_STOP or t[0].startswith("{"):
                break
            idx.append(i)
        ranks = [header_rank(f.text(i)) for i in idx]
        if ranks != sorted(ranks):
            out.append((fb.name, idx))
    return out


def characters_after_tree(s, mixed=False):
    """Factions whose block has a character line after its family tree - the game crashes on that. Rome reads the
    characters, then the character_record lines, then the relative lines; Medieval II (mixed=True) reads character
    and character_record lines in one loop, then the relative lines - CA's own Kingdoms Britannia campaign has
    characters after England's / Norway's records."""
    starts = (["relative"],) if mixed else (["character_record"], ["relative"])
    bad = []
    for fb in s.factions:
        tree = False
        for l in s.lines[fb.start:fb.end]:
            w = l.split(None, 1)[:1]
            if w in starts:
                tree = True
            elif tree and w == ["character"]:
                bad.append(fb.name)
                break
    return bad


def stray_units(s):
    """Unit lines no army holds, as 'faction: what is above it': a unit under an agent (no army line), before a
    character's army line or among the family tree lines. The game reads a faction block as characters (each army
    line with its units), then character_record and relative lines; at any other line it stops reading the factions
    without a word - every faction after it is lost, the rebels made empty by the game itself, and a playable one
    among them crashes the start ('Faction ... listed as present in header, but not supplied';
    Keapon_Laffin's mod)."""
    from .textio import tokens
    out = []
    for fb in s.factions:
        held = set()                                    # lines a town's garrison or an army holds
        for st in fb.settlements:
            held.update(range(st.start, st.end))
        for c in fb.characters:
            army = False
            for i in range(c.start, c.end):
                w = tokens(s.lines[i])[:1]
                if w == ["army"]:
                    army = True
                elif w == ["unit"] and army:
                    held.add(i)
        for i in range(fb.start, fb.end):
            if i in held or tokens(s.lines[i])[:1] != ["unit"]:
                continue
            above = next((c for c in reversed(fb.characters) if c.start < i), None)
            out.append((i, "%s: a unit line no army holds (line %d%s)" % (
                fb.name, i + 1, ", under %s" % above.name if above and above.end > i else "")))
    return out


def unlisted_factions(s):
    """Factions with a block in descr_strat but in none of the playable / unlockable / nonplayable lists at its top:
    every game stops there ('Faction %s not listed in playable/nonplayable header section.' - RomeTW.exe,
    medieval2.exe, REX, M2EX). [] when the file has no lists at all (nothing to judge by)."""
    lists = [x for x in (s.playable, s.unlockable, s.nonplayable) if x]
    if not lists:
        return []
    listed = {name.rstrip(",") for x in lists for _, name in x["items"]}
    return [fb.name for fb in s.factions if fb.name not in listed]


def playable_without_block(s):
    """Factions in the playable / unlockable lists at descr_strat's top with no faction block in the file: the start
    screen offers them and the game crashes as the campaign opens for one."""
    have = {fb.name for fb in s.factions}
    out = []
    for x in (s.playable, s.unlockable):
        for _, name in (x or {}).get("items", []):
            name = name.rstrip(",")
            if name and name not in have and name not in out:
                out.append(name)
    return out


def undiscovered_line(lines, fb):
    """The line number of 'undiscovered' in a faction's head (before its towns and characters), else None."""
    for i in range(fb.start + 1, fb.end):
        t = tokens(lines[i])
        if not t:
            continue
        if t[0] in BLOCK_ENDS:
            return None
        if t[0] == "undiscovered":
            return i
    return None


def undiscovered_playable(s):
    """Factions in the playable (or unlockable - unlocked ones count as playable) list whose head says 'undiscovered':
    Medieval II stops reading the factions there ('Playable faction <x> marked as undiscovred.') and every faction after it is lost - the tester: the Aztecs and the rebels' armies
    gone after the game's own editor saved aztecs into playable."""
    listed = {n.rstrip(",") for x in (s.playable, s.unlockable) if x for _, n in x["items"]}
    return [fb.name for fb in s.factions if fb.name in listed and undiscovered_line(s.lines, fb) is not None]


# the option lines the original exes read in a faction's head (before its towns and characters); any other line there
# is skipped SILENTLY (both exes' readers) - a misspelt word does nothing
FACTION_OPTIONS = {"rome": {"superfaction", "re_emergent", "dead_until_resurrected", "denari"},
                   "medieval2": {"ai_label", "undiscovered", "dead_until_resurrected", "re_emergent", "denari",
                                 "denari_kings_purse"}}
BLOCK_ENDS = {"settlement", "character", "character_record", "relative", "faction", "region"} | set(DIPLOMACY_HEADS)


def faction_option_words(lines, kind="rome"):
    """[(faction, word, line number)] of the lines in a faction's head the game does not know and skips without a
    word (a misspelt dead_until_resurrected, a Medieval II word in Rome...). kind: 'rome' / 'medieval2'."""
    known = FACTION_OPTIONS.get(kind, FACTION_OPTIONS["rome"])
    out, fac = [], None
    for n, l in enumerate(lines, 1):
        t = tokens(l)
        if not t:
            continue
        if t[0] == "faction" and len(t) > 1:
            fac = t[1].rstrip(",")
        elif t[0] in BLOCK_ENDS:
            fac = None
        elif fac is not None and t[0] not in known:
            out.append((fac, t[0], n))
    return out


# the original exes' walls for a character of descr_strat.txt (their Script Errors, read in RomeTW.exe / medieval2.exe):
# command / influence / management / subterfuge at most 10; Rome's age at most 120 (Medieval II's is a setting)
SKILL_MAX, ROME_AGE_MAX, TRAIT_LEVELS_MAX = 10, 120, 10


def character_wall_items(lines, kind="rome"):
    """[(line index, the game's error text, word, the most the original exes take)] for each character /
    character_record value over their walls."""
    out = []
    for i, l in enumerate(lines):
        t = tokens(l)
        if t[:1] not in (["character"], ["character_record"]):
            continue
        parts = [p.strip() for p in strip_comment(l).split(None, 1)[-1].split(",")]
        name = parts[0]
        for p in parts[1:]:
            w = p.split()
            if len(w) != 2 or not w[1].isdigit():
                continue
            if w[0] in ("command", "influence", "management", "subterfuge") and int(w[1]) > SKILL_MAX:
                out.append((i, "%s %s attribute(%s) is greater than the maximum permitted level(%d)" % (
                    name, w[0], w[1], SKILL_MAX), w[0], SKILL_MAX))
            elif w[0] == "age" and kind == "rome" and int(w[1]) > ROME_AGE_MAX:
                out.append((i, "%s age(%s) is greater than the maximum permitted age(%d)" % (name, w[1], ROME_AGE_MAX),
                            "age", ROME_AGE_MAX))
    return out


def character_walls(lines, kind="rome"):
    """The game's own error text for each character / character_record line over the original exes' walls."""
    return [w for _, w, _, _ in character_wall_items(lines, kind)]


def lower_character_walls(f, kind="rome"):
    """Each value of a TextFile's characters over the original exes' walls set to the most they take (a skill to 10,
    Rome's age to 120) - what the game itself goes on with under REX / M2EX (they log the Script Error and read the
    skill as 10). The rest of the line as it was. Returns the number changed."""
    n = 0
    for i, _, word, top in character_wall_items(f.texts(), kind):
        t = f.text(i)
        new = re.sub(r"(?<![A-Za-z0-9_])(%s\s+)(\d+)" % word,
                     lambda m: m.group(1) + (str(top) if int(m.group(2)) > top else m.group(2)), t, count=1)
        if new != t:
            f.set(i, new)
            n += 1
    return n


def trait_level_walls(lines):
    """[(trait, levels)] of export_descr_character_traits.txt's traits with more levels than the original exes take
    ('Too many levels for trait(%s). Max is %d.')."""
    out, cur, n = [], None, 0
    for l in list(lines) + ["Trait"]:
        t = tokens(l)
        if t[:1] == ["Trait"]:
            if cur is not None and n > TRAIT_LEVELS_MAX:
                out.append((cur, n))
            cur, n = (t[1] if len(t) > 1 else None), 0
        elif t[:1] == ["Level"]:
            n += 1
    return out


def settlement_order_problems(s):
    """[(region, faction, word)]: a town's line after its first building that is no building / garrisoned_army - the
    game stops ('Unexpected header %s, only buildings and garrisoned armies allowed after first building';
    RomeTW.exe, medieval2.exe, M2EX - not REX)."""
    out = []
    for fb in s.factions:
        for st in fb.settlements:
            depth, seen = 0, False
            for l in s.lines[st.start:st.end]:
                code = strip_comment(l)
                t = tokens(code)
                if depth == 1 and t and t[0] not in ("{", "}"):
                    if t[0] == "building":
                        seen = True
                    elif seen and t[0] != "garrisoned_army":
                        out.append((st.region, fb.name, t[0]))
                        break
                depth += code.count("{") - code.count("}")
    return out


def event_lines(lines):
    """Line numbers of `event` lines above the first faction block, where the games' readers meet them: 'Events
    are no longer supported in strat.txt, and must be added to events.txt' (RomeTW.exe, medieval2.exe, REX,
    M2EX)."""
    out = []
    for i, l in enumerate(lines):
        h = _head(l)
        if h == "faction":
            break
        if h == "event":
            out.append(i)
    return out


def empty_armies(s):
    """Armies with no unit under them, as 'name (faction)': a character's army line, or a town's own
    garrisoned_army. The game stops reading descr_strat there ('Must add at least one unit to an army') and every
    faction after it is lost (report R-20261013-C9ED42)."""
    from .textio import tokens
    out = []
    for fb in s.factions:
        for c in fb.characters:
            words = [tokens(l)[:1] for l in s.lines[c.start:c.end]]
            if ["army"] in words and ["unit"] not in words:
                out.append("%s (%s)" % (c.name or "a character", fb.name))
        for st in fb.settlements:
            if st.garrison_at is not None and not st.garrison:
                out.append("the garrison of %s (%s)" % (st.region, fb.name))
    return out


def shared_army_tiles(s):
    """{(x, y): [(name, faction), ...]} for tiles more than one army or fleet stands on. The games' readers (exe
    study): another faction's army there - the original exes stop ('trying to attach ... to the army of'), REX /
    M2EX place the second one standalone; the same faction's - joined, or 'Cannot attach 2 armies together' (stop)."""
    from .textio import tokens
    at = {}
    for fb in s.factions:
        for c in fb.characters:
            if c.xy and any(tokens(l)[:1] == ["army"] for l in s.lines[c.start:c.end]):
                at.setdefault(tuple(c.xy), []).append((c.name or "a character", fb.name))
    return {xy: names for xy, names in at.items() if len(names) > 1}


def faction_names(s, faction):
    """Every name a faction's block gives its characters and family records, as written
    (first name and surname) - the game wants each once per faction."""
    fb = s.faction(faction)
    out = []
    for l in (s.lines[fb.start:fb.end] if fb else []):
        body = strip_comment(l).strip()
        head = body.split(None, 1)[:1]
        if head not in (["character"], ["character_record"]):
            continue
        parts = [p.strip() for p in body[len(head[0]):].strip().split(",")]
        if parts and parts[0].startswith("sub_faction"):
            parts = parts[1:]
        if parts and parts[0]:
            out.append(parts[0])
    return out


def duplicate_names(s):
    """[(faction, name)] for a name used twice in one faction's block: the game skips the
    second one ("duplicated character name in this faction, skipping", REX)."""
    out = []
    for fb in s.factions:
        seen = set()
        for n in faction_names(s, fb.name):
            if n in seen and (fb.name, n) not in out:
                out.append((fb.name, n))
            seen.add(n)
    return out


def check_names(before, after):
    """Raise ValueError for a name a write would give twice to one faction (names already twice in the
    file before stay the mod's own business)."""
    old = set(duplicate_names(before)) if before is not None else set()
    new = [d for d in duplicate_names(after) if d not in old]
    if new:
        raise ValueError("two characters of %s would be called %s - the game skips the second one "
                         "(\"duplicated character name in this faction\"). Pick another name; nothing written."
                         % (new[0][0], new[0][1]))


def fix_names(plan, path, before):
    """A name the write would give twice to one faction: the later character takes a free first name of the
    faction's own list (descr_names.txt) - the game would skip it ('duplicated character name in this faction'),
    and refusing the whole write stopped a tester giving captains names (report R-20261018-DE4EAB). Said in the
    report; only when the list has no free name is it refused (check_names). Names twice in the file before stay."""
    f = plan.files[path]
    old = set(duplicate_names(before)) if before is not None else set()
    for _ in range(200):
        s = Strat(f)
        new = [d for d in duplicate_names(s) if d not in old]
        if not new:
            return
        fac, name = new[0]
        fb = s.faction(fac)
        used = {n.split()[0] for n in faction_names(s, fac) if n}
        free = [n for n in (plan.name_pool(fac).get("characters") or []) if n not in used]
        if not free:
            break
        at, on_tree = [], False                     # (line, its first word, its kind) of each one called so
        for i in range(fb.start, fb.end):
            body = strip_comment(f.text(i)).strip()
            head = body.split(None, 1)[:1]
            if head == ["relative"]:                # the family tree names him: he keeps the name
                on_tree = on_tree or name in [p.strip() for p in body[len("relative"):].split(",")]
                continue
            if head not in (["character"], ["character_record"]):
                continue
            parts = [p.strip() for p in body[len(head[0]):].strip().split(",")]
            if parts and parts[0].startswith("sub_faction"):
                parts = parts[1:]
            if not parts or parts[0] != name:
                continue
            at.append((i, head[0], parts[1] if len(parts) > 1 else ""))
        if len(at) < 2:
            break
        i = at[1][0]
        if on_tree:                                 # a captain joining with a child's name: the captain is renamed,
            i = next((x[0] for x in at if x[1] == "character" and x[2] != "named character"), i)  # not the child
        first = name.split()[0]
        new_name = free[0] + name[len(first):]
        f.set(i, re.sub(r"(\b%s\b)" % re.escape(name), new_name.replace("\\", r"\\"), f.text(i), count=1))
        plan.note(f, "%s: a second character called %s is called %s now (the game skips a name given twice in "
                     "one faction)" % (fac, name, new_name))
    check_names(before, Strat(f))


def medieval(lines):
    """Whether a descr_strat's character lines name the sex (Medieval II:
    'character Name, general, male, age 30, x 1, y 2'); Rome's do not
    ('character Name, general, age 30, , x 1, y 2')."""
    if hasattr(lines, "raw"):                       # a TextFile: read up to the first character only
        tf = lines
        lines = (tf.text(i) for i in range(len(tf.raw)))
    for l in lines:
        t = strip_comment(l)
        if t.lstrip().startswith("character") and not t.lstrip().startswith("character_record"):
            parts = [p.strip() for p in t.split(",")]
            return "male" in parts or "female" in parts
    return False


FEMALE_KINDS = ("princess", "witch")


def first_names(pool, kind):
    """The descr_names list a character of this kind takes its first name from:
    'women' for a princess or witch, 'characters' (the men's) for everyone else."""
    # a first name of two words (Medieval II's egyptian 'al Adil') cannot start a character line: the game
    # reads 'al' as the first name and 'Adil' as the surname - such names serve as surnames only
    return [n for n in (pool or {}).get("women" if kind in FEMALE_KINDS else "characters", []) if " " not in n.strip()]


def character_line(lines, name, kind, age, xy, role=None, female=None, sub_faction=None):
    """A character line in the file's own dialect (see medieval). kind: general,
    named character, spy, princess...; role: leader / heir or None; sub_faction: a rebel's
    ('character\tsub_faction britons, Brigomaglos, general, ...' - every rebel in vanilla has one)."""
    extra = ", %s" % role if role else ""
    sub = "sub_faction %s, " % sub_faction if sub_faction else ""
    if medieval(lines):
        sex = "female" if (female if female is not None else kind in FEMALE_KINDS) else "male"
        return "character\t%s%s, %s, %s%s, age %d, x %d, y %d" % (sub, name, kind, sex, extra, int(age), xy[0], xy[1])
    return "character\t%s%s, %s%s, age %d, , x %d, y %d" % (sub, name, kind, extra, int(age), xy[0], xy[1])


def rebel_look(s, xy, mod=None, campaign=None):
    """The sub_faction a new rebel character at xy takes: the nearest rebel's (vanilla picks them by the
    land around: greek_cities over the Aegean, britons in Britain), else the region's creator, else the
    first faction. A rebel's name comes from that faction's name list (all 91 vanilla rebels, Rome and
    Medieval II), not from the slave list."""
    fb = s.faction("slave")
    near = [(abs(c.xy[0] - xy[0]) + abs(c.xy[1] - xy[1]), c.sub_faction) for c in (fb.characters if fb else [])
            if c.xy and c.sub_faction]
    if near:
        return min(near)[1]
    if mod is not None and campaign:
        img = mod.region_map(campaign)
        regions = mod.regions(campaign)
        colour = img.get(*xy) if 0 <= xy[0] < img.width and 0 <= xy[1] < img.height else None
        region = next((r for r, v in regions.items() if v.get("colour") == colour), None) or next(
            (r for r, t in mod.city_tiles(campaign).items() if t == tuple(xy)), None)
        creator = (regions.get(region) or {}).get("creator")
        if creator and creator != "slave":
            return creator
    return next((x.name for x in s.factions if x.name != "slave"), None)


def village_block(region, faction):
    """A settlement block for a region descr_strat leaves out. The game makes
    such a region a rebel village with no buildings; taking it means writing
    that village into the new owner's block."""
    return ["settlement", "{", "\tlevel village", "\tregion %s" % region, "",
            "\tyear_founded 0", "\tpopulation 400", "\tplan_set default_set",
            "\tfaction_creator %s" % faction, "}"]


# descr_strat.txt: "faction <name>, <economy> <military>" - the words the game knows (it reads "craftsman", writes "craftsmen")
AI_ECONOMY = ("balanced", "bureaucrat", "comfortable", "craftsman", "fortified", "religious", "sailor", "trader")
AI_MILITARY = ("caesar", "genghis", "henry", "mao", "napoleon", "smith", "stalin")
AI_CHOICES = ["%s %s" % (e, m) for e in AI_ECONOMY for m in AI_MILITARY]
# Medieval II's exe knows 15 more military personalities (Rome's
# game_rtw has only the 7 above)
AI_MILITARY_M2 = AI_MILITARY + ("alfonso", "arslan", "doge", "guy", "heinrich", "knud", "richard", "robert",
                                "roger", "saladin", "subotai", "tahar", "tzar", "vlad", "wyvadslaw")


def ai_choices(kind):
    """Every 'economy military' pair the game reads for this game ('rome' / 'medieval2')."""
    mil = AI_MILITARY_M2 if kind == "medieval2" else AI_MILITARY
    return ["%s %s" % (e, m) for e in AI_ECONOMY for m in mil]
