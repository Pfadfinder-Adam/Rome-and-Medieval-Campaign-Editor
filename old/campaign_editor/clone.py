# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Cloning a faction: every data file that keys something by faction name.

Each step reads a file through the Plan, edits the in-memory copy and records a
note. Nothing touches the disk until Plan.apply().
"""

import os
import re

from .moddata import _ci
from .textio import strip_comment, tokens


def _is_blank(text):
    return strip_comment(text).strip() == ""


def _block_end(f, start, stop_heads, stop_on_blank=True, limit=None):
    """First line after `start` that ends a simple block: a blank line, or a line
    whose first word is in stop_heads."""
    limit = len(f) if limit is None else limit
    j = start + 1
    while j < limit:
        t = f.text(j)
        if stop_on_blank and t.strip() == "":
            break
        tk = tokens(t)
        if tk and tk[0] in stop_heads:
            break
        j += 1
    return j


def _replace_word(text, old, new):
    return re.sub(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(old), new, text)


def swap_names(text, repl, adjective=None):
    """The template's names in a copied text put to the new faction's, all in ONE pass, the longest first, each only
    at the start of a word (a plural after it rides along): a new name that holds the template's word is never
    swapped again (the tester: 'CE Gaul Clone' became 'CE CEGC Clone', 'Gaulish' 'CE CE CEGC Cloneish';
    earlier 'CE32ian tribes'). A word grown from the name ('Gaulish' of 'Gaul', 'Milanese') becomes the new
    adjective when one is given ('the Gaulish Warlord' was 'the CE Gaul Cloneish Warlord')."""
    olds = [o for o, _ in sorted(repl, key=lambda p: -len(p[0])) if o]
    if not olds:
        return text
    to = {}
    for o, n in repl:
        to.setdefault(o, n)
    rx = re.compile(r"(?<![A-Za-z0-9_])(%s)([A-Za-z]*)" % "|".join(re.escape(o) for o in olds))

    def put(m):
        old, tail = m.group(1), m.group(2)
        if tail and tail.lower() not in ("s", "es") and adjective:
            return adjective.upper() if old.isupper() and len(old) > 1 else adjective
        return to[old] + tail
    return rx.sub(put, text)


# ---------------------------------------------------------------------------
# descr_sm_factions.txt / .json
# ---------------------------------------------------------------------------
# descr_sm_factions header ties: 'faction empire_east, shadowed_by empire_east_rebels', 'faction goths,
# spawns_on_revolt ostrogoths', 'faction ostrogoths, spawned_by goths', 'faction slavs, spawned_on_event'
RE_TIES = re.compile(r"\s*,\s*(?:shadowed_by|shadowing|spawned_by|spawns_on_revolt)\s+\S+"
                     r"|\s*,\s*spawned_on_event\b")


def sm_factions(plan):
    t, new = plan.template, plan.new
    f = plan.edit(plan.mod.file("sm_factions"))
    starts = [i for i in range(len(f)) if tokens(f.text(i))[:1] == ["faction"]]
    names = [tokens(f.text(i))[1] for i in starts]
    if new in names:
        raise ValueError("faction '%s' already exists in descr_sm_factions.txt" % new)
    if t not in names:
        raise ValueError("template faction '%s' not found" % t)
    k = names.index(t)
    s = starts[k]
    e = starts[k + 1] if k + 1 < len(starts) else len(f)
    block = f.raw[s:e]
    movies = movie_users([(names[n], f.texts()[starts[n]:(starts[n + 1] if n + 1 < len(starts) else len(f))])
                          for n in range(len(starts))])
    # keep the separator comments that trail the block with it
    out = []
    for raw in block:
        text = raw.rstrip("\r")
        tk = tokens(text)
        if tk[:1] == ["faction"]:
            text = text.replace(t, new, 1)
            # BI / Medieval II ties of the template to other factions (its civil-war shadow, the horde it
            # spawns, an event that makes it appear) are the template's own: the clone starts plain
            m = RE_TIES.search(text)
            if m:
                plan.note(f, "%s is a plain faction: '%s' stays the template's" % (new, m.group(0).strip(", \t")))
                text = text[:m.start()] + text[m.end():]
        elif len(tk) >= 2 and tk[0].endswith("_movie"):
            # a movie of the template's own (Rome's gauls_eliminated.wmv) is not the new faction's: the movie other
            # factions share, else none - Barbarian Invasion leaves every intro_movie empty
            own = own_movie(tk[0], tk[1], t, movies)
            if own != tk[1]:
                text = text[:len(text) - len(text.lstrip())] + tk[0] + ("\t" + own if own else "")
                plan.note(f, "%s: %s is %s's own - %s" % (new, tk[1], t, ("'%s', as other factions" % own)
                                                         if own else "no movie (left empty)"))
        elif tk[:1] == ["primary_colour"] and plan.opts.get("primary_colour"):
            r, g, b = plan.opts["primary_colour"]
            text = re.sub(r"red\s*\d+\s*,?\s*green\s*\d+\s*,?\s*blue\s*\d+", "red %d, green %d, blue %d" % (r, g, b), text)
        elif tk[:1] == ["secondary_colour"] and plan.opts.get("secondary_colour"):
            r, g, b = plan.opts["secondary_colour"]
            text = re.sub(r"red\s*\d+\s*,?\s*green\s*\d+\s*,?\s*blue\s*\d+", "red %d, green %d, blue %d" % (r, g, b), text)
        out.append(text + ("\r" if raw.endswith("\r") else ""))
    # a colour picked for it that the template's block has no line for (a mod's faction with no secondary colour):
    # the line added after its other colour - it was not written at all
    for key in ("primary_colour", "secondary_colour"):
        rgb = plan.opts.get(key)
        have = [k for k, raw in enumerate(out) if tokens(raw)[:1] in (["primary_colour"], ["secondary_colour"])]
        if rgb and have and not any(tokens(out[k])[:1] == [key] for k in have):
            k = have[0]
            line = re.sub(r"^(\s*)\S+", lambda m: m.group(1) + key, out[k].rstrip("\r"), count=1)
            line = re.sub(r"red\s*\d+\s*,?\s*green\s*\d+\s*,?\s*blue\s*\d+", "red %d, green %d, blue %d" % tuple(rgb),
                          line.split(";")[0].rstrip())
            out.insert(k + 1 if key == "secondary_colour" else k, line + ("\r" if out[k].endswith("\r") else ""))
    if out[-1].strip():
        out.append(f.make(""))
    at = starts[names.index("slave")] if "slave" in names else len(f)
    f.insert_raw(at, out)
    plan.note(f, "faction block copied from %s (before slave)" % t)
    plan.faction_count = len(names) + 1


def movie_users(blocks):
    """{(field, movie lower): (set of factions, the movie as written)} of '<x>_movie <path>' lines in
    [(faction, its block's lines)]."""
    users = {}
    for name, lines in blocks:
        for line in lines:
            tk = tokens(line)
            if len(tk) >= 2 and tk[0].endswith("_movie"):
                users.setdefault((tk[0], tk[1].lower()), (set(), tk[1]))[0].add(name)
    return users


def own_movie(field, movie, template, users):
    """The movie a new faction made from `template` gets in place of `movie`: the same when another faction shows it
    too; when it is the template's alone, the one most other factions share for that field (2 at least: Medieval
    II's minor_win.bik), else '' (none)."""
    who = users.get((field, movie.lower()), (set(), movie))[0]
    if who - {template}:
        return movie
    shared = [(len(f - {template}), m) for (fd, _), (f, m) in users.items() if fd == field and len(f - {template}) >= 2]
    return max(shared)[1] if shared else ""


def sm_factions_json(plan):
    path = plan.mod.file("sm_factions_json")
    if not path:
        return
    t, new = plan.template, plan.new
    f = plan.edit(path)
    lines = f.texts()
    def entry(name):
        for i, l in enumerate(lines):
            if re.match(r'\s*"%s"\s*:' % re.escape(name), l):
                depth, seen = 0, False
                for j in range(i, len(lines)):
                    depth += lines[j].count("{") - lines[j].count("}")
                    seen = seen or "{" in lines[j]
                    if seen and depth == 0:
                        return i, j + 1
        return None
    if entry(new):
        raise ValueError("faction '%s' already exists in descr_sm_factions.json" % new)
    span = entry(t)
    if not span:
        # a mod's descr_sm_factions.json may lack factions (HLR's lists 24 of its 31: the game reads the .txt) -
        # nothing wrong, nothing to warn about
        plan.note(f, "%s has no entry in the JSON file (the game reads descr_sm_factions.txt) - left unchanged" % t)
        return
    block = lines[span[0]:span[1]]
    T, N = t.upper(), new.upper()
    block[0] = block[0].replace('"%s"' % t, '"%s"' % new, 1)
    for n, l in enumerate(block):
        block[n] = l.replace('"%s"' % T, '"%s"' % N).replace('"%s_DESCR"' % T, '"%s_DESCR"' % N)
    for key in ("primary", "secondary"):
        rgb = plan.opts.get(key + "_colour")
        if rgb:
            for n, l in enumerate(block):
                if re.match(r'\s*"%s"\s*:\s*\[' % key, l):
                    block[n] = re.sub(r"\[[^\]]*\]", "[ %d, %d, %d ]" % tuple(rgb), l, count=1)
    if not block[-1].rstrip().endswith(","):
        block[-1] = block[-1].rstrip() + ","
    target = entry("slave")
    at = target[0] if target else span[1]
    if not target:
        # appending after the template: the template needs a comma, the copy must not end with one
        if not lines[span[1] - 1].rstrip().endswith(","):
            f.set(span[1] - 1, lines[span[1] - 1].rstrip() + ",")
        block[-1] = block[-1].rstrip().rstrip(",")
    f.insert(at, block)
    plan.note(f, "faction entry copied from %s" % t)


# ---------------------------------------------------------------------------
# Files with "faction <name>" blocks
# ---------------------------------------------------------------------------
def faction_blocks(plan, key, braced=False, heads=("faction", "type")):
    path = plan.mod.file(key)
    if not path:
        return
    t, new = plan.template, plan.new
    f = plan.edit(path)
    i = 0
    count = 0
    while i < len(f):
        tk = tokens(f.text(i))
        if tk[:1] == ["faction"] and t in tk[1:]:
            if len(tk) > 2 and key != "character":
                # "faction a, b, c": add the new name to the list
                f.set(i, _replace_word(f.text(i), t, "%s, %s" % (t, new)))
                count += 1
                i += 1
                continue
            if braced:
                depth, seen, j = 0, False, i
                while j < len(f):
                    s = strip_comment(f.text(j))
                    depth += s.count("{") - s.count("}")
                    seen = seen or "{" in s
                    j += 1
                    if seen and depth == 0:
                        break
            else:
                j = _block_end(f, i, heads)
            # descr_character.txt: a block of its own even where the template shares one ("faction a, b, c") - the
            # game gives a captain's card and portrait by the block's PLACE (block n gets captain_card /
            # captain_portrait of faction n), so a faction past the last block got none: a pink square
            copy = list(f.raw[i:j])
            if len(tk) > 2:
                head = f.text(i)
                copy[0] = f.make(head[:len(head) - len(head.lstrip())] + "faction " + new)
            else:
                copy[0] = _replace_word(copy[0], t, new)
            lead_blank = [] if f.text(j - 1).strip() == "" else [f.make("")]
            f.insert_raw(j, lead_blank + copy)
            i = j + len(copy) + len(lead_blank)
            count += 1
            continue
        i += 1
    if count:
        plan.note(f, "%d faction block(s) copied" % count)
    else:
        plan.warn(f, "no block for %s - nothing copied" % t)


def names(plan):
    from .moddata import name_sections
    path = plan.mod.file("names")
    t, new = plan.template, plan.new
    if plan.opts.get("names"):                 # a name list of its own, typed in the window
        if any(new in o for _, o in name_sections(plan.edit(path).texts())):
            raise ValueError("faction '%s' already has names in descr_names.txt" % new)
        from .namelists import apply
        apply(plan, new, plan.opts["names"])
        return
    f = plan.edit(path)
    heads = name_sections(f.texts())
    owners = [o for _, o in heads]
    if any(new in o for o in owners):
        raise ValueError("faction '%s' already has names in descr_names.txt" % new)
    k = next((k for k, o in enumerate(owners) if t in o), None)
    if k is None:
        raise ValueError("template '%s' has no names in descr_names.txt" % t)
    s = heads[k][0]
    e = heads[k + 1][0] if k + 1 < len(heads) else len(f)
    copy = list(f.raw[s:e])
    copy[0] = f.make("faction: %s" % new)          # its own section, never the template's partners
    slave = next((i for i, o in heads if "slave" in o), None)
    f.insert_raw(slave if slave is not None else len(f), copy)
    plan.note(f, "name lists copied from %s (the same names, so every one already has a string)" % t)


def give_names(plan, faction):
    """A faction with no name lists in descr_names.txt (one brought from another game or mod) gets a copy of a kin
    faction's section - its culture's first, else any faction's (slave last) - so a captain or a new character can
    be named (a name in no pool crashes the game). Returns the kin faction, or None when it had names already or
    none can be found."""
    from .moddata import name_sections
    path = plan.mod.file("names")
    if not path:
        return None
    f = plan.edit(path)
    heads = name_sections(f.texts())
    if any(faction in o for _, o in heads):
        return None
    try:
        culture = plan.mod.culture(faction)
    except Exception:
        culture = None
    have = [(k, o) for k, (_, o) in enumerate(heads)]

    def kin_rank(item):
        k, owners = item
        same = culture is not None and any(_safe_culture(plan.mod, o) == culture for o in owners)
        return (0 if same else 1, 1 if "slave" in owners else 0, k)
    if not have:
        return None
    k, owners = min(have, key=kin_rank)
    s = heads[k][0]
    e = heads[k + 1][0] if k + 1 < len(heads) else len(f)
    copy = list(f.raw[s:e])
    copy[0] = f.make("faction: %s" % faction)
    slave = next((i for i, o in heads if "slave" in o), None)
    f.insert_raw(slave if slave is not None else len(f), copy)
    kin = next(o for o in owners if o != "slave") if [o for o in owners if o != "slave"] else owners[0]
    plan.note(f, "%s had no name lists - it gets a copy of %s's (the same names, so every one has its string)"
              % (faction, kin))
    return kin


def _safe_culture(mod, faction):
    try:
        return mod.culture(faction)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Lists of factions inside lines
# ---------------------------------------------------------------------------
def edu_ownership(plan):
    path = plan.mod.file("edu")
    t, new = plan.template, plan.new
    f = plan.edit(path)
    n = 0
    for i in range(len(f)):
        text = f.text(i)
        tk = tokens(text)
        if tk[:1] in (["ownership"], ["era"]) and t in tk[1:] and new not in tk:
            code = strip_comment(text)
            rest = text[len(code):]
            f.set(i, code.rstrip().rstrip(",").rstrip() + ", " + new + (" " + rest if rest else ""))
            n += 1
    plan.note(f, "%d unit(s) now also owned by %s" % (n, new))
    if n == 0:
        plan.warn(f, "no unit lists %s in ownership" % t)


RE_FACTIONS = re.compile(r"factions\s*\{([^}]*)\}")


def edb_factions(plan):
    path = plan.mod.file("edb")
    t, new = plan.template, plan.new
    f = plan.edit(path)
    n = 0
    # New faction > From zero: a building, unit or bonus is its culture's when the list names more than half of the
    # culture's factions - one the template has alone or with few (the Pope's, a horde's) is theirs, not the new
    # faction's (as its units: the template's all kept when the modder unticked it, or the culture shares too few)
    zero = plan.opts.get("from_zero") and not plan.opts.get("bring") and plan.opts.get("common_units", True)
    culture = (plan.opts.get("culture") or plan.mod.culture(t)) if zero else None
    kin = [x for x, c in plan.mod.factions() if c == culture and x != "slave"] if zero else []
    if kin:
        from .fromzero import MIN_COMMON, template_units
        if len(template_units(plan.mod, t, culture)[1]) < MIN_COMMON:
            kin = []
    skipped = [0]
    for i in range(len(f)):
        text = f.text(i)
        if "factions" not in text or t not in text:
            continue
        def fix(m):
            inner = m.group(1)
            items = [x.strip() for x in inner.split(",")]
            if t not in items or new in items:
                return m.group(0)
            if len(kin) > 1 and culture not in items and len(set(items) & set(kin)) * 2 <= len(kin):
                skipped[0] += 1
                return m.group(0)
            body = inner.rstrip()
            if body.endswith(","):
                return "factions {" + body + " " + new + ", }"
            return "factions {" + body + ", " + new + " }"
        out = RE_FACTIONS.sub(fix, text)
        if out != text:
            f.set(i, out)
            n += 1
    plan.note(f, "%d requirement(s) extended to %s" % (n, new))
    if skipped[0]:
        plan.note(f, "%d requirement(s) not extended: %s has them with half of the %s factions or fewer - its own, "
                     "not the culture's (Roster > By buildings gives them)" % (skipped[0], t, culture))


def texture_lines(plan, key):
    """descr_model_battle / descr_model_strat: 'texture <faction>, path' lines - and Medieval II's
    'texture_attachments <faction>, ...' (weapons / shields; a model's figure takes half its picture from it - without
    the line the new faction's men look like bare skeletons in battle) and Rome's 'model_sprite <faction>, ...' (the
    far-away sprite; Recolour then gives the faction its own)."""
    path = plan.mod.file(key)
    if not path:
        return
    t, new = plan.template, plan.new
    f = plan.edit(path)
    n = 0
    i = 0
    while i < len(f):
        tk = tokens(f.text(i))
        if len(tk) >= 3 and tk[0] in ("texture", "texture_attachments", "model_flexi_m", "model_flexi",
                                     "model_sprite") and tk[1] == t:
            f.insert_raw(i + 1, [_replace_word(f.raw[i], t, new)])
            n += 1
            i += 2
            continue
        i += 1
    if n:
        plan.note(f, "%d texture line(s) copied" % n)


def building_battle(plan):
    path = plan.mod.file("building_battle")
    if not path:
        return
    t, new = plan.template, plan.new
    f = plan.edit(path)
    # the pictures another faction's (or culture's) line names too: shared, never copied
    users_of_other = {tokens(f.text(k))[1] for k in range(len(f)) if len(tokens(f.text(k))) >= 2 and
                      tokens(f.text(k))[0] != t and "##" in f.text(k)}
    n = copies = 0
    i = 0
    while i < len(f):
        tk = tokens(f.text(i))
        if len(tk) >= 2 and tk[0] == t and "##" in f.text(i):
            line = _replace_word(f.raw[i], t, new)
            pic = tk[1]
            if pic not in users_of_other:
                # the template's own flag on its towns: a copy of its own (Art / the emblem change it there, the
                # template's stays as it is)
                own = own_picture_ref(pic, t, new)
                got = next((g for g in (picture_file(d, "models_building/textures/" + pic) for d in data_roots(plan.mod))
                            if g), None)
                if got and own != pic:
                    dst = os.path.join(plan.mod.data, "models_building", "textures", own + disk_tail(pic, got[1]))
                    if not os.path.exists(dst) and os.path.normcase(os.path.abspath(dst)) not in {
                            os.path.normcase(os.path.abspath(d)) for _, d in plan.copies}:
                        plan.copy(got[1], dst)
                    line = line.replace(pic, own, 1)
                    copies += 1
            f.insert_raw(i + 1, [line])
            n += 1
            i += 2
            continue
        i += 1
    if n:
        plan.note(f, "%d standard line(s) copied%s" % (n, ", %d flag picture(s) as its own" % copies if copies else ""))


def triggers(plan, key):
    """Copy every Trigger that tests 'FactionType <template>' (ethnic traits etc.)."""
    path = plan.mod.file(key)
    if not path:
        return
    t, new = plan.template, plan.new
    f = plan.edit(path)
    starts = [i for i in range(len(f)) if tokens(f.text(i))[:1] == ["Trigger"]]
    pat = re.compile(r"\bFactionType\s+%s\b" % re.escape(t))
    n = 0
    for k in reversed(range(len(starts))):
        s = starts[k]
        e = starts[k + 1] if k + 1 < len(starts) else len(f)
        while e > s + 1 and (f.text(e - 1).strip() == "" or f.text(e - 1).lstrip().startswith(";")):
            e -= 1
        if not any(pat.search(strip_comment(f.text(j))) for j in range(s, e)):
            continue
        copy = []
        for raw in f.raw[s:e]:
            text = raw.rstrip("\r")
            cr = "\r" if raw.endswith("\r") else ""
            if tokens(text)[:1] == ["Trigger"]:
                text = re.sub(r"(Trigger\s+)(\S+)", lambda m: m.group(1) + m.group(2) + "_" + new, text, count=1)
            else:
                text = re.sub(r"(\bFactionType\s+)%s\b" % re.escape(t), r"\g<1>" + new, text)
            copy.append(text + cr)
        f.insert_raw(e, [f.make("")] + copy)
        n += 1
    if n:
        plan.note(f, "%d trigger(s) copied for %s" % (n, new))


def win_conditions(plan, campaign):
    path = plan.mod.campaign_file(campaign, "descr_win_conditions.txt")
    if not path:
        return
    t, new = plan.template, plan.new
    f = plan.edit(path)
    from .wincond import blocks
    # the blocks as the game reads them: a faction named in another's outlive list is no block of its own (the copy
    # went in there, cut that block, and the game stopped reading the file)
    span = blocks(f).get(t)
    if span:
        i, j = span
        copy = list(f.raw[i:j])
        copy[0] = _replace_word(copy[0], t, new)
        f.insert_raw(j, [f.make("")] + copy)
        plan.note(f, "win conditions copied from %s" % t)
        return
    plan.warn(f, "no win conditions for %s - add them by hand" % t)


# ---------------------------------------------------------------------------
# data/text string tables
# ---------------------------------------------------------------------------
RE_KEY = re.compile(r"^(\s*\{)([A-Za-z0-9_]+)(\}.*)$")


def entry_end(texts, i):
    """A string's value runs from its {KEY} line up to the next {KEY} or '¬'
    comment line: a long text spans several lines of the file. Trailing blank
    lines belong to the gap, not the value."""
    j = i + 1
    while j < len(texts) and not texts[j].lstrip().startswith(("{", "\u00ac")):
        j += 1
    while j > i + 1 and not texts[j - 1].strip():
        j -= 1
    return j


def entry_end_in(f, i):
    """entry_end for a TextFile, reading only the lines it needs (texts() copies the
    whole file: once per entry that made HLR's big tables take minutes)."""
    n = len(f.raw)
    j = i + 1
    while j < n and not f.text(j).lstrip().startswith(("{", "\u00ac")):
        j += 1
    while j > i + 1 and not f.text(j - 1).strip():
        j -= 1
    return j


def text_strings(plan, keep=False):
    """Every string-table key naming the template copied under the new faction's name, after the template's entry.
    A clone gets the names swapped and the template's own story replaced by a plain line (is_story); keep=True (a
    rename - the same faction under a new code name) copies every text as it is."""
    t, new = plan.template.upper(), plan.new.upper()
    tparts = t.split("_")
    repl = plan.display_replacements()
    long_keys, plain = [], []
    from . import titles
    m2_titles = any(RE_KEY.match(line) and RE_KEY.match(line).group(2).upper() == "EMT_%s%s" % (t, titles.LEADER_NAME)
                    for p in plan.mod.text_files() for line in plan.mod.load(p).texts())
    for path in plan.mod.text_files():
        if "regions_and_settlement_names" in os.path.basename(path).lower():
            continue        # region and town labels ({Baktria} the region), not the faction's strings
        if os.path.basename(path).lower() in NOT_COPIED_TEXTS:
            continue
        f = plan.edit(path)
        keys = set()
        for i in range(len(f)):
            m = RE_KEY.match(f.text(i))
            if m:
                keys.add(m.group(2).upper())
        n = 0
        i = 0
        while i < len(f):
            m = RE_KEY.match(f.text(i))
            if not m:
                i += 1
                continue
            key = m.group(2)
            end = entry_end_in(f, i)
            parts = key.upper().split("_")
            hit = None
            for p in range(len(parts) - len(tparts) + 1):
                if parts[p:p + len(tparts)] == tparts:
                    hit = p
                    break
            if hit is None:
                i = end
                continue
            nparts = key.split("_")
            was = "_".join(nparts[hit:hit + len(tparts)])
            part = new.lower() if was.islower() else new          # keep the key's own case
            new_key = "_".join(nparts[:hit] + [part] + nparts[hit + len(tparts):])
            if new_key.upper() in keys:
                i = end
                continue
            value = m.group(3)[1:]
            gap = value[:len(value) - len(value.lstrip())]
            more = [f.text(k) for k in range(i + 1, end)]           # the rest of a long text
            title = titles.copied(new_key, value, new, plan.opts.get("leader_title"), plan.opts.get("heir_title"),
                                  m2_titles)
            if keep:
                pass                                # a rename: the same faction - every text copied as it is
            elif key.upper() == t and plan.opts.get("display_name"):
                value, more = gap + plan.opts["display_name"], []
            elif key.upper() == "ST_" + t and plan.opts.get("short_name"):
                value, more = gap + plan.opts["short_name"], []       # not the full name ({ST_GAULS} and {GAULS} both 'Gaul')
            elif key.upper() == t + "_DESCR" and plan.opts.get("description"):
                value, more = gap + plan.opts["description"].replace("\n", "\\n"), []
            elif title is not None:                 # the leader's / heir's title asked on the New faction tab
                value, more = title, []
            elif key.upper().endswith("_" + t + "_DESCR") and plan.opts.get("long_description"):
                # the campaign screen's long text, e.g. {IMPERIAL_CAMPAIGN_<FACTION>_DESCR}
                value, more = gap + plan.opts["long_description"].replace("\n", "\\n"), []
                long_keys.append(new_key)
            elif is_story(key, t) and (is_story(key, t) == "always" or is_prose(value, more)):
                # the template's own story ('The trouser-wearing and unfeasibly moustached Gauls now...'): names
                # swapped it would still tell of the template - a plain line of the new faction instead
                value, more = gap + plain_text(key, plan), []
                plain.append(new_key)
            else:
                value = swap_names(value, repl, plan.opts.get("adjective"))
                more = [swap_names(l, repl, plan.opts.get("adjective")) for l in more]
            # the copy goes after the template's whole entry, never inside it
            f.insert(end, [m.group(1) + new_key + "}" + value] + more)
            keys.add(new_key.upper())
            n += 1
            i = end + 1 + len(more)
        if n:
            plan.note(f, "%d string(s) added" % n)
    if long_keys:
        plan.note(None, "full description written to %s" % ", ".join(sorted(set(long_keys))))
    if plain:
        plan.note(None, "%d text(s) of %s's own story not copied - a plain line of %s in their place (change them in "
                        "the text files): %s" % (len(plain), plan.template, plan.new, ", ".join(sorted(set(plain)))))


# the template's movie subtitles (Medieval II's {Scotland_Outro_Win_1}): the new faction's movies are not its
NOT_COPIED_TEXTS = ("factionintrosubtitles.txt",)


def is_prose(value, more):
    """A text that tells something (8 words or more, or more than one line) rather than names a thing ('Gallic
    Spy', 'Your forces attack an army of Gaul')."""
    text = value.strip()
    return bool([m for m in more if m.strip()]) or "\\n" in text or len(text.split()) >= 8


def is_story(key, t):
    """'always' / 'prose' / None: whether a key is the faction's own story the game shows for it - its descriptions
    (faction-select tooltip, campaign screen, Medieval II's strengths / weaknesses / famous unit): always; its victory
    and defeat texts, its first advice: when they tell a story (is_prose - 'The Gauls are victorious' is swapped).
    Other keys naming it (a building's or unit's description) are copied with the names swapped."""
    up, t = key.upper(), t.upper()
    if up in ("%s_DESCR" % t, "UI_FACTION_%s_DESCRIPTION" % t, "%s_STRENGTH" % t, "%s_WEAKNESS" % t, "%s_UNIT" % t) \
            or up.endswith("_%s_DESCR" % t):
        return "always"                     # what the faction is like ('Highland Nobles'): never the template's
    return "prose" if re.search(r"(VICTORY|DEFEATED_BY)", up) or "INITIAL_ADVICE" in up else None


PLAIN_TEXTS = (("DEFEATED_BY", "Victory can no longer be yours. %(name)s has won."),
               ("SHORT_VICTORY", "%(name)s has won the short campaign."),
               ("LONG_VICTORY", "%(name)s has won the campaign."),
               ("VICTORY_DESCR", "%(name)s has won the campaign."),
               ("ADVICE", "Greetings. %(name)s awaits your orders."),
               ("STRENGTH", ""), ("WEAKNESS", ""), ("_UNIT", ""))


def plain_text(key, plan):
    """The new faction's plain line in place of a story of the template's (is_prose) - by what the key is for;
    else its people's or its full name."""
    o = plan.opts
    name = o.get("display_name") or o.get("short_name") or plan.new
    up = key.upper()
    for part, text in PLAIN_TEXTS:
        if part in up:
            return text % {"name": name}
    return o.get("people") or name


# ---------------------------------------------------------------------------
# Art files the game finds by faction name
# ---------------------------------------------------------------------------
ART_ROOTS = ("ui", "menu", "loading_screen")


def _token_hit(name, t, longer=()):
    """Whether a file name names the faction t as a whole word: map_gauls, symbol24_gauls_roll,
    romans_julii_logo (names with _ inside match as a whole: symbol24_romans_julii_grey). longer = names of other
    factions holding t (longer_names): a file naming one of them is theirs (symbol24_empire_east_rebels is not
    empire_east's, symbol128_ce_test_later not ce_test's)."""
    stem = os.path.splitext(name)[0].lower()
    hit = t in re.split(r"[^a-z0-9]+", stem) or stem == t or stem.endswith("_" + t) or \
        stem.startswith(t + "_") or ("_" + t + "_") in stem
    return hit and not any(_token_hit(name, o) for o in longer)


def longer_names(names, t):
    """The other factions' names that hold the faction t as a part (empire_east -> empire_east_rebels)."""
    t = t.lower()
    return [n.lower() for n in names if n.lower() != t and _token_hit(n, t)]


def faction_words(mod):
    """The factions of the mod and the faction names its texts still hold for factions it does not have - BI's cut
    White Huns ({WHITE_HUNS} in expanded_bi.txt, menu/symbols/FE_buttons_48/symbol48_white_huns*.tga): their files
    are not the Huns' (#307: they were shown and dyed as the Huns' own)."""
    names = [n for n, _ in mod.factions()]
    have = {n.lower() for n in names}
    for t in ("expanded_bi.txt", "expanded.txt"):
        p = mod.text_file(t)
        if not p:
            continue
        try:
            with open(p, "rb") as fh:
                data = fh.read()
        except OSError:
            continue
        text = data.decode("utf-16", errors="ignore") if data[:2] in (b"\xff\xfe", b"\xfe\xff") else \
            data.decode("latin-1")
        for key in re.findall(r"\{([A-Za-z0-9_]+)\}", text):
            k = key.lower()
            if k in have or "_" not in k:
                continue
            word, _, rest = k.partition("_")
            if word != "emt" and rest in have:              # <one word>_<faction>: a faction name of its own
                have.add(k)
                names.append(k)
    return names


def renamed(name, t, new):
    """A file name with the faction t in it as a whole word swapped for new: symbol48_greek_cities_grey.tga ->
    symbol48_athens_grey.tga (a name with _ inside counts as one word - split into words, greek_cities matched no
    word and such files were never copied: a new faction from greek_cities had no faction-select buttons)."""
    stem, ext = os.path.splitext(name)
    return re.sub(r"(?i)(^|[^a-z0-9])%s(?=$|[^a-z0-9])" % re.escape(t), lambda m: m.group(1) + new, stem) + ext


def data_roots(mod):
    """The data folders the game reads for this mod, the mod's own first: a mod folder that holds only what it
    changed (common for Medieval II mods and REX mods in Rome) reads every other file - the faction's pictures
    among them - from the game's data. The clone takes the template's pictures from wherever the game would show
    them; its copies always go into the mod."""
    from .buildings import _game_data
    game = _game_data(mod.data)
    return [mod.data] + ([game] if game else [])


def _in_mod(mod, data, path):
    """path (under the data folder `data`) as the same place in the mod's own data."""
    return os.path.join(mod.data, os.path.relpath(path, data))


def art_files(plan, campaign):
    t, new = plan.template, plan.new
    mod = plan.mod
    longer = longer_names(faction_words(mod) + [new], t)
    found, taken = [], set()                   # taken: data-relative places a copy goes to (the mod's copy wins)

    def add(src, dst):
        key = os.path.normcase(os.path.relpath(dst, mod.data))
        if key in taken or os.path.exists(dst):
            return
        taken.add(key)
        found.append((src, dst))
    camp_rel = os.path.relpath(mod.campaign_dir(campaign), mod.data)
    for data in data_roots(mod):
        from_mod = data == mod.data
        roots = [os.path.join(data, r) for r in ART_ROOTS] + [os.path.join(data, camp_rel)]
        for root in roots:
            if not os.path.isdir(root):
                continue
            for dirpath, dirnames, filenames in os.walk(root):
                for d in list(dirnames):
                    if d.lower() == t:
                        src = os.path.join(dirpath, d)
                        here = _in_mod(mod, data, dirpath)
                        if not from_mod and os.path.isdir(here) and _ci(here, d):
                            dirnames.remove(d)          # the mod has the template's folder: its own set counts
                            continue
                        dst = (_ci(here, new) if os.path.isdir(here) else None) or os.path.join(here, new)
                        if not os.path.exists(dst):
                            add(src, dst)
                        else:
                            # a folder left from an earlier attempt: fill in what it lacks
                            for sp, _, fs in os.walk(src):
                                for n in fs:
                                    sf = os.path.join(sp, n)
                                    add(sf, os.path.join(dst, os.path.relpath(sf, src)))
                        dirnames.remove(d)
                for n in filenames:
                    if not n.lower().endswith((".tga", ".dds", ".png", ".bmp")) or not _token_hit(n, t, longer):
                        continue
                    if n.lower().startswith("leader_pic"):
                        continue        # the template's leader's face: without one the select screen shows the
                        # new faction's own leader's portrait (factionart.leader_portrait)
                    here = _in_mod(mod, data, dirpath)
                    if not from_mod and os.path.isdir(here) and _ci(here, n):
                        continue                        # the mod has its own copy of the template's picture
                    name = renamed(n, t, new)
                    if name != n:
                        add(os.path.join(dirpath, n), os.path.join(here, name))
    for src, dst in found:
        plan.copy(src, dst)
    if not found:
        plan.warn(None, "no art found under data/ui, data/menu, data/loading_screen or the campaign folder "
                        "named after %s (unit cards may be packed) - check them by hand" % t)


# ---------------------------------------------------------------------------
# Pictures a faction's lines name by path: banner textures, the loading-screen logo
# ---------------------------------------------------------------------------
# (file key, fields in a `faction X` block that name a picture under data)
PICTURE_LINKS = (("banners", ("standard_texture", "rebels_texture", "routing_texture", "ally_texture")),
                 ("sm_factions", ("loading_logo",)))


RE_EXPANSION_DATA = re.compile(r"^(bi|alexander)/data/", re.I)


def mod_ref(mod, ref):
    """A picture path as a line of `mod` should write it for a copy in the mod's own data: Barbarian Invasion's and
    Alexander's lines name their pictures from the game's folder (bi/data/models_strat/...), which a mod folder
    built on them does not reach - its copy is data/... (the mod's own); the expansion's own data keeps the form."""
    m = RE_EXPANSION_DATA.match(ref.replace("\\", "/"))
    if not m or os.path.basename(os.path.dirname(os.path.abspath(mod.data))).lower() == m.group(1).lower():
        return ref
    return "data/" + ref.replace("\\", "/")[m.end():]


def picture_file(data, ref):
    """(path under data as it lies on disk, absolute path) of a picture a line names, or
    None. Rome writes models/textures/x.tga and keeps x.tga.dds; Barbarian Invasion and Alexander name theirs from
    the game's folder (bi/data/models_strat/...: under the expansion's data - a tester's BI figures were never
    found, so never recoloured)."""
    from .moddata import _ci
    rel = ref.replace("\\", "/")
    m = RE_EXPANSION_DATA.match(rel)
    if m:
        rel = rel[m.end():]
        if os.path.basename(os.path.dirname(os.path.abspath(data))).lower() != m.group(1).lower():
            up = os.path.dirname(os.path.abspath(data))  # the game's data (game/data) or a mod's (game/<mod>/data)
            exp = next((e for e in (os.path.join(up, m.group(1), "data"),
                                    os.path.join(os.path.dirname(up), m.group(1), "data")) if os.path.isdir(e)), None)
            found = picture_file(data, rel)              # the mod's own copy first, else the expansion's
            if found or not exp:
                return found
            got = picture_file(exp, rel)
            return (got[0], got[1]) if got else None
    rel = rel[5:] if rel.lower().startswith("data/") else rel
    for cand in (rel, rel + ".dds"):
        folder, name = os.path.split(os.path.join(data, *cand.split("/")))
        p = _ci(folder, name) if os.path.isdir(folder) else None
        if p:
            return os.path.relpath(p, data).replace("\\", "/"), p
    return None


def picture_links(mod, load=None):
    """[{'faction', 'key', 'path', 'line', 'field', 'ref'}] of every picture path in the
    factions' blocks of descr_banners / descr_sm_factions, and the factions' textures of the campaign-map figures
    (descr_model_strat.txt `texture <faction>, <picture>`: field 'texture:<strat model>'); load = plan.edit to
    see the files as a plan leaves them (default: as on disk)."""
    out = _strat_texture_links(mod, load)
    for key, fields in PICTURE_LINKS:
        path = mod.file(key)
        if not path:
            continue
        f = (load or mod.load)(path)
        cur = None
        for i in range(len(f)):
            t = tokens(f.text(i))
            if len(t) >= 2 and t[0] == "faction":         # header words may follow (shadowing, spawned_on_event)
                cur = t[1]
            elif cur and len(t) >= 2 and t[0] in fields:
                out.append({"faction": cur, "key": key, "path": path, "line": i, "field": t[0], "ref": t[1]})
    return out


def _strat_texture_links(mod, load=None):
    """The picture links of descr_model_strat.txt: one per faction texture line of every strat model."""
    from .stratmodels import LINK_KEYS
    path = mod.file("model_strat")
    if not path:
        return []
    f = (load or mod.load)(path)
    out, cur = [], None
    for i in range(len(f)):
        t = tokens(f.text(i))
        if t[:1] == ["type"] and len(t) > 1:
            cur = " ".join(strip_comment(f.text(i)).split()[1:])
        elif cur and len(t) >= 3 and t[0] in LINK_KEYS:
            out.append({"faction": t[1], "key": "model_strat", "path": path, "line": i,
                        "field": "%s:%s" % (t[0], cur), "ref": t[2]})
    return out


def link_users(links, but=None):
    """{ref lower: set of factions naming it} - who shares a picture."""
    users = {}
    for l in links:
        if l["faction"] != but:
            users.setdefault(l["ref"].replace("\\", "/").lower(), set()).add(l["faction"])
    return users


def own_picture_ref(ref, owner, new):
    """The name a picture gets as `new`'s own: the owner's name in it swapped for the new one
    (standard_julii -> standard_saba for romans_julii, standard_macedonia_ally -> standard_saba_ally
    for macedon: a word of the owner's name, or a word that starts like it), else _<new> added
    (standard_greek_rebels -> standard_greek_rebels_saba). The folder and extension stay."""
    ref = ref.replace("\\", "/")
    folder, name = (ref.rsplit("/", 1) if "/" in ref else ("", ref))
    stem, dot, ext = name.partition(".")
    whole = re.sub(r"(?i)(^|[^a-z0-9])%s(?=$|[^a-z0-9])" % re.escape(owner), lambda m: m.group(1) + new,
                   stem, count=1) if owner else stem
    if whole == stem and owner:
        words = [w for w in owner.lower().split("_") if len(w) >= 4]
        parts = re.split(r"([^A-Za-z0-9]+)", stem)
        for k, p in enumerate(parts):
            low = p.lower()
            if len(low) >= 4 and any(low == w or low.startswith(w) or w.startswith(low) for w in words):
                parts[k] = new
                whole = "".join(parts)
                break
    if whole == stem:
        whole = "%s_%s" % (stem, new)
    return (folder + "/" if folder else "") + whole + dot + ext


def disk_tail(ref, disk):
    """What the file on disk adds to the name a line writes: '.dds' for x.tga kept as x.tga.dds."""
    a, b = ref.replace("\\", "/").split("/")[-1], os.path.basename(disk)
    return b[len(a):] if b.lower().startswith(a.lower()) else ""


def set_picture_ref(f, line, old, new):
    """Point line `line` of f at another picture (only the path changes)."""
    f.set(line, f.text(line).replace(old, new, 1))


def own_pictures(plan):
    """The new faction's banner textures and loading-screen logo become files of its own: a
    picture only the template names is copied under the new name (standard_macedonia ->
    standard_saba) and the new block points at the copy - else a picture replaced for the new
    faction would change the template's too. Pictures several factions share (rebels,
    routing) stay shared; the Art tab's Replace makes the faction a copy of its own then."""
    t, new, mod = plan.template, plan.new, plan.mod
    links = picture_links(mod, plan.edit)
    users = link_users(links, but=new)
    planned = {os.path.normcase(os.path.abspath(d)) for _, d in plan.copies}
    from .stratmodels import figures
    used = {m for fg in figures(mod, t, plan.edit) for m in fg["models"]}     # a figure the template shows
    count = 0
    for l in links:
        if l["faction"] == new and l["field"] == "loading_logo" and users.get(
                l["ref"].replace("\\", "/").lower(), {t}) != {t}:
            plan.note(None, "%s's loading-screen logo (%s) is shared with %s, so %s shows it too for now - give it "
                            "its own on the Art tab (Faction emblem...)" % (t, l["ref"], ", ".join(sorted(
                                users[l["ref"].replace("\\", "/").lower()] - {t})), new))
        if l["faction"] != new or users.get(l["ref"].replace("\\", "/").lower()) != {t}:
            continue
        if l["key"] == "model_strat" and l["field"].split(":", 1)[1] not in used:
            continue                                    # a model none of its characters uses (M2TW's Rome leftovers)
        got = next((g for g in (picture_file(d, l["ref"]) for d in data_roots(mod)) if g), None)
        if not got:
            if l["key"] != "model_strat":
                plan.note(None, "%s's %s (%s) is not a loose file (packed in the game?), so %s shows %s's for now - "
                                "give it its own on the Art tab (Faction emblem... / Replace...)" % (
                                    t, l["field"].replace("_", " "), l["ref"], new, t))
            continue
        ref = mod_ref(mod, own_picture_ref(l["ref"], t, new))
        # the copy beside the template's picture - in the mod's own data even when the game's data holds that one
        folder = os.path.join(mod.data, *os.path.dirname(got[0]).split("/")) if os.path.dirname(got[0]) else mod.data
        dst = os.path.join(folder, ref.split("/")[-1] + disk_tail(l["ref"], got[1]))
        if os.path.normcase(os.path.abspath(dst)) not in planned and not os.path.exists(dst):
            plan.copy(got[1], dst)
        set_picture_ref(plan.edit(l["path"]), l["line"], l["ref"], ref)
        count += 1
    if count:
        plan.note(None, "%d picture(s) of %s's banners / loading logo copied as %s's own" % (count, t, new))


def same_length_name(stem, owner, new, taken=()):
    """A name as long as `stem` with `new` in place of the owner's word (#banner_symbol_gaul -> #banner_symbol_zz_n):
    a texture name baked into a .cas model is changed in place, the model's bytes stay where they were. taken: names
    (lower case) it must not be - a digit at its end then."""
    own = own_picture_ref(stem, owner, new)
    own = (own + "_" * len(stem))[:len(stem)]
    k = 0
    while own.lower() in taken and k < 99:
        k += 1
        own = own[:len(stem) - len(str(k))] + str(k)
    return own


def own_symbol(plan):
    """The new faction's 3D symbol (descr_sm_factions `symbol`, the model on the faction-select screen and the
    campaign map's faction panels) its own: the template's .cas copied under the new name with its texture name
    changed in place, the texture copied beside it - a symbol only the template shows; a shared one stays shared."""
    t, new, mod = plan.template, plan.new, plan.mod
    f = plan.edit(mod.file("sm_factions"))
    cur, line, ref, users = None, None, None, {}
    for i in range(len(f)):
        tk = tokens(f.text(i))
        if len(tk) >= 2 and tk[0] == "faction":
            cur = tk[1].rstrip(",")
        elif len(tk) >= 2 and tk[0] == "symbol" and cur:
            users.setdefault(tk[1].replace("\\", "/").lower(), set()).add(cur)
            if cur == new:
                line, ref = i, tk[1]
    if ref is None or users.get(ref.replace("\\", "/").lower(), set()) - {t, new}:
        return
    got = next((g for g in (picture_file(d, ref) for d in data_roots(mod)) if g), None)
    if not got:
        return
    with open(got[1], "rb") as fh:
        raw = fh.read()
    m = re.search(rb"textures[\\/]([^\x00\\/]{1,80}?)\.tga", raw, re.I)
    if not m:
        return
    stem = m.group(1).decode("latin-1")
    folder = os.path.dirname(got[0])
    tex = next((g for g in (picture_file(d, folder + "/textures/" + stem + ".tga") for d in data_roots(mod)) if g),
               None)
    if not tex:
        return
    tex_dir = os.path.join(mod.data, *(folder + "/textures").split("/"))
    taken = {n.lower().split(".")[0] for n in (os.listdir(tex_dir) if os.path.isdir(tex_dir) else [])}
    taken |= {os.path.basename(d).lower().split(".")[0] for _, d in plan.copies}
    new_stem = same_length_name(stem, t, new, taken | {stem.lower()})
    cas_name = own_picture_ref(os.path.basename(got[0]), t, new)
    plan.binary(os.path.join(mod.data, *folder.split("/"), cas_name),
                raw[:m.start(1)] + new_stem.encode("latin-1") + raw[m.end(1):])
    plan.copy(tex[1], os.path.join(tex_dir, new_stem + os.path.basename(tex[1])[len(stem):]))
    new_ref = (ref.replace("\\", "/").rsplit("/", 1)[0] + "/" if "/" in ref.replace("\\", "/") else "") + cas_name
    set_picture_ref(f, line, ref, new_ref)
    plan.note(f, "%s's 3D symbol is its own: %s (texture %s), a copy of %s's" % (new, new_ref, new_stem, t))


# ---------------------------------------------------------------------------
# Unit cards: followed from export_descr_unit, not guessed from folder names
# ---------------------------------------------------------------------------
CARD_KINDS = (("units", "#%s.tga", "unit card"), ("unit_info", "%s_info.tga", "unit info picture"))


def unit_cards(plan):
    """Every unit the new faction owns needs ui/units/<faction>/#<dictionary>.tga
    and ui/unit_info/<faction>/<dictionary>_info.tga, or the game shows a
    placeholder. Copy each missing one from the template's folder (or, failing
    that, from any other faction's folder that has it)."""
    t, new = plan.template, plan.new
    edu = plan.files.get(plan.mod.file("edu"))
    if edu is None:
        return
    # an ownership line may name a culture (Rome reads a culture name there as every faction of it): the faction owns
    # those units too - a new Roman faction got grey peasant and town watch cards ('ownership roman')
    owners = {new}
    smp = plan.mod.file("sm_factions")
    sm = plan.files.get(smp) if smp else None
    cur_f = None
    for l in (sm.texts() if sm is not None else (plan.mod.load(smp).texts() if smp else [])):
        tk = tokens(l)
        if tk[:1] == ["faction"] and len(tk) > 1:
            cur_f = tk[1]
        elif cur_f == new and tk[:1] == ["culture"] and len(tk) > 1:
            owners.add(tk[1].lower())
    dicts = []
    cur = None
    for l in edu.texts():
        tk = tokens(l)
        if tk[:1] == ["dictionary"] and len(tk) > 1:
            cur = tk[1]
        elif tk[:1] == ["ownership"] and cur and owners & {w.rstrip(",").lower() for w in tk[1:]}:
            dicts.append(cur)
            cur = None
    # queued copies and new pictures alike (a brought unit's cards come as pictures written by the same plan)
    planned = {os.path.normcase(d) for _, d in plan.copies} | {os.path.normcase(p) for p in plan.binaries}
    missing = []
    for folder, pattern, label in CARD_KINDS:
        # the cards may lie in the mod or, for a mod that keeps the game's own, in the game's data; copies go to the mod
        roots = [r for r in (os.path.join(d, "ui", folder) for d in data_roots(plan.mod)) if os.path.isdir(r)]
        if not roots:
            continue
        mine = os.path.join(plan.mod.data, "ui", folder)
        dst_dir = (_ci(mine, new) if os.path.isdir(mine) else None) or os.path.join(mine, new)

        def card(name):
            for root in roots:                       # the template's own card, the mod's first
                d = _ci(root, t)
                p = _ci(d, name) if d and os.path.isdir(d) else None
                if p:
                    return p
            for root in roots:                       # else any other faction's
                for o in sorted(o for o in os.listdir(root) if os.path.isdir(os.path.join(root, o))
                                and o.lower() not in (t, new)):
                    p = _ci(os.path.join(root, o), name)
                    if p:
                        return p
            return None
        for d in dicts:
            name = pattern % d
            dst = (_ci(dst_dir, name) if os.path.isdir(dst_dir) else None) or os.path.join(dst_dir, name)
            nd = os.path.normcase(dst)
            if os.path.exists(dst) or any(nd == p or nd.startswith(p + os.sep) for p in planned):
                continue
            if plan.mod.find("ui/%s/%s/%s" % (folder, new, name)):
                continue                    # the game's data under the mod has it in new's folder: the game shows it
            src = card(name)
            if src:
                plan.copy(src, dst)
                planned.add(os.path.normcase(dst))
            else:
                missing.append("%s/%s" % (folder, name))
    if missing:
        plan.warn(None, "no picture found anywhere under data/ui for %d unit file(s) - the game shows a "
                        "placeholder: %s" % (len(missing), ", ".join(missing[:12]) + (" ..." if len(missing) > 12 else "")))


# ---------------------------------------------------------------------------
# Lists and XML entries that name every faction (Medieval II's banners, accents, one-liners, movies, music)
# ---------------------------------------------------------------------------
def _spelled_like(sample, name):
    """name written the way sample is (Scotland -> Brittany, HRE -> NEW, scotland -> new)."""
    if sample.isupper() and len(sample) > 1:
        return name.upper()
    if sample[:1].isupper():
        return name[:1].upper() + name[1:]
    return name


def faction_lists(plan, path, why):
    """Every list of factions naming the template gets the new faction beside it: `factions a, b, c` lines
    (descr_sounds_accents, commas) and `factions a b c` (descr_sounds_music_types, spaces), and XML
    `<Faction>a</Faction>` entries (descr_sounds_db.xml: one per line, the new one right after)."""
    if not path:
        return
    t, new = plan.template, plan.new
    f = plan.edit(path)
    word = r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(t)
    # the file's own separator: a list of one ('factions scotland') takes the one the other lists use
    lists = [strip_comment(f.text(k)) for k in range(len(f)) if tokens(strip_comment(f.text(k)))[:1] == ["factions"]]
    file_sep = ", " if any("," in x for x in lists) else " "
    n, i = 0, 0
    while i < len(f):
        text = f.text(i)
        tk = tokens(strip_comment(text))
        if tk[:1] == ["factions"] and t.lower() in [x.rstrip(",").lower() for x in tk[1:]] and \
                new.lower() not in [x.rstrip(",").lower() for x in tk[1:]]:
            sep = ", " if "," in strip_comment(text) else (file_sep if len(tk) == 2 else " ")
            f.set(i, re.sub(word, lambda m: m.group(0) + sep + new, text, count=1, flags=re.I))
            n += 1
        else:
            m = re.match(r"^(\s*<Faction>\s*)(%s)(\s*</Faction>.*)$" % re.escape(t), text, re.I)
            if m and not any(re.match(r"^\s*<Faction>\s*%s\s*</Faction>" % re.escape(new), f.text(k), re.I)
                             for k in range(len(f))):
                f.insert(i + 1, [m.group(1) + _spelled_like(m.group(2), new) + m.group(3)])
                n += 1
                i += 1
        i += 1
    if n:
        plan.note(f, "%s joins %d list(s) beside %s (%s)" % (new, n, t, why))


def _xml_element_end(f, i, tag):
    """The line after the element opened on line i closes (<tag ...> ... </tag>; a self-closed one ends on i)."""
    if re.search(r"/>\s*$", strip_comment(f.text(i)) or f.text(i)):
        return i + 1
    depth = 0
    for j in range(i, len(f)):
        s = f.text(j)
        depth += len(re.findall(r"<%s[\s>]" % tag, s, re.I)) - len(re.findall(r"</%s\s*>" % tag, s, re.I))
        if depth <= 0 and j >= i:
            return j + 1
    return len(f)


def faction_xml(plan, path, why):
    """XML entries of the template copied for the new faction, each right after the template's:
    single-line `<Texture Faction="Scotland" .../>` / `<MeshAndTexture Faction=...>` (descr_banners_new.xml,
    names spelled like the file does; a banner texture only the template names gets a copy of its own when it is
    on disk), `<faction name="scotland"> ... </faction>` (descr_movies_tracks.xml) and `<faction> <name>scotland
    </name> ... </faction>` (a campaign's descr_faction_movies.xml)."""
    if not path:
        return
    t, new = plan.template, plan.new
    f = plan.edit(path)
    have_new = re.compile(r'(Faction|name)\s*=\s*"%s"|<name>\s*%s\s*</name>' % (re.escape(new), re.escape(new)), re.I)
    if any(have_new.search(f.text(k)) for k in range(len(f))):
        return                                                 # the new faction is there already
    n, copies, i = 0, 0, 0
    while i < len(f):
        text = f.text(i)
        m = re.search(r'(Faction|name)(\s*=\s*")(%s)(")' % re.escape(t), text, re.I)
        start = None
        if m:
            tag = re.match(r"\s*<(\w+)", text)
            start, tag = i, (tag.group(1) if tag else "")
        elif re.match(r"^\s*<name>\s*%s\s*</name>" % re.escape(t), text, re.I):
            k = i - 1
            while k >= 0 and not re.match(r"^\s*<faction\s*>", f.text(k), re.I):
                k -= 1
            if k >= 0:
                start, tag = k, "faction"
        if start is None or not tag:
            i += 1
            continue
        end = _xml_element_end(f, start, tag)
        block = [f.text(k) for k in range(start, end)]
        out = []
        for line in block:
            line = re.sub(r'((?:Faction|name)\s*=\s*")(%s)(")' % re.escape(t),
                          lambda mm: mm.group(1) + _spelled_like(mm.group(2), new) + mm.group(3), line, flags=re.I)
            line = re.sub(r"(<name>\s*)(%s)(\s*</name>)" % re.escape(t),
                          lambda mm: mm.group(1) + _spelled_like(mm.group(2), new) + mm.group(3), line, flags=re.I)
            line, c = _own_xml_pictures(plan, line)
            copies += c
            out.append(line)
        f.insert(end, out)
        n += 1
        i = end + len(out)
    if n:
        plan.note(f, "%d entr%s of %s copied for %s (%s)%s" % (n, "y" if n == 1 else "ies", t, new, why,
                  "; %d picture(s) copied as its own" % copies if copies else ""))
    else:
        plan.warn(f, "no entry for %s - nothing copied (%s)" % (t, why))


def _own_xml_pictures(plan, line):
    """A copied banner line's texture paths named after the template: the new faction gets its own copy of each
    file that is on disk (Faction_banner_scotland.texture -> Faction_banner_brittany.texture). (line, copies)."""
    t, new, mod = plan.template, plan.new, plan.mod
    planned = {os.path.normcase(os.path.abspath(d)) for _, d in plan.copies}
    count = 0

    def one(m):
        nonlocal count
        ref = m.group(2)
        if not re.search(r"(?i)(^|[^a-z0-9])%s([^a-z0-9]|$)" % re.escape(t), ref.replace("\\", "/").split("/")[-1]):
            return m.group(0)
        got = next((g for g in (picture_file(d, ref) for d in mod.roots()) if g), None)
        if not got:
            return m.group(0)                                  # not on disk (packed): the template's stays
        own = own_picture_ref(ref, t, new)
        sep = "\\" if "\\" in ref else "/"
        own = own.replace("/", sep)
        dst = os.path.join(os.path.dirname(got[1]), own.replace("\\", "/").split("/")[-1])
        if os.path.normcase(os.path.abspath(dst)) not in planned and not os.path.exists(dst):
            plan.copy(got[1], dst)
            count += 1
        return m.group(1) + own + m.group(3)
    line = re.sub(r'((?:DiffuseMap|TranslucencyMap)\s*=\s*")([^"]+)(")', one, line)
    return line, count


def medieval_lists(plan, campaign):
    """Medieval II files that name every faction: battle banners, voice accents, one-liners, faction movies and
    music (vanilla names every faction in each; a faction left out has no banner in battle, no voice, no music)."""
    mod = plan.mod
    faction_xml(plan, mod.file("banners_xml"), "battle banners")
    faction_lists(plan, mod.file("accents"), "voice accent")
    faction_lists(plan, mod.file("sounds_db"), "one-liners")
    # descr_movies_tracks.xml not copied: the template's voice track and subtitles over the intro / outro movies
    # (scottish_intro_Subtitle_Timing); a faction it does not name plays them plain (MovieTrackDB::Resolve finds none)
    movies = mod.campaign_file(campaign, "descr_faction_movies.xml")
    faction_xml(plan, movies, "faction movies")
    own_xml_movies(plan, movies)
    faction_lists(plan, mod.campaign_file(campaign, "descr_sounds_music_types.txt"), "campaign music")


RE_MOVIE_TAG = re.compile(r"^(\s*<(intro|victory|defeat|death)>\s*)([^<]*?)(\s*</\2>.*)$", re.I)


def own_xml_movies(plan, path):
    """descr_faction_movies.xml: a movie of the template's alone (scotland_win.bik) in the new faction's copy becomes
    the one other factions share (minor_win.bik), else empty - own_movie as for Rome's descr_sm_factions."""
    if not path:
        return
    t, new = plan.template, plan.new
    f = plan.edit(path)
    blocks, cur = [], None
    for i in range(len(f)):
        m = re.match(r"^\s*<name>\s*([^<\s]+)\s*</name>", f.text(i), re.I)
        if m:
            cur = (m.group(1).lower(), [])
            blocks.append(cur)
            continue
        mm = RE_MOVIE_TAG.match(f.text(i))
        if mm and cur:
            cur[1].append((i, mm))
    users = {}
    for name, tags in blocks:
        if name == new.lower():
            continue                                    # its own copy (just made) shares nothing yet
        for _, mm in tags:
            users.setdefault((mm.group(2).lower() + "_movie", mm.group(3).lower()), (set(), mm.group(3)))[0].add(name)
    for name, tags in blocks:
        if name != new.lower():
            continue
        for i, mm in tags:
            own = own_movie(mm.group(2).lower() + "_movie", mm.group(3), t.lower(), users)
            if own != mm.group(3):
                f.set(i, mm.group(1) + own + mm.group(4))
                plan.note(f, "%s: %s is %s's own - %s" % (new, mm.group(3), t, ("'%s', as other factions" % own)
                                                         if own else "no movie (left empty)"))


def lookup_keys(plan):
    """lookup_campaign_descriptions.txt (vanilla RTW): one campaign-description
    key per line. The new faction's keys go right after the template's."""
    path = plan.mod.file("lookup_descr")
    if not path:
        return
    t, new = plan.template.upper(), plan.new.upper()
    f = plan.edit(path)
    have = {tokens(l)[0].upper() for l in f.texts() if tokens(l)}
    word = re.compile(r"(?<![A-Z0-9])%s(?![A-Z0-9])" % re.escape(t))
    n, i = 0, 0
    while i < len(f):
        tk = tokens(f.text(i))
        if len(tk) == 1 and word.search(tk[0].upper()):
            key = word.sub(new, tk[0].upper())
            if key not in have:
                f.insert_raw(i + 1, [f.raw[i].replace(tk[0], key, 1)])
                have.add(key)
                n += 1
                i += 1
        i += 1
    # the chosen campaign's keys, when the template's are under a front end name
    camp = getattr(plan, "campaign", None)
    if camp:
        src = description_key(plan.template, camp, have)
        for suffix in ("_TITLE", "_DESCR"):
            key = "%s_%s%s" % (camp.upper(), new, suffix)
            if key in have:
                continue
            at = next((i + 1 for i in range(len(f)) if tokens(f.text(i))[:1] == [src + suffix]), len(f))
            f.insert(at, [key])
            have.add(key)
            n += 1
    if n:
        plan.note(f, "%d campaign description key(s) listed for %s" % (n, plan.new))


# The front end names some vanilla factions its own way in the campaign
# description keys ({IMPERIAL_CAMPAIGN_GAUL_DESCR} for gauls).
FE_NAMES = {"romans_julii": "JULII", "romans_brutii": "BRUTII", "romans_scipii": "SCIPII",
            "romans_senate": "SENATE", "gauls": "GAUL", "britons": "BRITANNIA", "germans": "GERMANIA"}


# Rome's short names: shared.txt's {ST_...} strings, at fixed places (the engine's SHARED_TEXT_ENUM: ST_JULII ...
# ST_SLAVES) - only the original factions have one, under the front end's own names for the Roman houses
ST_NAMES = {"romans_julii": "JULII", "romans_brutii": "BRUTII", "romans_scipii": "SCIPII", "romans_senate": "SENATE",
            "slave": "SLAVES"}


def short_key(faction):
    """The {ST_...} key of the faction's short name (Rome)."""
    return "ST_" + ST_NAMES.get(faction.lower(), faction.upper())


def description_key(faction, campaign, keys=()):
    """The campaign-screen key the game reads for a faction: <CAMPAIGN>_<NAME>,
    with the front end's own name for the vanilla factions that have one."""
    camp = campaign.replace("\\", "/").split("/")[-1].upper()     # a custom campaign: its own folder's name
    own = "%s_%s" % (camp, faction.upper())
    fe = FE_NAMES.get(faction)
    if fe and own + "_DESCR" not in keys and "%s_%s_DESCR" % (camp, fe) in keys:
        return "%s_%s" % (camp, fe)
    return own


def campaign_description(plan, campaign):
    """Make sure campaign_descriptions.txt has the new faction's title and full
    description for this campaign, even when the template's are under a front
    end name that text_strings() could not match."""
    path = next((p for p in plan.mod.text_files()
                 if os.path.basename(p).lower() == "campaign_descriptions.txt"), None)
    if not path:
        return
    f = plan.edit(path)
    keys = {}
    for i, l in enumerate(f.texts()):
        m = RE_KEY.match(l)
        if m:
            keys[m.group(2).upper()] = i
    new_key = "%s_%s" % (campaign.replace("\\", "/").split("/")[-1].upper(), plan.new.upper())
    src = description_key(plan.template, campaign, keys)
    added = []
    for suffix in ("_TITLE", "_DESCR"):
        if new_key + suffix in keys:
            continue
        if suffix == "_TITLE":
            value = plan.opts.get("display_name") or ""
        else:
            value = (plan.opts.get("long_description") or "").replace("\n", "\\n")
        more = []
        if not value and src + suffix in keys:
            k = keys[src + suffix]
            value = RE_KEY.match(f.text(k)).group(3)[1:].strip()
            more = [f.text(x) for x in range(k + 1, entry_end(f.texts(), k))]
            if suffix == "_DESCR" or is_prose(value, more):       # the template's story: never the new faction's
                value, more = plain_text(new_key + suffix, plan), []
        if not value:
            continue
        at = entry_end(f.texts(), keys[src + suffix]) if src + suffix in keys else len(f)
        lines = ["{%s%s}\t%s" % (new_key, suffix, value)] + more
        f.insert(at, lines)
        keys = {k: (v + len(lines) if v >= at else v) for k, v in keys.items()}
        keys[new_key + suffix] = at
        added.append(new_key + suffix)
    if added:
        plan.note(f, "campaign screen strings for %s: %s" % (campaign, ", ".join(added)))
