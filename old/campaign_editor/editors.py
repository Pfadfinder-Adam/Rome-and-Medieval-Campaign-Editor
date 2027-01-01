# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The unit and building editors' data side: a unit's block of
export_descr_unit.txt and a building chain's block of export_descr_buildings.txt
as fields (one line = one field: its key and the rest), changed in place with
each line's own layout kept; and pictures imported into the place the game
reads them from, in the format the mod's own pictures have.

    type             roman hastati          <- a unit block starts at 'type'
    dictionary       roman_hastati
    stat_cost        1, 400, 170, 60, 70, 400

    building core_building                  <- a chain; its levels, requirements
    {                                          and capabilities nest in braces
        levels governors_house governors_villa ...
"""

import io
import os
import re

from .textio import strip_comment, tokens

# ---------------------------------------------------------------------------
# Blocks and fields
# ---------------------------------------------------------------------------


class Field:
    def __init__(self, line, key, value, depth):
        self.line = line          # the line in the file
        self.key = key
        self.value = value        # the text after the key (comments left out)
        self.depth = depth        # brace depth (buildings), 0 for units


def unit_blocks(f):
    """[(type, first line, end line)] of export_descr_unit.txt. Worked out once while the file's text stays the same
    (Recolour asked it once per unit of the faction - seconds on a big mod's file); the list is the caller's own."""
    from .textio import parsed_once
    return list(parsed_once(_unit_blocks, f))


def _unit_blocks(f):
    out = []
    texts = f.texts()
    for i, text in enumerate(texts):
        if "type" not in text:                      # no 'type' word: no block starts here
            continue
        t = tokens(text)
        if t[:1] == ["type"]:
            if out:
                out[-1][2] = i
            out.append([" ".join(strip_comment(text).split()[1:]), i, len(texts)])
    return [tuple(b) for b in out]


def building_blocks(f):
    """[(chain, first line, end line)] of export_descr_buildings.txt: from
    'building <name>' to the brace that closes it. Worked out once while the file's text stays the same; the list is
    the caller's own."""
    from .textio import parsed_once
    return list(parsed_once(_building_blocks, f))


def _building_blocks(f):
    out, depth, cur = [], 0, None
    for i, text in enumerate(f.texts()):
        code = strip_comment(text)
        if depth == 0:
            t = code.split()
            if t[:1] == ["building"] and len(t) > 1:
                cur = [t[1], i, None]
        if "{" in code or "}" in code:
            depth += code.count("{") - code.count("}")
            if cur and depth <= 0 and i > cur[1] and "}" in code:
                cur[2] = i + 1
                out.append(tuple(cur))
                cur, depth = None, 0
    return out


# what a chain is for, by the words in its name (vanilla and HLR names; the rest is 'other')
CHAIN_GROUPS = (("guild", ("guild", "chapter_house")),
                ("temple", ("temple", "shrine", "church", "mosque", "cathedral", "abbey", "religi")),
                ("economy", ("market", "farm", "road", "mine", "caravan", "trade", "smith", "hinterland",
                             "tavern", "merchant", "bank", "sewer", "health", "bath", "paved")),
                ("military", ("barracks", "equestrian", "missiles", "siege", "stables", "range", "military",
                              "cannon", "gun", "tower", "port", "shipwright", "dock", "academy", "tourney")),
                ("walls and core", ("core", "defenses", "wall", "castle", "citadel")),
                ("culture and law", ("academic", "amphitheat", "theatre", "law", "university", "school",
                                     "brothel", "arena", "palace", "library", "hall", "music")))


def chain_group(name):
    n = name.lower()
    for group, words in CHAIN_GROUPS:
        if any(w in n for w in words):
            return group
    return "other"


def block_facets(f, kind, block):
    """What the editors' lists sort and filter by. A unit: {'owners', 'category',
    'class', 'mercenary', 'general'}; a building chain: {'factions' (None = everyone),
    'recruits', 'group'}."""
    name, a, b = block
    if kind == "unit":
        out = {"owners": [], "category": "", "class": "", "mercenary": False, "general": False}
        for i in range(a, b):
            t = strip_comment(f.text(i)).split(None, 1)
            if not t:
                continue
            rest = t[1].strip() if len(t) > 1 else ""
            if t[0] == "ownership":
                out["owners"] = [x for x in rest.replace(",", " ").split() if x]
            elif t[0] in ("category", "class"):
                out[t[0]] = rest
            elif t[0] == "attributes":
                attrs = [x.strip() for x in rest.split(",")]
                out["mercenary"] = "mercenary_unit" in attrs
                out["general"] = any(x.startswith("general_unit") for x in attrs)
        return out
    from .roster import factions_in, recruit_of, RECRUITING
    facs, everyone, recruits = set(), False, False
    for lv in chain_tree(f, a, b)["levels"]:
        names = factions_in(f.text(lv["head"]))
        if names is None or "all" in names:
            everyone = True
        else:
            facs.update(names)
    for i in range(a, b):
        if recruit_of(f.text(i), RECRUITING):
            recruits = True
            break
    return {"factions": None if everyone else sorted(facs), "recruits": recruits, "group": chain_group(name)}


def chain_tree(f, start, end):
    """The shape of a building chain's block [start, end):
    {'levels_line': i, 'levels': [{'name', 'head', 'open', 'close',
     'capability': (open, close) or None, 'upgrades': (open, close) or None}]}
    - 'head' is the '<level> requires ...' line, open/close its braces' lines.
    Braces inside one line ('factions { a, b, }') do not count."""
    out = {"levels_line": None, "levels": []}
    stack = []                     # [(key, head line, open line)]
    key, key_line = None, None
    names = []
    for i in range(start, end):
        code = RE_INLINE.sub("", strip_comment(f.text(i)))
        s = code.strip()
        word = s.replace("{", " ").replace("}", " ").split()
        if word:
            key, key_line = word[0], i
            if key == "levels" and out["levels_line"] is None:
                out["levels_line"] = i
                names = word[1:]
        for ch in code:
            if ch == "{":
                stack.append((key, key_line, i))
            elif ch == "}" and stack:
                k, head, op = stack.pop()
                depth = len(stack)
                if depth == 2 and k in names:
                    lv = {"name": k, "head": head, "open": op, "close": i, "capability": None, "upgrades": None}
                    lv.update(out.pop("_inner", {}))
                    out["levels"].append(lv)
                elif depth == 3 and k in ("capability", "upgrades"):
                    out.setdefault("_inner", {})[k] = (op, i)
    out.pop("_inner", None)
    return out


RE_INLINE = re.compile(r"\{[^{}]*\}")      # a list closed on its own line


def fields(f, start, end):
    """[Field] of the lines [start, end): every line with a key (not braces or
    comments alone)."""
    out, depth = [], 0
    for i in range(start, end):
        code = strip_comment(f.text(i))
        s = code.strip()
        if s and s not in ("{", "}"):
            key, _, rest = s.partition(" ")
            if "\t" in key:
                key, _, more = key.partition("\t")
                rest = (more + " " + rest).strip()
            out.append(Field(i, key, rest.strip(), max(depth, 0)))
        depth += code.count("{") - code.count("}")
    return out


def replace_texts(f, start, end, new_texts):
    """Lines [start, end) of f become new_texts (as typed in the editor's notepad): every line typed as it was keeps
    its own raw bytes (its ending too), a new or changed one gets the file's usual ending; the file's very last
    line ('' after the last line end) stays as it is - so a block written back unchanged is byte for byte the same."""
    import difflib
    old_raw = f.raw[start:end]
    old = [r[:-1] if r.endswith("\r") else r for r in old_raw]
    new = list(new_texts)
    last = end == len(f.raw) and old_raw and old_raw[-1] == "" and new and new[-1] == ""
    out = [None] * len(new)
    # the same lines at both ends taken first (a typed change touches a few lines of thousands), the rest compared
    p = 0
    while p < min(len(old), len(new)) and old[p] == new[p]:
        p += 1
    q = 0
    while q < min(len(old), len(new)) - p and old[-1 - q] == new[-1 - q]:
        q += 1
    out[:p] = old_raw[:p]
    if q:
        out[len(new) - q:] = old_raw[len(old) - q:]
    mid_old, mid_new = old[p:len(old) - q], new[p:len(new) - q]
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, mid_old, mid_new, autojunk=False).get_opcodes():
        if tag == "equal":
            out[p + j1:p + j2] = old_raw[p + i1:p + i2]
        else:
            for j in range(j1, j2):
                out[p + j] = f.make(mid_new[j])
    if last:
        out[-1] = ""
    f.raw[start:end] = out
    return f


def set_value(text, value):
    """A line with the text after its key replaced; the indent, the gap after the
    key and a comment at the end are kept."""
    body, sep, comment = text.partition(";")
    indent = body[:len(body) - len(body.lstrip())]
    rest = body.lstrip()
    key_end = 0
    while key_end < len(rest) and not rest[key_end].isspace():
        key_end += 1
    key = rest[:key_end]
    gap_end = key_end
    while gap_end < len(rest) and rest[gap_end].isspace():
        gap_end += 1
    gap = rest[key_end:gap_end] or "\t"
    tail = body[len(body.rstrip()):] if sep else ""
    return indent + key + gap + value + tail + sep + comment


def apply_fields(plan, path, changes, what):
    """changes = {line: new value}: those lines of the file get the new text after
    their key. what: for the notes ('unit roman hastati')."""
    if not changes:
        return
    f = plan.edit(path)
    for line, value in sorted(changes.items()):
        line = int(line)
        old = f.text(line)
        new = set_value(old, value.strip())
        if new != old:
            f.set(line, new)
            plan.note(f, "%s: %s -> %s" % (what, " ".join(strip_comment(old).split()),
                                           " ".join(strip_comment(new).split())))


# ---------------------------------------------------------------------------
# Pictures
# ---------------------------------------------------------------------------

def tga_info(path):
    """(width, height, bits per pixel) from a TGA header, or None."""
    try:
        with open(path, "rb") as fh:
            h = fh.read(18)
        if len(h) < 18:
            return None
        return h[12] | (h[13] << 8), h[14] | (h[15] << 8), h[16]
    except OSError:
        return None


def sample_size(folder, pattern_end, limit=40):
    """The most common (width, height, bpp) of the TGA pictures under folder whose
    names end with pattern_end - what the mod's own pictures of that kind are."""
    seen = {}
    n = 0
    for dirpath, _, files in os.walk(folder):
        for name in files:
            if name.lower().endswith(pattern_end):
                info = tga_info(os.path.join(dirpath, name))
                if info:
                    seen[info] = seen.get(info, 0) + 1
                    n += 1
                    if n >= limit:
                        break
        if n >= limit:
            break
    return max(seen, key=seen.get) if seen else None


def tga_bytes(src, size=None):
    """src (PNG, JPG, TGA... any picture Pillow reads) as an uncompressed 32-bit TGA,
    resized to size (width, height) if given - a (width, height, bits) of tga_info / sample_size is fine too."""
    from PIL import Image
    im = Image.open(src).convert("RGBA")
    size = tuple(size)[:2] if size else None
    if size and im.size != size:
        im = im.resize(tuple(size), Image.LANCZOS)
    out = io.BytesIO()
    im.save(out, format="TGA", rle=False, orientation=-1)      # bottom-up, like the game's own
    return out.getvalue()


def unit_picture_targets(mod, dictionary, factions, info=False):
    """Where a unit's card (or info picture) goes: ui/units/<f>/#<dict>.tga or
    ui/unit_info/<f>/<dict>_info.tga for each faction folder."""
    folder = os.path.join(mod.data, "ui", "unit_info" if info else "units")
    name = ("%s_info.tga" if info else "#%s.tga") % dictionary
    return [os.path.join(folder, f, name) for f in factions]


def queue_import(imports, src, targets, size):
    """imports [(src, targets, size)] with src waiting for targets: an older import keeps the places it still has
    (a picture for one faction takes only that faction's place out of an 'all owners' one)."""
    taken = set(targets)
    kept = [(s, [t for t in ts if t not in taken], z) for s, ts, z in imports]
    return [k for k in kept if k[1]] + [(src, list(targets), size)]


def unit_picture_need(mod, info=False):
    """(w, h, bpp) of the mod's own unit cards / info pictures (vanilla: 48 x 64 cards)."""
    for folder in mod.dirs("ui/" + ("unit_info" if info else "units")):     # the mod's, else the game's
        got = sample_size(folder, "_info.tga" if info else ".tga")
        if got:
            return got
    return None


def building_picture_target(mod, culture, level, constructed=False):
    """ui/<culture>/buildings/#<culture>_<level>[_constructed].tga."""
    return os.path.join(mod.data, "ui", culture, "buildings",
                        "#%s_%s%s.tga" % (culture, level, "_constructed" if constructed else ""))


def building_picture_need(mod, culture, constructed=False):
    end = "_constructed.tga" if constructed else ".tga"
    for folder in mod.dirs("ui/%s/buildings" % culture) + mod.dirs("ui"):   # the mod's, else the game's
        got = sample_size(folder, end)
        if got:
            return got
    return None


def import_picture(plan, src, targets, size=None):
    """The picture src written to every target path (a TGA in the given size)."""
    data = tga_bytes(src, size)
    for t in targets:
        plan.binary(t, data)
        plan.notes.append((plan.mod.rel(t), "picture from %s%s" % (
            os.path.basename(src), " (%d x %d)" % tuple(size)[:2] if size else "")))


# ---------------------------------------------------------------------------
# New units and buildings, copied from one there is
# ---------------------------------------------------------------------------
def _text_file(mod, name):
    return mod.text_file(name)


def _bin_texts(mod, name):
    """{key as spelled: text} of Medieval II's compiled <name>.strings.bin the game reads when there is no <name>
    (its own data keeps only the .bin); {} when there is none."""
    from .strtables import read_strings_bin
    for folder in mod.text_dirs():
        for n in os.listdir(folder):
            if n.lower() == name.lower() + ".strings.bin":
                with open(os.path.join(folder, n), "rb") as fh:
                    return read_strings_bin(fh.read())
    return {}


def copy_text_entries(plan, path, renames):
    """In a string table: every entry whose key is one of renames (old -> new, keys
    without braces, any case) copied under the new key right after the old one's
    whole entry. Returns the number of entries copied."""
    from .clone import entry_end_in
    if not path:
        return 0
    f = plan.edit(path)
    low = {k.lower(): v for k, v in renames.items()}
    n, i = 0, 0
    while i < len(f.raw):
        text = f.text(i)
        s = text.lstrip()
        if s.startswith("{") and "}" in s:
            key = s[1:s.index("}")]
            new = low.get(key.lower())
            if new:
                end = entry_end_in(f, i)
                lines = [text.replace("{" + key + "}", "{" + new + "}", 1)] + [f.text(k) for k in range(i + 1, end)]
                f.insert(end, lines)
                n += 1
                i = end + len(lines)
                continue
        i += 1
    if n:
        plan.note(f, "%d string(s) copied" % n)
    return n


def set_text_values(plan, path, values):
    """In a string table: the value of each key of values ({key: text}, any case) set to its text, the key's
    own spelling and the gap after it kept; a text of several lines is written over several lines (a value runs
    until the next {KEY} - the tables' own way). A key the table lacks is added at its end."""
    from .clone import entry_end_in
    values = {k: v for k, v in values.items() if v is not None}
    if not path or not values:
        return
    f = plan.edit(path)
    low = {k.lower(): (k, v) for k, v in values.items()}
    done, gap = set(), "\t"
    i = 0
    while i < len(f.raw):
        s = f.text(i).lstrip()
        if s.startswith("{") and "}" in s:
            key = s[1:s.index("}")]
            rest = s[s.index("}") + 1:]
            own = rest[:len(rest) - len(rest.lstrip())]
            gap = own or gap
            hit = low.get(key.lower())
            if hit:
                end = entry_end_in(f, i)
                head = f.text(i)[:f.text(i).index("}") + 1]
                parts = hit[1].split("\n")
                f.raw[i:end] = [f.make(x) for x in [head + own + parts[0]] + parts[1:]]
                done.add(key.lower())
                i += 1
                continue
        i += 1
    new = [k for k in low if k not in done]
    if new:
        lines = []
        for k in new:
            parts = low[k][1].split("\n")
            lines += ["{%s}%s%s" % (low[k][0], gap, parts[0])] + parts[1:]
        f.insert(len(f.raw), lines)
    plan.note(f, "text of %s" % ", ".join(sorted(v[0] for v in low.values())))


def write_new_record(plan, kind, src, new, d):
    """One New unit / New building of the step-by-step window (gui_newrecord.op: source, new name, details) into
    plan: made from nothing (fromnothing) or a copy; a unit's own files (d['own']: textures {'*' or faction:
    picture}, attach, meshes, name) put on its model after it (models.own_files - the window's 'Your own files')."""
    if d.get("nothing") and kind == "building":
        from . import fromnothing as FN
        FN.new_building(plan, d["nothing"], new, d["levels"], d["factions"], d["numbers"], d["castle"],
                        d["units"], d["chain_name"], d["pictures"])
    elif d.get("nothing"):
        from . import fromnothing as FN
        FN.new_unit(plan, d["nothing"], new, d["dict"], d["owners"], d["model"], d["mount"], d["values"],
                    d["texts"], d["pictures"], d["recruit"])
    elif kind == "unit":
        copy_unit(plan, src, new, d["dict"], d["recruit"], texts=d.get("texts"), owners=d.get("owners"),
                  values=d.get("values"), pictures=d.get("pictures"))
    else:
        copy_building(plan, src, new, d["levels"], texts=d.get("texts"), factions=d.get("factions"),
                      pictures=d.get("pictures"))
    own = d.get("own") or {}
    if kind == "unit" and (own.get("tex") or own.get("attach") or own.get("meshes")):
        from .models import own_files
        own_files(plan, new, "soldier", 0, textures=own.get("tex"), attach=own.get("attach"),
                  meshes=own.get("meshes"), name=own.get("name"))


def copy_unit(plan, src_type, new_type, new_dict, recruit=True, texts=None, owners=None, values=None, pictures=None):
    """A new unit: the block of src_type copied after it under new_type and new_dict,
    its names and descriptions (export_units.txt) and cards copied to the new
    dictionary name, and - with recruit - a recruit line next to each of the old
    unit's in export_descr_buildings.txt. The step-by-step New unit window also gives: texts {'name',
    'descr', 'descr_short'} (what players read), owners [factions or cultures] (its ownership line),
    values {key: value} for the copied block's lines (soldier, stat_cost ...) and pictures {'card' |
    'info': a picture file} put in the size the mod's own cards have."""
    mod = plan.mod
    new_type, new_dict = " ".join(new_type.split()), new_dict.strip()
    if not new_type or not new_dict or " " in new_dict:
        raise ValueError("a new unit needs a type and a dictionary name without spaces")
    edu = mod.file("edu")
    f = plan.edit(edu)
    blocks = unit_blocks(f)
    if any(b[0].lower() == new_type.lower() for b in blocks):
        raise ValueError("a unit '%s' exists already" % new_type)
    src = next((b for b in blocks if b[0] == src_type), None)
    if src is None:
        raise ValueError("no unit '%s' in export_descr_unit.txt" % src_type)
    old_dict = None
    lines = []
    for i in range(src[1], src[2]):
        t = tokens(f.text(i))
        if t[:1] == ["dictionary"] and len(t) > 1:
            old_dict = t[1]
            lines.append(set_value(f.text(i), new_dict))
        elif t[:1] == ["type"]:
            lines.append(set_value(f.text(i), new_type))
        else:
            lines.append(f.text(i))
    for b in blocks:
        if old_dict and any([w.lower() for w in tokens(f.text(i))[:2]] == ["dictionary", new_dict.lower()]
                           for i in range(b[1], b[2])):    # its cards are files: Windows reads them in any case
            raise ValueError("the dictionary name '%s' is taken by %s" % (new_dict, b[0]))
    vals = dict(values or {})
    if owners:
        vals["ownership"] = ", ".join(owners)
    seen = set()
    for i, text in enumerate(lines):
        t = tokens(text)
        if t and t[0] in vals and t[0] not in seen and t[0] not in ("type", "dictionary"):
            lines[i] = set_value(text, vals[t[0]])
            seen.add(t[0])
    for key in vals:
        if key not in seen and key not in ("type", "dictionary"):
            plan.warn(f, "%s has no '%s' line to set - left out" % (src_type, key))
    while lines and not lines[-1].strip():
        lines.pop()
    at = src[2]
    f.insert(at, lines + [""])
    plan.note(f, "unit %s copied from %s (dictionary %s)" % (new_type, src_type, new_dict))
    txt = _text_file(mod, "export_units.txt")
    bin_texts = {}          # Medieval II's game keeps only export_units.txt.strings.bin: a .txt is made from it
    if old_dict:
        renames = {old_dict: new_dict, old_dict + "_descr": new_dict + "_descr",
                   old_dict + "_descr_short": new_dict + "_descr_short"}
        if txt:
            copy_text_entries(plan, txt, renames)
        else:
            have = {k.lower(): v for k, v in _bin_texts(mod, "export_units.txt").items()}
            bin_texts = {n: have[o.lower()] for o, n in renames.items() if o.lower() in have}
        for sub, pattern in (("units", "#%s.tga"), ("unit_info", "%s_info.tga")):
            for fac, _ in mod.listing("ui/" + sub):             # the mod's folders and the game's under it
                srcp = mod.find("ui/%s/%s/%s" % (sub, fac, pattern % old_dict))       # the card in either
                if srcp:
                    plan.copy(srcp, os.path.join(mod.data, "ui", sub, fac, pattern % new_dict))
    given = {new_dict: (texts or {}).get("name"), new_dict + "_descr": (texts or {}).get("descr"),
             new_dict + "_descr_short": (texts or {}).get("descr_short")}
    if txt and texts:
        set_text_values(plan, txt, given)
    elif not txt:
        bin_texts.update({k: v for k, v in given.items() if v is not None})
        if bin_texts:
            from .strtables import write_texts
            write_texts(plan, "export_units.txt", bin_texts)
    if owners:                                      # the new owners' battle textures and card folders
        from .models import give_unit_textures
        give_unit_textures(plan, new_type, owners)
        facs = dict(mod.factions())
        for sub, pattern in (("units", "#%s.tga"), ("unit_info", "%s_info.tga")):
            made = [(a, d) for a, d in plan.copies if os.path.basename(d).lower() == (pattern % new_dict).lower()]
            if not made:
                continue
            for fac in owners:
                if fac in facs and not any(os.path.basename(os.path.dirname(d)).lower() == fac.lower()
                                           for _, d in made):
                    plan.copy(made[0][0], os.path.join(mod.data, "ui", sub, fac, pattern % new_dict))
    for which, pic in (pictures or {}).items():
        if not pic:
            continue
        info = which == "info"
        name = (("%s_info.tga" if info else "#%s.tga") % new_dict).lower()
        targets = [d for _, d in plan.copies if os.path.basename(d).lower() == name]
        if not targets:
            targets = unit_picture_targets(mod, new_dict, [o for o in (owners or []) if o in dict(mod.factions())],
                                           info)
        plan.copies = [(a, d) for a, d in plan.copies if d not in targets]
        import_picture(plan, pic, targets, unit_picture_need(mod, info))
    if recruit and mod.file("edb"):
        from .roster import recruit_of
        e = plan.edit(mod.file("edb"))
        n, i = 0, 0
        q = '"%s"' % src_type
        while i < len(e.raw):
            text = e.text(i)
            if (recruit_of(text) or ("", ""))[1] == src_type:
                e.insert(i + 1, [_owners_only(text.replace(q, '"%s"' % new_type, 1), owners, mod)])
                n += 1
                i += 2
                continue
            i += 1
        if n:
            plan.note(e, "%s recruited where %s is (%d line(s))" % (new_type, src_type, n))


def _owners_only(text, owners, mod):
    """A recruit line copied for a new unit, its factions list narrowed to the unit's owners (factions, or cultures
    standing for theirs): the game stops on a line letting in a faction the unit's ownership does not ('Settlement
    recruitment availability included unit ... but the faction is spain and the unit ownership does not allow
    this'). A list keeps the names it shares with the owners, else gets the owners; a line with no list gets one."""
    if not owners:
        return text
    from .roster import factions_in, with_factions
    now = factions_in(text)
    cultures = {}
    for fac, _ in mod.factions():
        try:
            cultures.setdefault(mod.culture(fac), set()).add(fac)
        except Exception:
            pass
    own = set(owners) | {f for o in owners for f in cultures.get(o, ())}
    if now is None:
        code, sep, comment = text.partition(";")
        return "%s requires factions { %s}%s%s" % (code.rstrip(), "".join("%s, " % n for n in owners),
                                                   (" " + sep) if sep else "", comment)
    keep = [n for n in now if n in own or n in owners]
    return with_factions(text, keep or list(owners))


def renamed_chain_lines(src_lines, src_chain, new_chain, level_names):
    """A chain block's lines with the chain and its levels renamed ({old level: new}) where they are names: the
    'building', 'levels' and 'upgrades' lines, each level's own head, and the lines inside an upgrades list. Other
    lines (a requires naming another chain, a recruit line) stay as they are. Used by copy_building and by moving a
    chain into another mod (packs.import_buildings)."""
    import re
    words = dict(level_names)
    words[src_chain] = new_chain

    def swap(text):
        # a level name may hold '+' or '-' (grain+1): it is one word
        return re.sub(r"(?<![A-Za-z0-9_+\-])[A-Za-z0-9_+\-]+(?![A-Za-z0-9_+\-])",
                      lambda m: words.get(m.group(0), m.group(0)), text)
    lines = []
    for text in src_lines:
        code = strip_comment(text).strip()
        head = code.split()[:1]
        if head in (["building"], ["levels"], ["upgrades"]) or (head and head[0] in level_names) or \
                (lines and strip_comment(lines[-1]).strip().split()[:1] == ["upgrades"]) or \
                (head and all(w in level_names for w in code.split())):
            lines.append(swap(text))
        else:
            lines.append(text)
    return lines


def copy_building(plan, src_chain, new_chain, level_names, texts=None, factions=None, pictures=None):
    """A new building chain: src_chain's block copied under new_chain with its levels
    renamed by level_names {old: new} (in 'levels', their own blocks and 'upgrades'),
    their names and descriptions (export_buildings.txt, every key made of a level name)
    and pictures (ui/<culture>/buildings/#<culture>_<level>[_constructed].tga). The step-by-step New building
    window also gives: texts {new level: {'name', 'desc', 'desc_short'}}, factions [who may build every
    level: factions or cultures] and pictures {new level: a picture file, or {'pic': file, 'constructed': file}}."""
    import re
    from .roster import factions_groups, with_factions
    mod = plan.mod
    edb = mod.file("edb")
    f = plan.edit(edb)
    blocks = building_blocks(f)
    if any(b[0] == new_chain for b in blocks):
        raise ValueError("a building chain '%s' exists already" % new_chain)
    src = next((b for b in blocks if b[0] == src_chain), None)
    if src is None:
        raise ValueError("no building chain '%s'" % src_chain)
    taken = set()
    for b in blocks:
        for fd in fields(f, b[1], b[2]):
            if fd.key == "levels":
                taken.update(fd.value.split())
    for old, new in level_names.items():
        if not re.match(r"^[A-Za-z0-9_]+$", new or ""):
            raise ValueError("level name '%s': letters, digits and _ only" % new)
        if new in taken:
            raise ValueError("a level '%s' exists already" % new)
    lines = renamed_chain_lines([f.text(i) for i in range(src[1], src[2])], src_chain, new_chain, level_names)
    new_levels = set(level_names.values())
    if factions:
        for i, text in enumerate(lines):
            head = strip_comment(text).strip().split()[:1]
            if head and head[0] in new_levels and "requires" in text:
                groups = factions_groups(text)
                if len(groups) == 1:
                    lines[i] = with_factions(text, list(factions))
                elif len(groups) > 1:
                    plan.warn(f, "%s: its requires line has %d factions groups (REX) - left as it is, change "
                                 "it in Buildings" % (head[0], len(groups)))
    f.insert(src[2], [""] + lines)
    plan.note(f, "building %s copied from %s: levels %s" % (
        new_chain, src_chain, ", ".join("%s -> %s" % kv for kv in level_names.items())))
    path = _text_file(mod, "export_buildings.txt")
    keys = {}
    # Medieval II's game keeps only export_buildings.txt.strings.bin: its texts go into a .txt made from it, in
    # one write at the end (bin_vals)
    entries = None if path else _bin_texts(mod, "export_buildings.txt")
    bin_vals = {}
    for k in ([s.lstrip()[1:s.lstrip().index("}")] for s in mod.load(path).texts()
               if s.lstrip().startswith("{") and "}" in s.lstrip()] if path else list(entries)):
        for old, new in level_names.items():
            if k.lower() == old.lower() or k.lower().startswith(old.lower() + "_"):
                keys[k] = new + k[len(old):]
        if k.lower() == src_chain.lower() + "_name":      # the chain's own name ({market_name}): the
            keys[k] = new_chain + "_name"                    # game asks for it ('localised string ...')
    if path:
        copy_text_entries(plan, path, keys)
    else:
        bin_vals = {new: entries[k] for k, new in keys.items()}
    if new_chain + "_name" not in keys.values():
        # the source had none: the game still asks for it and shows 'Placeholder string' without (report
        # a report) - the first level's name, else the chain's own words
        first = next(iter(level_names.values()), None)
        shown = ((texts or {}).get(first) or {}).get("name") if first else None
        name = {new_chain + "_name": shown or new_chain.replace("_", " ").title()}
        if path:
            from .strtables import write_texts
            write_texts(plan, "export_buildings.txt", name)
        else:
            bin_vals.update(name)
    # the pictures of every culture folder the mod or the game's data under it holds (a mod folder keeps only
    # what it changes); the copies go into the mod
    cultures = [c for c, _ in mod.listing("ui") if mod.dirs("ui/%s/buildings" % c)]
    listing = {c: {n.lower(): p for n, p in mod.listing("ui/%s/buildings" % c)} for c in cultures}
    if cultures:
        from .buildings import BuildingPictures
        # the names the game looks the level's pictures up by: the level's own, then its descr_ui_buildings.txt
        # name (Rome's temple_of_battle_shrine -> #roman_shrine.tga) - under the long name alone a copy found none and
        # the game showed its generic picture in the construction and chain windows (the user)
        bp_names = BuildingPictures(mod).names

        def card(old, tail, cult):
            """The level's picture for this culture: its own, else one of another culture's - in its folder first
            (Barbarian Invasion's nomad folder holds barbarian and hun pictures), then in the others' folders."""
            for name in bp_names(old):
                own = listing[cult].get(("#%s_%s%s" % (cult, name, tail)).lower())
                if own:
                    return own
            for name in bp_names(old):
                for c2 in [cult] + [c for c in cultures if c != cult]:
                    for c3 in cultures:
                        p = listing[c2].get(("#%s_%s%s" % (c3, name, tail)).lower())
                        if p:
                            return p
            return None
        for cult in cultures:
            folder = os.path.join(mod.data, "ui", cult, "buildings")
            smalls = {n.lower(): p for n, p in mod.listing("ui/%s/buildings/construction" % cult)}
            for old, new in level_names.items():
                for tail in (".tga", "_constructed.tga"):
                    src = card(old, tail, cult)
                    if src:
                        plan.copy(src, os.path.join(folder, "#%s_%s%s" % (cult, new, tail)))
                got = next((smalls[k] for k in (("#%s_%s.tga" % (cult, n)).lower() for n in bp_names(old))
                            if k in smalls), None)
                if got:                                     # the construction queue's small pictures (both games)
                    plan.copy(got, os.path.join(folder, os.path.basename(os.path.dirname(got)),
                                                "#%s_%s.tga" % (cult, new)))
    if texts:
        # a level's name and description, and every culture's / faction's own copy of them (<level>_<culture>,
        # <level>_<culture>_desc ...): the game shows the most specific one, so all say the new text
        tpath = _text_file(mod, "export_buildings.txt")
        made = set(keys.values())
        vals = {}
        for lvl, t in texts.items():
            for k in {lvl} | {k for k in made if k.lower().startswith(lvl.lower() + "_")}:
                low = k.lower()
                if low.endswith("_desc_short"):
                    vals[k] = t.get("desc_short")
                elif low.endswith("_desc"):
                    vals[k] = t.get("desc")
                else:
                    vals[k] = t.get("name")
            vals.setdefault(lvl + "_desc", t.get("desc"))
            vals.setdefault(lvl + "_desc_short", t.get("desc_short"))
        if tpath:
            set_text_values(plan, tpath, vals)
        else:
            bin_vals.update({k: v for k, v in vals.items() if v is not None})
    if bin_vals:
        from .strtables import write_texts
        write_texts(plan, "export_buildings.txt", bin_vals)
    # pictures {level: file} (the picture in the town) or {level: {'pic': file, 'constructed': file}}
    for lvl, given in (pictures or {}).items():
        pair = given if isinstance(given, dict) else {"pic": given}
        for built, pic in ((False, pair.get("pic")), (True, pair.get("constructed"))):
            if not pic:
                continue
            tail = "_constructed.tga" if built else ".tga"
            names = {("#%s_%s%s" % (c, lvl, tail)).lower() for c in cultures}
            targets = [d for _, d in plan.copies if os.path.basename(d).lower() in names]
            if not targets:
                targets = [building_picture_target(mod, c, lvl, built) for c in cultures]
            plan.copies = [(a, d) for a, d in plan.copies if d not in targets]
            for t in targets:
                cult = os.path.basename(os.path.dirname(os.path.dirname(t)))
                import_picture(plan, pic, [t], building_picture_need(mod, cult, built))
                smalls = mod.dirs("ui/%s/buildings/construction" % cult)
                if not built and smalls:                                # its small one in the construction queue
                    to = os.path.join(os.path.dirname(t), os.path.basename(smalls[0]), os.path.basename(t))
                    plan.copies = [(a, d) for a, d in plan.copies if d != to]
                    import_picture(plan, pic, [to], sample_size(smalls[0], ".tga") or (64, 51))


# ---------------------------------------------------------------------------
# Lines added and removed, and what a change drags along
# ---------------------------------------------------------------------------
# lines that hold a block together: never removed by hand
FIXED_UNIT = {"type", "dictionary"}
FIXED_BUILDING = {"building", "levels", "capability", "upgrades"}
PLACES = ("capability", "upgrades", "level")


def _indent(f, a, b):
    """The indent of the lines inside braces opened on line a and closed on line b."""
    for i in range(a + 1, b):
        s = strip_comment(f.text(i))
        if s.strip() and s.strip() not in ("{", "}"):
            return s[:len(s) - len(s.lstrip())]
    close = f.text(b)
    lead = close[:len(close) - len(close.lstrip())]
    return lead + ("\t" if "\t" in lead else "    ")


def line_place(f, kind, block, place=None, level=None, key=None):
    """(position, [lines]) for a new line in a unit block or a building chain:
    position = the line it goes before; lines = a function text -> the lines to
    insert (with a capability / upgrades block around it when the level has none)."""
    name, a, b = block
    if kind == "unit":
        last = same = None
        for i in range(a, b):
            if strip_comment(f.text(i)).strip():
                last = i
                if key and tokens(f.text(i))[:1] == [key]:
                    same = i                       # next to the lines of its kind (officer, officer...)
        at = (same if same is not None else last if last is not None else a) + 1
        ind = f.text(a)[:len(f.text(a)) - len(f.text(a).lstrip())]
        return at, lambda text: [ind + text]
    tree = chain_tree(f, a, b)
    lv = next((x for x in tree["levels"] if x["name"] == level), None)
    if lv is None:
        raise ValueError("no level %s in %s" % (level, name))
    if place in ("capability", "upgrades"):
        if lv[place]:
            op, cl = lv[place]
            ind = _indent(f, op, cl)
            return cl, lambda text: [ind + text]
        ind = _indent(f, lv["open"], lv["close"])
        inner = ind + ("\t" if "\t" in ind else "    ")
        at = lv["open"] + 1 if place == "capability" else lv["close"]
        return at, lambda text: [ind + place, ind + "{", inner + text, ind + "}"]
    ind = _indent(f, lv["open"], lv["close"])
    at = lv["close"]
    if lv["upgrades"]:                    # before 'upgrades', where the level's own lines are
        at = lv["upgrades"][0]
        if tokens(f.text(at))[:1] != ["upgrades"] and tokens(f.text(at - 1))[:1] == ["upgrades"]:
            at -= 1
    return at, lambda text: [ind + text]


def removable(kind, fd, tree=None, required=()):
    """Why a field's line may not be removed, or None. required: the keys every unit
    (every building level) of the mod has - the game expects them."""
    fixed = FIXED_UNIT if kind == "unit" else FIXED_BUILDING
    if fd.key in fixed:
        return "%s holds the block together" % fd.key
    if tree and any(lv["head"] == fd.line for lv in tree["levels"]):
        return "a level's own line - remove the level from 'levels' by copying the chain instead"
    if fd.key in required and (kind == "unit" or fd.depth == 3):
        return "every %s has a '%s' line" % ("unit" if kind == "unit" else "building level", fd.key)
    return None


def required_keys(f, kind):
    """The keys every unit block has (kind 'unit'), or every building level has on its
    own (not inside capability / upgrades)."""
    sets = []
    if kind == "unit":
        for _, a, b in unit_blocks(f):
            sets.append({fd.key for fd in fields(f, a, b)})
    else:
        for _, a, b in building_blocks(f):
            for lv in chain_tree(f, a, b)["levels"]:
                inner = set()
                for p in ("capability", "upgrades"):
                    if lv[p]:
                        inner.update(range(lv[p][0], lv[p][1] + 1))
                sets.append({tokens(f.text(i))[0] for i in range(lv["open"] + 1, lv["close"])
                             if i not in inner and tokens(f.text(i)) and tokens(f.text(i))[0] not in ("{", "}")})
    return set.intersection(*sets) if sets else set()


def restructure(plan, path, kind, adds, removes):
    """adds = [{'block': name, 'place', 'level', 'key', 'text'}], removes = [line] (lines
    of the file as it is on disk; field changes keep the line count). Every insert and
    removal is placed first, then done from the bottom up."""
    if not adds and not removes:
        return
    f = plan.edit(path)
    blocks = unit_blocks(f) if kind == "unit" else building_blocks(f)
    by = {b[0]: b for b in blocks}
    work = []                                   # (position, order, 'del' | lines)
    for n, op in enumerate(adds):
        blk = by.get(op["block"])
        if blk is None:
            raise ValueError("no %s %s" % (kind, op["block"]))
        at, make = line_place(f, kind, blk, op.get("place"), op.get("level"), op.get("key"))
        work.append((at, 1, n, make(op["text"].strip())))
        plan.note(f, "%s %s%s: + %s" % (kind, op["block"], "/" + op["level"] if op.get("level") else "",
                                         op["text"].strip()))
    for ln in sorted(set(removes)):
        work.append((ln, 0, 0, "del"))
        plan.note(f, "%s: - %s" % (_block_of(blocks, ln), " ".join(strip_comment(f.text(ln)).split())))
    # bottom first; at one position the removal before the inserts, inserts in the order given
    work.sort(key=lambda w: (-w[0], w[1], -w[2]))
    for at, _, _, what in work:
        if what == "del":
            f.delete(at, at + 1)
        else:
            f.insert(at, what)


def _block_of(blocks, line):
    return next(("%s" % b[0] for b in blocks if b[1] <= line < b[2]), "line %d" % (line + 1))


def keys_seen(f, kind, place=None):
    """{key: an example value} of the lines the mod has in that place: unit lines,
    capability lines (not recruit), or a level's own lines."""
    out = {}
    if kind == "unit":
        for i in range(len(f.raw)):
            s = strip_comment(f.text(i)).strip()
            if s:
                k, _, v = s.partition(" ") if " " in s else s.partition("\t")
                out.setdefault(k, v.strip())
        out.pop("type", None)
        from .unitattrs import ENGINE_KEYS           # keys the engine knows, even when no unit has one yet
        for k, (example, _) in ENGINE_KEYS.items():
            out.setdefault(k, example)
        return out
    for chain, a, b in building_blocks(f):
        for lv in chain_tree(f, a, b)["levels"]:
            if place == "capability" and lv["capability"]:
                rng = range(lv["capability"][0] + 1, lv["capability"][1])
            elif place == "level":
                inner = set()
                for p in ("capability", "upgrades"):
                    if lv[p]:
                        inner.update(range(lv[p][0] - 1, lv[p][1] + 1))
                rng = [i for i in range(lv["open"] + 1, lv["close"]) if i not in inner]
            else:
                continue
            for i in rng:
                s = strip_comment(f.text(i)).strip()
                if s and s not in ("{", "}"):
                    k, _, v = s.replace("\t", " ").partition(" ")
                    if k not in RECRUIT_KEYS:
                        out.setdefault(k, v.strip())
    return out


def conditions_seen(f):
    """The words that follow 'requires' / 'and' / 'or' / 'not' in the buildings file:
    what a requirement may name in this mod (factions, building_present_min_level,
    hidden_resource, marian_reforms...)."""
    seen = {}
    for l in f.texts():
        for m in re.finditer(r"\b(?:requires|and|or|not)\s+([a-z_]+)", strip_comment(l)):
            seen[m.group(1)] = seen.get(m.group(1), 0) + 1
    seen.pop("not", None)
    return sorted(seen, key=lambda k: -seen[k])


# ---- checks ----
RECRUIT_KEYS = ("recruit", "recruit_pool", "retrain", "retrain_pool")
RECRUIT_FORMS = {
    "recruit": 'a recruit line is: recruit "unit name" <experience> requires factions { ... }',
    "retrain": 'a retrain line (REX) is: retrain "unit name" <experience> requires factions { ... }',
    "recruit_pool": 'a recruit_pool line is: recruit_pool "unit name" <starting units> <new units a turn> '
                    '<most units> <experience> requires factions { ... }',
    "retrain_pool": 'a retrain_pool line (REX) is: retrain_pool "unit name" <starting units> <new units a turn> '
                    '<most units> <experience> requires factions { ... }'}


def _number(x):
    try:
        float(x)
        return True
    except ValueError:
        return False


def recruit_text(dialect, unit, exp, pool=("1", "0.5", "4"), retrain=False, factions=(), extra=""):
    """A recruit line in the file's own form: Rome 'recruit "u" exp', Medieval II
    'recruit_pool "u" start per_turn most exp'; retrain = REX's retrain-only key."""
    key = ("retrain" if retrain else "recruit") + ("_pool" if dialect == "pool" else "")
    t = '%s "%s"  %s' % (key, unit, ("%s   %s   %s  %s" % (tuple(pool) + (exp,))) if dialect == "pool" else exp)
    fs = [x for x in factions if x]
    if fs:
        t += "  requires factions { %s}" % "".join("%s, " % x for x in fs)
    extra = extra.strip()
    if extra:
        t += (" " if fs else "  requires ") + (extra if fs or not extra.startswith("and ") else extra[4:])
    return t
RE_PRESENT = re.compile(r"\bbuilding_present(?:_min_level)?\s+([A-Za-z0-9_]+)(?:\s+([A-Za-z0-9_+\-]+))?")


def check_text(mod, kind, text, chain=None, levels=()):
    """Problems of a line about to be written: a recruit line naming no unit, an
    upgrade to a level the chain has not, a requirement naming a building or a
    faction the mod has not. [(error?, message)]."""
    out = []
    s = strip_comment(text).strip()
    if not s:
        return [(True, "empty line")]
    if kind == "building":
        key = s.split()[0] if s.split() else ""
        if key in RECRUIT_KEYS:
            m = re.match(r'(\w+)\s+"([^"]+)"\s*(.*)$', s)
            nums = (m.group(3).split(" requires")[0].split() if m else [])
            if len(nums) >= 2 and nums[-2] == "bonus":       # the last number may be 'bonus N' (the engine reads both)
                nums = nums[:-2] + [nums[-1].lstrip("-")]
            pool = key.endswith("_pool")
            if not m:
                out.append((True, RECRUIT_FORMS[key]))
            else:
                units = unit_names(mod)
                if m.group(2) not in units:
                    close = [u for u in units if u.lower() == m.group(2).lower()]
                    out.append((True, "no unit '%s' in export_descr_unit.txt%s" % (
                        m.group(2), " (did you mean '%s'?)" % close[0] if close else "")))
                if len(nums) != (4 if pool else 1) or not all(_number(x) for x in nums):
                    out.append((True, RECRUIT_FORMS[key]))
                elif not nums[-1].isdigit():
                    out.append((True, "the experience (the last number before 'requires') must be a whole number (0-9)"))
        edb = mod.file("edb")
        chains = {}
        if edb:
            f = mod.load(edb)
            for c, a, b in building_blocks(f):
                chains[c] = [lv["name"] for lv in chain_tree(f, a, b)["levels"]]
        for m in RE_PRESENT.finditer(s):
            if m.group(1) not in chains:
                out.append((True, "no building chain '%s' - the game stops at loading the buildings (after 'not' "
                                  "too)" % m.group(1)))
            elif m.group(2) and "_min_level" in m.group(0) and m.group(2) not in chains[m.group(1)]:
                out.append((True, "%s has no level '%s' - the game stops at loading the buildings (after 'not' too)"
                            % (m.group(1), m.group(2))))
    if kind == "unit":
        from .edufields import NOTE, NOTE_ONLY
        key = s.split()[0] if s.split() else ""
        if key in NOTE_ONLY:
            out.append((True, NOTE % key))
    from .roster import factions_in
    names = factions_in(s)
    if names:
        known = {"all"} | {n for n, _ in mod.factions()} | {c for _, c in mod.factions() if c}
        bad = [n for n in names if n not in known]
        if bad:
            out.append((False, "not a faction or culture of this mod: %s" % ", ".join(bad)))
    return out


def unit_names(mod):
    edu = mod.file("edu")
    return [b[0] for b in unit_blocks(mod.load(edu))] if edu else []


# ---- what a rename drags along ----
def _unit_span(line):
    """(start, end) of the unit name in 'unit <name>[,] exp ...' lines (descr_strat,
    descr_mercenaries, descr_rebel_factions), or None."""
    m = re.match(r"^(\s*unit\s+)(.+?)(\s*,|\s+exp\s+\d|\s*;|\s*$)", line)
    return (m.end(1), m.end(2)) if m else None


RE_HORDE_UNIT = re.compile(r"^(\s*horde_unit\s+)([^;]*?)(\s*(?:;.*)?)$")


def _horde_lines(plan, name):
    """(the faction file in the plan, [line numbers]) of descr_sm_factions.txt's 'horde_unit <name>' lines (Rome: BI's
    hordes, Medieval II: the Mongols and Timurids). The game reads them while it reads the factions and stops there
    on a unit export_descr_unit.txt lacks ('horde unit type ... not found in unit_db')."""
    p = plan.mod.file("sm_factions")
    if not p:
        return None, []
    f = plan.edit(p)
    hits = []
    for i in range(len(f.raw)):
        m = RE_HORDE_UNIT.match(f.text(i))
        if m and m.group(2).strip().lower() == name.lower():
            hits.append(i)
    return f, hits


def rename_unit(plan, old, new):
    """A unit's type renamed: its recruit lines, the armies in every campaign's
    descr_strat, the mercenary pools, the rebels' lists and the hordes' horde_unit lines follow."""
    mod = plan.mod
    if new.lower() in {n.lower() for n in unit_names(mod)} and new.lower() != old.lower():
        raise ValueError("a unit '%s' exists already (the games read unit types in any case)" % new)
    edb = mod.file("edb")
    if edb:
        e = plan.edit(edb)
        n = 0
        from .roster import recruit_of
        for i in range(len(e.raw)):
            t = e.text(i)
            if (recruit_of(t) or ("", ""))[1].lower() == old.lower():     # the games read types in any case
                e.set(i, re.sub(r'"%s"' % re.escape(old), lambda m: '"%s"' % new, t, count=1, flags=re.I))
                n += 1
            elif (unit_limit_of(t) or "").lower() == old.lower():          # REX / M2EX: unit_limit <unit> N
                m = RE_UNIT_LIMIT.match(t)
                a, b = m.span(1) if m.group(1) is not None else m.span(2)
                word = ('"%s"' % new) if " " in new and m.group(1) is None else new
                e.set(i, t[:a] + word + t[b:])
                n += 1
        if n:
            plan.note(e, "recruit / unit_limit lines follow the new name %s (%d)" % (new, n))
    files = [mod.campaign_file(c, "descr_strat.txt") for c in mod.campaigns()] + \
        [mod.campaign_file(c, "descr_mercenaries.txt") for c in mod.campaigns()] + \
        [mod.find("descr_rebel_factions.txt")]    # a thin mod reads the game's (written as its own copy)
    seen = set()
    for p in files:
        if not p or not os.path.isfile(p) or p in seen:
            continue
        seen.add(p)
        f = plan.edit(p)
        n = 0
        for i in range(len(f.raw)):
            t = f.text(i)
            sp = _unit_span(t)
            if sp and t[sp[0]:sp[1]].strip().lower() == old.lower():
                f.set(i, t[:sp[0]] + new + t[sp[1]:])
                n += 1
        if n:
            plan.note(f, "%d line(s) follow the unit's new name %s" % (n, new))
    f, hits = _horde_lines(plan, old)
    for i in hits:
        m = RE_HORDE_UNIT.match(f.text(i))
        f.set(i, m.group(1) + new + m.group(3))
    if hits:
        plan.note(f, "%d horde line(s) follow the unit's new name %s" % (len(hits), new))


RE_UNIT_LIMIT = re.compile(r'^\s*unit_limit\s+(?:"([^"]*)"|(\S+))')


def unit_limit_of(line):
    """The unit an export_descr_buildings.txt `unit_limit <unit> N` line caps (REX / M2EX: a name with spaces in
    quotes), or None."""
    m = RE_UNIT_LIMIT.match(strip_comment(line))
    return (m.group(1) if m.group(1) is not None else m.group(2)) if m else None


def delete_unit(plan, name):
    """A unit taken out of the mod (#375 - 'every action has its opposite': New unit <-> Delete), with everything that
    names it: its block in export_descr_unit.txt, its recruit and unit_limit lines, its men in every campaign's armies and
    garrisons, the mercenary pools, the rebels' lists, the hordes' horde_unit lines, and its cards / description pictures in the mod's own folders
    when no other unit shows them. Its names in export_units.txt stay (nothing reads them; a unit made again with
    the same dictionary finds them). An army left with no unit is refused on Apply in plain words (the game stops
    reading the campaign there). -> the lines taken out."""
    mod = plan.mod
    edu = plan.edit(mod.file("edu"))
    blk = next((b for b in unit_blocks(edu) if b[0] == name), None)
    if blk is None:
        raise ValueError("no unit '%s' in export_descr_unit.txt" % name)
    dic = next((tokens(strip_comment(edu.text(i)))[1] for i in range(blk[1], blk[2])
                if tokens(strip_comment(edu.text(i)))[:1] == ["dictionary"]
                and len(tokens(strip_comment(edu.text(i)))) > 1), None)
    end = blk[2]
    while end > blk[1] + 1 and not edu.text(end - 1).strip():
        end -= 1                                     # the blank line before the next block stays
    edu.delete(blk[1], end)
    taken = end - blk[1]
    plan.note(edu, "unit %s taken out" % name)
    edb = mod.file("edb")
    if edb:
        from .roster import recruit_of
        e = plan.edit(edb)
        gone = [i for i in range(len(e.raw)) if (recruit_of(e.text(i)) or ("", ""))[1].lower() == name.lower()
                or (unit_limit_of(e.text(i)) or "").lower() == name.lower()]
        for i in reversed(gone):
            e.delete(i, i + 1)
        if gone:
            plan.note(e, "%d recruit / unit_limit line(s) of %s taken out" % (len(gone), name))
        taken += len(gone)
    files = [mod.campaign_file(c, "descr_strat.txt") for c in mod.campaigns()] + \
        [mod.campaign_file(c, "descr_mercenaries.txt") for c in mod.campaigns()] + \
        [mod.find("descr_rebel_factions.txt")]    # a thin mod reads the game's (written as its own copy)
    seen = set()
    for p in files:
        if not p or not os.path.isfile(p) or p in seen:
            continue
        seen.add(p)
        f = plan.edit(p)
        gone = []
        for i in range(len(f.raw)):
            t = f.text(i)
            sp = _unit_span(t)
            if sp and t[sp[0]:sp[1]].strip().lower() == name.lower():
                gone.append(i)
        for i in reversed(gone):
            f.delete(i, i + 1)
        if gone:
            plan.note(f, "%d line(s) of %s taken out" % (len(gone), name))
        taken += len(gone)
    f, hits = _horde_lines(plan, name)
    owners = set()
    for i in hits:
        head = next((tokens(f.text(k)) for k in range(i, -1, -1) if tokens(f.text(k))[:1] == ["faction"]), [])
        owners.add(head[1] if len(head) > 1 else "?")
    for i in reversed(hits):
        f.delete(i, i + 1)
    if hits:
        plan.note(f, "%d horde line(s) of %s taken out" % (len(hits), name))
        taken += len(hits)
        for fac in sorted(owners):
            blk = [k for k in range(len(f.raw)) if tokens(f.text(k))[:2] == ["faction", fac]]
            nxt = next((k for k in range(blk[0] + 1, len(f.raw)) if tokens(f.text(k))[:1] == ["faction"]),
                       len(f.raw)) if blk else 0
            if blk and not any(RE_HORDE_UNIT.match(f.text(k)) for k in range(blk[0], nxt)):
                plan.warn(f, "%s has no horde unit left - a horde of it gets no army; give it another in "
                             "descr_sm_factions.txt (horde_unit)" % fac)
    if dic and not any(dic == d for d in _dictionaries(edu)):
        from .moddata import _ci
        for sub, pattern in (("units", "#%s.tga"), ("unit_info", "%s_info.tga")):
            for fac, _ in mod.listing("ui/" + sub):
                for d in mod.dirs("ui/%s/%s" % (sub, fac)):
                    src = _ci(d, pattern % dic)
                    if src:
                        plan.delete(src, "the card of %s, a unit taken out" % name)
    return taken


def _dictionaries(f):
    """Every dictionary named in export_descr_unit.txt (as it is in the plan)."""
    return [tokens(strip_comment(f.text(i)))[1] for i in range(len(f.raw))
            if tokens(strip_comment(f.text(i)))[:1] == ["dictionary"] and len(tokens(strip_comment(f.text(i)))) > 1]


UNIT_TEXT_PARTS = (("", "name"), ("_descr_short", "short description"), ("_descr", "description"))


def rename_dictionary(plan, old, new):
    """A unit's dictionary renamed: its names and descriptions and its cards are
    copied under the new name (the old ones stay; nothing else reads them)."""
    mod = plan.mod
    renames = {old: new, old + "_descr": new + "_descr", old + "_descr_short": new + "_descr_short"}
    txt = _text_file(mod, "export_units.txt")
    if txt:
        copy_text_entries(plan, txt, renames)
    else:                       # Medieval II's compiled export_units.txt.strings.bin alone: a .txt made from it
        have = {k.lower(): v for k, v in _bin_texts(mod, "export_units.txt").items()}
        from .strtables import write_texts
        write_texts(plan, "export_units.txt", {n: have[o.lower()] for o, n in renames.items() if o.lower() in have})
    from .moddata import _ci
    for sub, pattern in (("units", "#%s.tga"), ("unit_info", "%s_info.tga")):
        for fac, _ in mod.listing("ui/" + sub):                     # the mod's folders and the game's under it
            have = [d for d in mod.dirs("ui/%s/%s" % (sub, fac))]
            src = next((p for p in (_ci(d, pattern % old) for d in have) if p), None)
            if src and not any(_ci(d, pattern % new) for d in have):
                plan.copy(src, os.path.join(mod.data, "ui", sub, fac, pattern % new))


# the chains the engine looks up by name when it reads export_descr_buildings.txt: without one it stops at loading
# ('Building descriptions must include 'port' building strand' - the buildings reader of each game)
ENGINE_CHAINS = {"rome": ("core_building", "defenses", "port_buildings"),
                 "medieval2": ("core_building", "core_castle_building", "port", "castle_port")}


def rename_chain(plan, old, new):
    """A building chain renamed: the towns' buildings in every campaign's descr_strat
    and the requirements naming it (building_present...) follow. A chain the engine needs by its name is refused."""
    mod = plan.mod
    from .limits import game_kind
    if old != new and old in ENGINE_CHAINS.get(game_kind(mod), ()):
        raise ValueError("the building chain '%s' keeps its name - the game looks for it by name and stops at loading "
                         "without it ('Building descriptions must include '%s' building strand')" % (old, old))
    e = plan.edit(mod.file("edb"))
    if any(b[0] == new for b in building_blocks(mod.load(mod.file("edb")))):   # the file as it is on disk
        raise ValueError("a building chain '%s' exists already" % new)
    rx = re.compile(r"(\bbuilding_present(?:_min_level)?\s+)%s\b" % re.escape(old))
    n = 0
    for i in range(len(e.raw)):
        t = e.text(i)
        if rx.search(t):
            e.set(i, rx.sub(lambda m: m.group(1) + new, t))
            n += 1
    if n:
        plan.note(e, "%d requirement(s) follow the chain's new name %s" % (n, new))
    for c in mod.campaigns():
        p = mod.campaign_file(c, "descr_strat.txt")
        if not p:
            continue
        f = plan.edit(p)
        k = 0
        for i in range(len(f.raw)):
            t = f.text(i)
            tk = tokens(t)
            if tk[:2] == ["type", old] and len(tk) > 2:
                f.set(i, re.sub(r"(\btype\s+)%s\b" % re.escape(old), lambda m: m.group(1) + new, t, count=1))
                k += 1
        if k:
            plan.note(f, "%d town building(s) follow the chain's new name %s" % (k, new))


# ---- how many lines of a key a place may hold ----
def _place_lines(f, kind, block, place=None, level=None):
    """The line numbers of one place: a unit block, or a building level's capability,
    upgrades or own lines."""
    name, a, b = block
    if kind == "unit":
        return range(a, b)
    lv = next((x for x in chain_tree(f, a, b)["levels"] if x["name"] == level), None)
    if lv is None:
        return []
    if place in ("capability", "upgrades"):
        return range(lv[place][0] + 1, lv[place][1]) if lv[place] else []
    inner = set()
    for p in ("capability", "upgrades"):
        if lv[p]:
            inner.update(range(lv[p][0] - 1, lv[p][1] + 1))
    return [i for i in range(lv["open"] + 1, lv["close"]) if i not in inner]


def _count(f, lines, upgrades=False):
    n = {}
    for i in lines:
        t = tokens(f.text(i))
        if t and t[0] not in ("{", "}"):
            k = "(level)" if upgrades else t[0]
            n[k] = n.get(k, 0) + 1
    return n


def line_limits(f, kind):
    """{place: {key: the most lines of that key one unit (one building level's place)
    of the mod has}} - which keys the mod uses and whether it repeats them (room_for).
    Places: None for units; 'capability', 'upgrades' (key '(level)'), 'level'."""
    out = {}

    def keep(place, counts):
        d = out.setdefault(place, {})
        for k, v in counts.items():
            d[k] = max(d.get(k, 0), v)
    if kind == "unit":
        for blk in unit_blocks(f):
            keep(None, _count(f, _place_lines(f, kind, blk)))
        return out
    for blk in building_blocks(f):
        for lv in chain_tree(f, blk[1], blk[2])["levels"]:
            for place in ("capability", "upgrades", "level"):
                keep(place, _count(f, _place_lines(f, kind, blk, place, lv["name"]), place == "upgrades"))
    return out


# How many lines of a key a place may get (the user: no cap of our own - "we removed it once already"):
# - a key the mod never uses there (and the engine does not know) is refused - most likely a typo;
# - a key that is one line wherever the mod has it (category, class, soldier, recruit_priority_offset...) stays one
#   line: a second one is a broken file, not more of the thing;
# - a key the mod repeats somewhere (officer, recruit lines, bonuses, upgrades) takes any number, except the
#   original exes' own caps below - and those only when no REX / M2EX runs the game (limits.lifted).
LIST_KEYS = {"recruit", "recruit_pool", "retrain", "retrain_pool"}       # repeatable even where the mod has one
GAME_CAPS = {("unit", "officer"): 3}      # the game's own cap: MAX_UNIT_OFFICERS 3 (both games)


def room_for(f, kind, block, place, level, key, limits, pending=0, mod=None):
    """None when one more line of key fits in that place, else why not."""
    place_key = None if kind == "unit" else place
    k = "(level)" if place == "upgrades" else key
    most = (limits.get(place_key) or {}).get(k, 0)
    if kind == "unit":
        from .unitattrs import ENGINE_KEYS
        if k in ENGINE_KEYS:
            most = max(most, 1)
    repeatable = most >= 2 or k == "(level)" or (key in LIST_KEYS and most)
    have = _count(f, _place_lines(f, kind, block, place, level), place == "upgrades").get(k, 0) + pending
    if not most:
        return "no %s in this mod has a '%s' line%s - not a key this mod uses there" % (
            "unit" if kind == "unit" else "building level", k, "" if kind == "unit" else " in its %s" % place)
    if not repeatable:
        return "'%s' is one line only (every %s of the mod has at most one)" % (
            k, "unit" if kind == "unit" else "building level") if have >= 1 else None
    cap = GAME_CAPS.get((kind, k))
    if cap and have >= cap:
        from .limits import engine_of
        if not (mod is not None and engine_of(mod)):   # REX keeps 9, M2EX 3, the rest ignored (Check mod files says so)
            return "the original game takes at most %d '%s' lines - more stops it (REX / M2EX not found beside the " \
                   "game; REX keeps 9 and M2EX 3, the rest ignored)" % (cap, k)
    return None


TEXT_PARTS = (("", "name"), ("_desc_short", "short description"), ("_desc", "description"))


def level_text_suffixes(mod, level):
    """The suffixes a building level's texts have in export_buildings.txt: '' (its plain texts) and every culture or
    faction it has a text of its own for ({<level>_<suffix>}, {..._desc}, {..._desc_short}) - both games."""
    path = _text_file(mod, "export_buildings.txt")
    out = {""}
    if not path:
        return [""]
    low = level.lower() + "_"
    for t in mod.load(path).texts():
        s = t.lstrip()
        if not (s.startswith("{") and "}" in s):
            continue
        k = s[1:s.index("}")].lower()
        if not k.startswith(low):
            continue
        rest = k[len(low):]
        for end in ("_desc_short", "_desc"):
            if rest.endswith(end):
                rest = rest[:-len(end)]
                break
        if rest in ("desc", "desc_short"):
            continue
        out.add(rest)
    return sorted(out)


# Texts the games keep for a level a culture never builds (the plain key): shown as stand-ins, never as real texts
STAND_INS = ("DO NOT TRANSLATE", "should never appear on screen")


def level_names(mod, level):
    """[(suffix, name)] of a building level in export_buildings.txt: its own name and
    the names for a culture or a faction ({<level>_<culture or faction>}, e.g. Shrine to
    Ares for greek) - the game shows the one for the faction, else its culture, else
    the plain one."""
    path = _text_file(mod, "export_buildings.txt")
    if not path:
        return []
    out = []
    low = level.lower()
    for t in mod.load(path).texts():
        s = t.lstrip()
        if not (s.startswith("{") and "}" in s):
            continue
        key = s[1:s.index("}")]
        k = key.lower()
        if k == low or (k.startswith(low + "_") and not k.endswith("_desc") and not k.endswith("_desc_short")):
            suffix = key[len(level) + 1:] or "(plain)"
            name = s[s.index("}") + 1:].strip()
            if name and "_" not in suffix.strip("()"):
                out.append((suffix, name))
    return out
