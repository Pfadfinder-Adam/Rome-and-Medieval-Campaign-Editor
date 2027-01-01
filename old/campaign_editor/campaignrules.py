# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Campaign rules: the settings files of both games shown as plain values with an explanation, changed in place.

Medieval II: descr_campaign_db.xml (agents, ages, revolts, crusades...), descr_settlement_mechanics.xml (how towns
grow, riot and pay), descr_diplomacy.xml (what offers cost), descr_recruitment.xml. Rome under REX:
descr_settlement_mechanics.xml (population per settlement level, the same factors). REX / M2EX:
descr_unit_sizes.txt (the Unit size choices), and the engines' own settings descr_ex.txt (ages, bribery, hordes,
camera, max_factions...) and descr_caps_ex.txt (feature switches: recruitment slots, sprite format, conversion...) -
each value explained by the comment the engine writes above it in the file.

The files are read line by line, not by an XML parser: M2EX's own descr_campaign_db.xml has values without quotes
(bool=false) that a parser refuses, and a write changes only the value's characters - the rest stays byte for byte."""

import os
import re

from .moddata import _ci
from .textio import TextFile, strip_comment

FILES = (
    ("descr_campaign_db.xml", "Campaign rules"),
    ("descr_settlement_mechanics.xml", "Towns: growth, order, income"),
    ("descr_diplomacy.xml", "Diplomacy offers"),
    ("descr_recruitment.xml", "Recruitment"),
    ("descr_unit_sizes.txt", "Unit sizes"),
    ("descr_ex.txt", "Engine settings (REX / M2EX)"),
    ("descr_caps_ex.txt", "Engine features (REX / M2EX)"),
)
TYPE_WORDS = ("uint", "int", "float", "bool", "string")
PLAIN_ATTRS = TYPE_WORDS + ("value", "flag", "modifier")

# the tag's inside as quoted texts or single other characters (no two ways to match the same text - linear time;
# the attributes are then read from it by RE_ATTR)
RE_TAG = re.compile(r"<(/?)([A-Za-z_][\w.-]*)((?:\"[^\"]*\"|'[^']*'|[^<>\"'])*?)(/?)>")
RE_ATTR = re.compile(r"([\w.-]+)\s*=\s*(\"([^\"]*)\"|'([^']*)'|([^\s/>]+))")


class Rule:
    """One value of a settings file: where it sits (section, key), its text, its type and its place in the line."""

    def __init__(self, path, section, key, attr, value, kind, line, start, end, note=None):
        self.path, self.section, self.key, self.attr = path, section, key, attr
        self.value, self.kind, self.line, self.start, self.end = value, kind, line, start, end
        self.note = note                # the file's own explanation (the comment above an engine setting)
        self.off = None                 # an engine setting switched off by a ';': where the ';' ends

    @property
    def ident(self):
        return (self.section, self.key)

    def __repr__(self):
        return "Rule(%s / %s = %s)" % (self.section, self.key, self.value)


def _kind(attr, value):
    if attr in TYPE_WORDS:
        return attr
    if attr == "flag" or value.lower() in ("true", "false"):
        return "bool"
    if re.fullmatch(r"-?\d+", value):
        return "int"
    if re.fullmatch(r"-?\d*\.\d+|-?\d+\.\d*", value):
        return "float"
    return "string"


def _blank_comments(lines):
    """The lines with every <!-- ... --> turned into spaces (offsets kept), comments running over lines too."""
    out, inside = [], False
    for text in lines:
        chars, i = list(text), 0
        while i < len(text):
            if inside:
                j = text.find("-->", i)
                end = len(text) if j < 0 else j + 3
                for k in range(i, end):
                    chars[k] = " "
                inside = j < 0
                i = end
            else:
                j = text.find("<!--", i)
                if j < 0:
                    break
                inside, i = True, j
        out.append("".join(chars))
    return out


def read_xml(path, f):
    """[Rule] of one of the XML settings files (a loaded TextFile)."""
    rules, stack = [], []
    for i, text in enumerate(_blank_comments(f.texts())):
        for m in RE_TAG.finditer(text):
            closing, tag, attrs, selfclose = m.group(1), m.group(2), m.group(3), m.group(4)
            if closing:
                while stack and stack.pop()[0] != tag:
                    pass
                continue
            found = []
            for a in RE_ATTR.finditer(attrs):
                gi = 3 if a.group(3) is not None else 4 if a.group(4) is not None else 5
                start = m.start(3) + a.start(gi)
                found.append((a.group(1), a.group(gi), start, start + len(a.group(gi))))
            name = next((v for k, v, _, _ in found if k == "name"), None)
            where = [n for _, n in stack if n != "root"]
            for attr, value, s, e in found:
                if attr == "name":
                    continue
                if attr in TYPE_WORDS + ("value", "flag") or (attr == "modifier" and not name):
                    section, key = where + ([name] if name else []), tag
                elif name:
                    section, key = where + [name], attr
                else:
                    section, key = where, "%s %s" % (tag, attr)
                rules.append(Rule(path, " / ".join(section) or "settings", key, attr, value, _kind(attr, value), i, s, e))
            if not selfclose and tag not in ("?xml",):
                stack.append((tag, name or tag))
    # blocks without a name that repeat (descr_diplomacy's text entries): numbered, so each value is its own
    seen = {}
    for r in rules:
        n = seen[r.ident] = seen.get(r.ident, 0) + 1
        if n > 1:
            r.section = "%s %d" % (r.section, n)
    for r in rules:
        if seen.get((r.section, r.key), 0) > 1 and not r.section[-1].isdigit():
            r.section += " 1"
    return rules


# Rome with REX: the unit size choice stands on the options' Controls page, not Video as in the plain game (a tester
# found it there - an older test with changed numbers took it for gone, looking in Video)
UNIT_SIZE_NOTE = ("How many men a unit has at this choice of the game's options (1.0 = as in export_descr_unit). With "
                  "REX the Unit size choice is on the options' Controls page (the plain game has it under Video).")


def read_unit_sizes(path, f):
    """[Rule] of descr_unit_sizes.txt: 'unit_size <text key> <multiplier>' - the multiplier is the value."""
    rules = []
    for i, text in enumerate(f.texts()):
        code = text.split(";", 1)[0]
        m = re.match(r"(\s*unit_size\s+(\S+)\s+)(\S+)", code)
        if m:
            rules.append(Rule(path, "unit sizes (battle options)", m.group(2), "multiplier", m.group(3), "float", i,
                              m.start(3), m.end(3), UNIT_SIZE_NOTE))
    return rules


OFF_NOTE = ("Switched off (a ';' before it in the file): the engine's default holds, not this value. A change "
            "switches it on with the new value.")


def read_ex(path, f):
    """[Rule] of an engine settings file (descr_ex.txt / descr_caps_ex.txt of REX or M2EX): 'key value' lines; the
    section is the last ';;;; / ; Heading / ;;;;' banner, the explanation the comment lines right above the key.
    A setting switched off by a ';' right before its key (';key value' - the editor's copies, the game's own
    ';unit_group_mode vanilla') is offered too, marked off: the engine's default holds until a change switches it on."""
    rules, section, note, head = [], "switches" if "caps" in os.path.basename(path).lower() else "general", [], None    # head: None, 'open' (after a banner), 'in'
    for i, text in enumerate(f.texts()):
        s = text.strip()
        if not s:
            note = []
            continue
        off = re.match(r"\s*;(?=[A-Za-z_][\w.]*\s+[^\s;])", text)
        if s.startswith(";") and not off:
            body = s.lstrip(";").strip()
            if not body:
                if re.fullmatch(r";{3,}", s):     # a ';;;;' banner line: opens or closes a heading
                    head = "open" if head is None else None
                    note = []
                continue                          # a bare ';' keeps the comment going
            if head == "open":                 # the heading's first line names the section
                section, head = body.replace(" / ", " and "), "in"     # ' / ' is the tool's level mark
            elif head is None:
                note.append(body)
            continue
        head = None
        m = re.match(r"\s*;?([A-Za-z_][\w.]*)(\s+)([^;]*?)\s*(;.*)?$", text)
        if not m or not m.group(3):
            note = []
            continue
        value = m.group(3)
        start = m.start(3)
        kind = _kind("", value) if " " not in value and "\t" not in value else "words"
        if off:
            note = note + [OFF_NOTE]
        rule = Rule(path, section, m.group(1), "value", value, kind, i, start, start + len(value),
                    "\n".join(note) or None)
        rule.off = off.end() if off else None       # where its ';' ends
        rules.append(rule)
        note = []
    return rules


# descr_strat.txt's top: the campaign's dates and switches (both games; the exes know every one of these words)
STRAT_SECTION = "campaign start"
STRAT_FLAGS = (
    ("night_battles_enabled", "battles may be fought at night"),
    ("show_date_as_turns", "the campaign shows the turn instead of the year (Medieval II)"),
    ("marian_reforms_disabled", "the Marian reforms never happen (Rome; Medieval II's file carries it too)"),
    ("marian_reforms_activated", "the Marian reforms have already happened at the start (Rome)"),
    ("rebelling_characters_active", "generals of low loyalty may rebel"),
    ("gladiator_uprising_disabled", "no gladiator uprisings (Rome)"),
)
STRAT_KEYS = {
    "start_date": "the year and season the campaign starts (a minus = BC)",
    "end_date": "the year and season the long campaign ends",
    "timescale": "years one turn takes (Medieval II and REX; Rome's own turn is half a year)",
    "brigand_spawn_value": "how seldom brigands appear on land (bigger = fewer)",
    "pirate_spawn_value": "how seldom pirates appear at sea (bigger = fewer)",
    "random_persona_weights": "odds a faction's leader is loyal / steadfast / neutral / opportunist / treacherous "
                              "(REX / M2EX)",
}
# the order the top's lines come in (Medieval II's vanilla file holds them all in it; RomeTW / REX read the same
# words in the same order - a switch after the spawn values stopped Rome's campaign from loading)
STRAT_ORDER = ["start_date", "end_date", "timescale", "marian_reforms_disabled", "marian_reforms_activated",
               "rebelling_characters_active", "gladiator_uprising_disabled", "night_battles_enabled",
               "show_date_as_turns", "brigand_spawn_value", "pirate_spawn_value"]
STRAT_END = re.compile(r"^\s*(resource|faction|settlement|landmark|region|core_attitudes|faction_relationships)\b")


def read_strat(path, f, medieval2=True):
    """[Rule] of descr_strat.txt's top (until the resources): 'key value' lines (start_date, end_date, timescale,
    spawn values...) and the switch lines (night_battles_enabled ...) as on / off - a missing switch is offered as
    off (line None) and written in when turned on."""
    rules, in_list, have = [], False, set()
    for i, text in enumerate(f.texts()):
        code = text.split(";", 1)[0]
        if STRAT_END.match(code):
            break
        t = code.split()
        if not t:
            continue
        if t[0] in ("playable", "unlockable", "nonplayable"):
            in_list = True
            continue
        if in_list:
            in_list = t[0] != "end"
            continue
        if t[0] == "campaign":
            continue
        if len(t) == 1:
            m = re.search(re.escape(t[0]), text)
            rules.append(Rule(path, STRAT_SECTION, t[0], "switch", "on", "flag", i, m.start(), m.end()))
            have.add(t[0])
            continue
        m = re.match(r"(\s*\S+\s+)([^;]*?)\s*(;.*)?$", text)
        value = m.group(2)
        kind = "date" if t[0] in ("start_date", "end_date") else (
            _kind("", value) if len(t) == 2 else "words")
        rules.append(Rule(path, STRAT_SECTION, t[0], "value", value, kind, i, m.start(2), m.start(2) + len(value)))
    for key, _ in STRAT_FLAGS:
        if key not in have and (medieval2 or key != "show_date_as_turns"):     # RomeTW / REX do not know it
            rules.append(Rule(path, STRAT_SECTION, key, "switch", "off", "flag", None, 0, 0))
    return rules


def strat_order_problems(f):
    """[why] for the top of a loaded descr_strat.txt: a known word after one the engines read later (the game stops
    there: 'Script Error in descr_strat.txt, at line N')."""
    out, seen = [], []
    for i, text in enumerate(f.texts()):
        code = text.split(";", 1)[0]
        if STRAT_END.match(code):
            break
        word = code.split()[:1]
        if word and word[0] in STRAT_ORDER:
            later = [w for w in seen if STRAT_ORDER.index(w) > STRAT_ORDER.index(word[0])]
            if later:
                out.append("descr_strat.txt line %d: %s comes after %s - the game reads the top in a fixed order and "
                           "stops there (the campaign does not load); Campaign rules > The campaign writes it in its "
                           "place" % (i + 1, word[0], later[-1]))
            seen.append(word[0])
    return out


def _apply_strat(f, changes):
    """Switches turned off lose their line, turned on get one after the last line of the top; values in place."""
    for rule, new in changes.items():
        if rule.kind != "flag":
            text = f.text(rule.line)
            if text[rule.start:rule.end] != rule.value:
                raise ValueError("descr_strat.txt changed on disk since it was read - load again")
            f.set(rule.line, text[:rule.start] + new.strip() + text[rule.end:])
    for rule, new in sorted(changes.items(), key=lambda x: -(x[0].line or -1)):
        if rule.kind == "flag" and new == "off" and rule.line is not None:
            f.delete(rule.line, rule.line + 1)
    on = [r.key for r, new in changes.items() if r.kind == "flag" and new == "on" and r.line is None]
    for key in sorted(on, key=STRAT_ORDER.index):
        # in its place: both engines read the top in a fixed order and stop on a word out of it ('Script Error in
        # descr_strat.txt, at line 47' - rebelling_characters_active written after pirate_spawn_value, Rome + REX)
        at, last = None, 0
        for i, text in enumerate(f.texts()):
            code = text.split(";", 1)[0]
            if STRAT_END.match(code):
                break
            word = code.split()[:1]
            if not word:
                continue
            last = i
            if at is None and word[0] in STRAT_ORDER and STRAT_ORDER.index(word[0]) > STRAT_ORDER.index(key):
                at = i
        f.insert(at if at is not None else last + 1, [key])


def read(path, f=None, medieval2=True):
    f = f or TextFile.load(path)
    low = os.path.basename(path).lower()
    if low == "descr_strat.txt":
        return read_strat(path, f, medieval2)
    if low in ("descr_ex.txt", "descr_caps_ex.txt"):
        return read_ex(path, f)
    return read_unit_sizes(path, f) if low.endswith(".txt") else read_xml(path, f)


def game_data(mod):
    try:
        from .newmod import game_of
        d = os.path.join(game_of(mod.data), "data")
        return d if os.path.isdir(d) and os.path.normcase(os.path.abspath(d)) != \
            os.path.normcase(os.path.abspath(mod.data)) else None
    except Exception:
        return None


def files(mod, campaign=None):
    """[(file name, title, the mod's path or None, the game's path or None)] of the settings files there are; with a
    campaign also its descr_strat.txt (the top: dates, turns, switches)."""
    game = game_data(mod)
    out = []
    if campaign:
        own = _ci(mod.campaign_dir(campaign), "descr_strat.txt") if os.path.isdir(mod.campaign_dir(campaign)) else None
        gdir = os.path.join(game, "world", "maps", "campaign", campaign) if game else None
        base = _ci(gdir, "descr_strat.txt") if gdir and os.path.isdir(gdir) else None
        if own or base:
            out.append(("descr_strat.txt", "The campaign %s" % campaign, own, base))
    for name, title in FILES:
        own = _ci(mod.data, name)                       # the mod's own copy; the game's is 'base' beside it
        base = _ci(game, name) if game else None
        if own or base:
            if not own and name.lower().endswith("_ex.txt"):    # the engines read these from the mod alone
                title += " - this mod has none, so the engine's defaults hold; a change puts a copy in the mod"
            out.append((name, title, own, base))
    return out


# Rules a change of which broke the game in a test: shown greyed out in Campaign rules and kept as they are for now
# (key -> what happened, in plain words). Taken off the list once the cause is found and guarded.
BLOCKED = {}
# Rules a change of which did something the modder should know before (FREEDOM FIRST: no crash, so
# not greyed out - said in the field's tip)
CAREFUL = {
    "default_recruitment_slots": "Careful with 0: lowered to 0 in a test, no town could recruit any more (the "
                                 "recruitment queue stood still with a red 0) - Rome with REX, Barbarian Invasion.",
}


def blocked(rule):
    """What happened when this rule was changed in a test (then it is greyed out and kept as it is), or None."""
    return BLOCKED.get(rule.key)


def careful(rule):
    """What the modder should know before changing this rule (shown, the field stays free), or None."""
    return CAREFUL.get(rule.key)


# the settlement levels Medieval II reads in descr_campaign_db.xml (settlement_level_from_string, compared with its
# letters as written): the castles' first is the game's own spelling 'moot_and_bailey' - EDB's motte_and_bailey stops
# the game at its start ('Unknown settlement level : motte_and_bailey')
CITY_LEVELS = ("village", "town", "large_town", "city", "large_city", "huge_city")
CASTLE_LEVELS = ("moot_and_bailey", "wooden_castle", "castle", "fortress", "citadel")


def level_problem(rule, text):
    """None, or why text is no settlement level the game reads - for the rules that name one (..._city_level,
    ..._castle_level)."""
    if not rule.key.endswith(("_city_level", "_castle_level")) or not text.strip():
        return None
    t = text.strip()
    if t in CITY_LEVELS + CASTLE_LEVELS:
        return None
    hint = " ('moot_and_bailey' - the game's own spelling)" if t.lower() in ("motte_and_bailey", "moat_and_bailey") else ""
    return "no settlement level the game knows%s: one of %s" % (hint, ", ".join(CITY_LEVELS + CASTLE_LEVELS))


def check(rule, text):
    """None, or why the text cannot be this value."""
    t = text.strip()
    if not t:
        return "empty"
    lv = level_problem(rule, t)
    if lv:
        return lv
    if blocked(rule) and t != rule.value:
        return "kept as it is for now - changing it broke the game in a test"
    if rule.kind == "uint":
        return None if re.fullmatch(r"\d+", t) else "a whole number, 0 or more"
    if rule.kind == "int":
        return None if re.fullmatch(r"-?\d+", t) else "a whole number"
    if rule.kind == "float":
        return None if re.fullmatch(r"-?\d+(\.\d*)?|-?\.\d+", t) else "a number (like 1.5)"
    if rule.kind == "bool":
        return None if t in ("true", "false") else "true or false"
    if rule.kind == "flag":
        return None if t in ("on", "off") else "on or off"
    if rule.kind == "date":
        return None if re.fullmatch(r"-?\d+( summer| winter)?", " ".join(t.split())) else \
            "a year (a minus = BC) and summer or winter, like '1080 summer'"
    if rule.kind == "words":
        return None if not re.search(r"[\"'<>;]", t) else "words or numbers, no quotes or ';'"
    return None if not re.search(r"[\"'<>\s]", t) else "one word, no quotes"


def _manhood_fits(mod, manhood):
    """A lower age of manhood must not turn a living man off the map (a character_record) of the campaigns into one
    the game refuses - said in plain words, nothing written."""
    from .family import records_too_old
    for campaign in mod.campaigns():
        p = mod.campaign_file(campaign, "descr_strat.txt")
        if not p or not os.path.exists(p):
            continue
        old = records_too_old(mod.load(p).texts(), manhood)
        if old:
            raise ValueError("age of manhood %d: %s %s off the map (character_record) at %d - the game stops on a "
                             "living man off the map of that age or older. Keep it at %d or more, or make them "
                             "younger first (Family tree)" % (
                                 manhood, ", ".join(n for n, _ in old[:4]), "is" if len(old) == 1 else "are",
                                 max(a for _, a in old), max(a for _, a in old) + 1))


def apply(plan, name, changes, own, base):
    """Write {Rule: new text} of one file: the mod's own file edited in place; a mod without it gets the game's
    file with the changes (the game reads the mod's one first)."""
    target = own or os.path.join(plan.mod.data, name)
    if own:
        f = plan.edit(own)
    else:
        f = TextFile.load(base)
    if name.lower() == "descr_strat.txt":
        for rule, new in changes.items():
            why = check(rule, new)
            if why:
                raise ValueError("%s / %s: '%s' - must be %s" % (rule.section, rule.key, new, why))
        if not own:
            # a mod that holds only its changes (New mod folder on the plain game) reads the game's descr_strat.txt:
            # the change is written as the mod's own copy of it, as every other edit of the campaign does
            if not base or plan.mod.own(base) == base:
                raise ValueError("the campaign's descr_strat.txt is not in the mod")
            f = plan.edit(base)
        _apply_strat(f, {r: " ".join(n.split()) for r, n in changes.items()})
        for rule, new in changes.items():
            plan.note(f, "%s / %s: %s -> %s" % (rule.section, rule.key, rule.value, new.strip()))
        return
    for rule, new in sorted(changes.items(), key=lambda x: (x[0].line, -x[0].start)):
        why = check(rule, new)
        if why:
            raise ValueError("%s / %s: '%s' - must be %s" % (rule.section, rule.key, new, why))
        if rule.key == "age_of_manhood":
            _manhood_fits(plan.mod, int(new.strip()))
        text = f.text(rule.line)
        if text[rule.start:rule.end] != rule.value:
            raise ValueError("%s changed on disk since it was read - load again" % name)
        text = text[:rule.start] + new.strip() + text[rule.end:]
        if getattr(rule, "off", None):              # switched on: its ';' goes
            text = text[:rule.off - 1] + text[rule.off:]
        f.set(rule.line, text)
        plan.note(f if own else None, "%s / %s: %s -> %s" % (rule.section, rule.key, rule.value, new.strip()))
    if not own:
        from .gamefix import ENGINE_SETTINGS
        if name.lower() in ENGINE_SETTINGS:         # a report: the game's other values would change the mod
            changed = {rule.line for rule in changes}
            for i in range(len(f)):
                if i not in changed and strip_comment(f.text(i)).strip():
                    f.set(i, ";" + f.text(i))
            plan.binary(target, f.dump())
            plan.note(None, "%s: the mod had none - the game's copy is put in the mod with these changes on and "
                            "every other setting switched off (';' before it: the engine's defaults, as before)"
                      % name)
            return
        plan.binary(target, f.dump())
        plan.note(None, "%s: the mod had none - the game's copy with these changes is put in the mod" % name)


# ---------------------------------------------------------------------------
# Plain words
# ---------------------------------------------------------------------------
SECTIONS = {
    STRAT_SECTION: "the top of the campaign's descr_strat.txt: when it starts and ends, how long a turn is, switches",
    "settings": "the file's settings",
    "demeanours": "how a faction's mood (its attitude) moves its answers to offers",
    "recruitment":"how many units a town trains at once and how recruit pools refill and drain",
    "religion": "witches, heretics, inquisitors and priests: how many, how fast they convert",
    "bribery": "the chance to bribe an army or a town",
    "family_tree": "ages: coming of age, marriage, children, old age, death",
    "diplomacy": "diplomats: how many items one offer may hold",
    "ransom": "captives after a battle: release or ransom chances",
    "autoresolve": "battles fought by the computer: captives, lopsided battles, sea battles",
    "settlement": "sacking, exterminating, unrest from religion, which towns need siege gear",
    "revolt": "when generals and towns rise up",
    "hordes": "where a horde (a faction without towns) goes",
    "merchants": "merchants' income",
    "agents": "chances of assassins, inquisitors, priests and merchants' takeovers",
    "crusades": "crusades and jihads: when, how far, when they disband",
    "display": "what the campaign map shows",
    "missions": "the council's missions",
    "characters": "characters on the map",
    "population_levels": "the people a settlement needs to grow to the next level (Rome under REX)",
    "factor_modifiers": "each line of the town's scrolls (growth, public order, income): x its weight, min, max",
    "diplomacy_text_fields": "where the diplomacy screen switches words (how friendly, how rich...): each word up to "
                             "its threshold",
    "item_modifiers": "each offer a diplomat can make: its price and how it moves standing",
    "unit sizes (battle options)": "the Unit size choices in the options (with REX on the Controls page): soldiers "
                                   "of a unit x this number",
}

KEYS = {
    "recruitment_slots": "units a town trains at the same time",
    "retraining_slots": "units a town retrains at the same time",
    "max_agents_per_turn": "agents a town may recruit a turn",
    "percentage_pool_reduction_lost": "recruit pool lost (%) when the town is lost",
    "percentage_pool_reduction_occupy": "recruit pool lost (%) when the town is occupied",
    "percentage_pool_reduction_sack": "recruit pool lost (%) when the town is sacked",
    "percentage_pool_reduction_exterminate": "recruit pool lost (%) when the town is exterminated",
    "max_age": "oldest age a character normally reaches",
    "max_age_before_death": "no one lives past this",
    "max_age_for_marriage_for_male": "a man marries up to this age",
    "max_age_for_marriage_for_female": "a woman marries up to this age",
    "max_age_of_child": "a child is shown as a child up to this age",
    "old_age": "a character counts as old from this age",
    "age_of_manhood": "a son comes of age (joins the family on the map) at this age",
    "age_of_manhood_close": "a son is shown as about to come of age from this age",
    "daughters_age_of_consent": "a daughter can marry from this age",
    "daughters_retirement_age": "a daughter stops being offered in marriage at this age",
    "age_difference_min": "a wife at most this many years older (negative = older)",
    "age_difference_max": "a wife at most this many years younger",
    "parent_to_child_min_age_diff": "a parent is at least this much older than the child",
    "min_adoption_age": "adopted sons are at least this old",
    "max_adoption_age": "adopted sons are at most this old",
    "max_age_for_conception": "a couple has children up to this age",
    "max_number_of_children": "children a couple may have",
    "max_diplomacy_items": "items one diplomatic offer may hold",
    "enemies_reject_gifts": "factions at war refuse gifts",
    "sack_money_modifier": "money from sacking a town (x)",
    "exterminate_money_modifier": "money from exterminating a town (x)",
    "siege_gear_required_for_city_level": "cities of this level and above need siege gear to attack",
    "siege_gear_required_for_castle_level": "castles of this level and above need siege gear to attack",
    "no_towers_only_for_city_level": "cities up to this level have no shooting towers",
    "no_towers_only_for_castle_level": "castles up to this level have no shooting towers",
    "min_turn_keep_rebel_garrison": "rebel towns keep their garrison until this turn",
    "heresy_unrest_modifier": "unrest from heresy",
    "religion_unrest_modifier": "unrest from another religion",
    "max_revolt_chance": "the highest chance (%) a general revolts",
    "min_revolt_chance": "the lowest chance (%) a general revolts",
    "crusade_called_start_turn": "the first turn a crusade can be called",
    "jihad_called_start_turn": "the first turn a jihad can be called",
    "required_jihad_piety": "an imam needs this piety to call a jihad",
    "movement_points_modifier": "crusading armies move this much farther (x)",
    "assassinate_base_chance": "an assassin's base chance (%)",
    "assassinate_chance_min": "an assassination is at least this likely (%)",
    "assassinate_chance_max": "an assassination is at most this likely (%)",
    "denounce_chance_min": "a denouncement is at least this likely (%)",
    "denounce_chance_max": "a denouncement is at most this likely (%)",
    "acquisition_base_chance": "a merchant's base chance to take over another (%)",
    "base_character_chance": "base chance to bribe an army (0..1)",
    "base_settlement_chance": "base chance to bribe a town (0..1)",
    "max_witches": "witches on the whole map at most",
    "max_heretics": "heretics on the whole map at most",
    "max_inquisitors": "inquisitors on the whole map at most",
    "inquisitor_turn_start": "the first turn inquisitors appear",
    "min_capture_percent": "at least this share (%) of the losers is captured",
    "max_capture_percent": "at most this share (%) of the losers is captured",
    "base_income_modifier": "merchants' income (x)",
    "agents_can_hide": "agents can hide like armies",
    "revolt_additional_armies": "a revolt raises extra armies",
    "base": "people a town starts with on reaching this level",
    "upgrade": "people needed to grow to the next level",
    "min": "fewest people the level holds",
    "max": "most people the level holds (overcrowding past this)",
    "modifier": "weight of this line (1.0 = as the game has it)",
    "upper_threshold": "the word is used up to this value",
    "pip_modifier": "weight of this line (1.0 = as the game has it)",
    "city_modifier": "weight in cities",
    "castle_modifier": "weight in castles",
    "pip_min": "the line gives at least this",
    "pip_max": "the line gives at most this",
    "cost": "price of the offer (x)",
    "faction_standing": "how much the offer moves the other faction's opinion",
    "global_standing": "how much the offer moves everyone's opinion",
    "deplenish_multiplier": "how fast recruit pools drain (x)",
    "deplenish_offset": "recruit pools drain by this each time",
    "recruitment slots_required": "units a town trains at the same time",
    "retraining slots_required": "units a town retrains at the same time",
    "agent slots_required": "agents a town trains at the same time",
    "lost percentage_pool_reduction": "recruit pool lost (%) when the town is lost",
    "occupy percentage_pool_reduction": "recruit pool lost (%) when the town is occupied",
    "sack percentage_pool_reduction": "recruit pool lost (%) when the town is sacked",
    "exterminate percentage_pool_reduction": "recruit pool lost (%) when the town is exterminated",
    "UI_VIDEO_UNIT_SCALE_SMALL": "Small: soldiers x this",
    "UI_VIDEO_UNIT_SCALE_NORMAL": "Normal: soldiers x this",
    "UI_VIDEO_UNIT_SCALE_LARGE": "Large: soldiers x this",
    "UI_VIDEO_UNIT_SCALE_HUGE": "Huge: soldiers x this",
}

FACTOR_KINDS = {"SPF": "population growth", "SOF": "public order", "SIF": "income"}


def explain(rule):
    """A plain sentence for a value (the key's own words where known; an engine setting: the file's own comment)."""
    if getattr(rule, "note", None):
        return rule.note
    if rule.section == STRAT_SECTION:
        return STRAT_KEYS.get(rule.key) or dict(STRAT_FLAGS).get(rule.key) or rule.key.replace("_", " ")
    words = KEYS.get(rule.key)
    last = rule.section.split(" / ")[-1]
    m = re.match(r"(SPF|SOF|SIF)_(.+)", last)
    if m:
        what = "%s: %s" % (FACTOR_KINDS[m.group(1)], m.group(2).lower().replace("_", " ").replace("squalour", "squalor"))
        return "%s - %s" % (what, words) if words else what
    if words:
        return words
    return rule.key.replace("_", " ")


def section_words(section):
    first = section.split(" / ")[0]
    return SECTIONS.get(section) or SECTIONS.get(first) or ""
