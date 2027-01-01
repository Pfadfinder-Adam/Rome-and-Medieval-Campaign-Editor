# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Bring a faction from another mod (New faction > 'From another mod...'): the faction of the other mod made a faction
of this one, both games (Rome <-> Rome, Barbarian Invasion, REX mods; Medieval II <-> Medieval II).

How: the new faction is made the New faction way (build.build, clone.py)
on a faction of this mod of the same culture - its 'frame', so every file that lists factions gets a line of the
new one the way this mod writes them - and then what is the brought faction's own is laid over it:
- its colours, culture (when this mod has it), and the names players read (the window's fields, filled from it);
- its own units (export_descr_unit 'ownership' naming it): one this mod has with the very same lines is shared
  (the new faction added to its ownership), any other comes with its models, textures, cards, sounds and recruit
  lines (packs.collect / import_pack - Bring units);
- its characters' names (descr_names.txt and the names' texts);
- its campaign-map figures' textures (descr_model_strat.txt) where this mod has the same figure;
- its pictures (Art: buttons, symbols, banners, loading logo) - each into the place the frame's copy took.
What does not come (said in the plan): its towns and armies (the maps differ - picked on the map as for any new
faction), scripts and events naming it, traits only it has, a culture this mod lacks (the frame's is kept)."""

import os
import re

from .packs import _data_rel
from .textio import strip_comment, tokens


def factions(src):
    """[(faction, culture)] of the other mod (not the rebels)."""
    return [(n, c) for n, c in src.factions() if n != "slave"]


def frame_of(mod, culture, prefer=None):
    """The faction of this mod the new one is made on: prefer when given and here, else the first of the same
    culture, else the first faction (not the rebels)."""
    have = [(n, c) for n, c in mod.factions() if n != "slave"]
    names = [n for n, _ in have]
    if prefer in names:
        return prefer
    return next((n for n, c in have if c == culture), names[0] if names else None)


def window_fields(src, campaign, faction):
    """What the New faction window takes from the brought faction: names players read, colours, culture, its AI,
    its leader's and heir's titles, money, religion, victory conditions (the tester: the template's
    stayed in the window)."""
    from .build import template_display
    from .edit import read_faction
    out = {}
    try:
        out.update(template_display(src, faction, campaign))
    except Exception:
        pass
    try:
        now = read_faction(src, campaign, faction)
        out["primary_colour"] = now.get("primary_colour")
        out["secondary_colour"] = now.get("secondary_colour")
        for k in ("description", "long_description", "leader_title", "heir_title", "religion", "denari", "ai"):
            if now.get(k):
                out[k] = now[k]
    except Exception:
        pass
    try:
        from .wincond import read as read_wins
        got = read_wins(src, campaign).get(faction)
        if got:
            out["victory"] = got
    except Exception:
        pass
    try:
        out["culture"] = src.culture(faction)
    except Exception:
        pass
    try:                                                # its leader and heir (the rest of the family comes on Apply)
        import re as _re
        from .strat import Strat
        ss = Strat(src.load(src.campaign_file(campaign, "descr_strat.txt")))
        for c in ss.faction(faction).characters:
            if c.role in ("leader", "heir") and c.named and c.role not in out:
                m = _re.search(r"\bage\s+(\d+)", ss.lines[c.start])
                out[c.role] = {"name": c.name, "age": int(m.group(1)) if m else 30}
    except Exception:
        pass
    return out


def own_units(src, faction):
    """[unit type] of the other mod's units whose ownership names the faction itself (not its culture: units of a
    culture come with the culture)."""
    from .packs import type_blocks, _block_lines, _values
    path = src.file("edu")
    if not path:
        return []
    f = src.load(path)
    out = []
    for name, span in type_blocks(f).items():
        owners = [x.strip() for v in _values(_block_lines(f, span), "ownership") for x in v]
        owners = [o for part in owners for o in re.split(r"[\s,]+", part) if o]
        if faction in owners:
            out.append(name)
    return out


# the export_descr_unit lines that list factions (the engine reads 'ownership' and every 'era N' line as faction /
# culture lists) - a unit of another mod is the same unit when it differs only there, whoever owns it
FACTION_LISTS = ("ownership", "era")


def _same_unit(a, b):
    """Two EDU blocks alike but for the factions they list (ownership, era - a mod's own faction is in no other
    mod's lists; comments, spacing)."""
    def norm(lines):
        return [strip_comment(x).split() for x in lines if strip_comment(x).strip() and
                tokens(x)[:1] not in [[k] for k in FACTION_LISTS]]
    return norm(a) == norm(b)


def _with_faction(line, new):
    """A faction-list line ('ownership a, b' / 'era 0 a, b,') with new at its end - its trailing comma, its comment
    kept."""
    code = strip_comment(line)
    rest = line[len(code):]
    body = code.rstrip()
    tail = code[len(body):]
    if body.endswith(","):
        body = body + " " + new + ","
    else:
        body = body + ", " + new
    return body + (tail if rest else "") + rest


def _era_numbers(lines, faction):
    """The era numbers of a unit block whose 'era N' line names the faction."""
    out = []
    for x in lines:
        t = tokens(x)
        if len(t) > 2 and t[0] == "era" and faction in t[2:]:
            out.append(t[1])
    return out


def bring_units(plan, src, faction, new):
    """The brought faction's own units into plan.mod for new: shared where this mod has the very same unit,
    brought (with everything it needs) where not. -> (shared, brought, {its unit: the name it has here})."""
    from . import packs
    from .packs import type_blocks, _block_lines
    mod = plan.mod
    want = own_units(src, faction)
    if not want:
        return [], [], {}
    sf = src.load(src.file("edu"))
    sblocks = type_blocks(sf)
    edu = plan.edit(mod.file("edu"))
    tblocks = type_blocks(edu)
    shared, bring = [], []
    for u in want:
        if u in tblocks and _same_unit(_block_lines(sf, sblocks[u]), _block_lines(edu, tblocks[u])):
            shared.append(u)
        else:
            bring.append(u)
    for u in shared:                                    # the same unit: the new faction owns it too
        a, b = tblocks[u]
        eras = set(_era_numbers(_block_lines(sf, sblocks[u]), faction))   # and in the eras the other mod gave it
        for i in range(a, b):
            t = tokens(edu.text(i))
            if new in t:
                continue
            if t[:1] == ["ownership"] or (t[:1] == ["era"] and len(t) > 1 and t[1] in eras):
                edu.set(i, _with_faction(edu.text(i), new))
    if shared:
        plan.note(edu, "%s owns %d unit(s) this mod has just as %s has them: %s" % (
            new, len(shared), faction, ", ".join(shared)))
    names = {u: u for u in shared}
    if bring:
        manifest, files = packs.collect(src, bring)
        got = packs.plan_names(mod, manifest)          # a name this mod has already: a free one
        packs.import_pack(plan, manifest, files, [new], names=got)
        names.update({old: t for old, (t, _) in got.items()})
        plan.note(None, "%d unit(s) of %s brought with their models, cards and recruit lines: %s" % (
            len(bring), faction, ", ".join(bring)))
    return shared, bring, names


# the descr_model_battle lines a faction names (its men's own textures, weapons and far-away sprite)
BATTLE_FACTION_KEYS = ("texture", "texture_attachments", "model_sprite")


def _bring_file(plan, src, ref):
    """The file a line of the other mod names, copied into this mod when this mod has none there (its own or its
    game's). One the other mod does not have on disk either stays named as it is (its game reads it from its packs,
    or goes without it, as the other mod does)."""
    from .packs import _on_disk
    got = _on_disk(src, ref)
    if not got or _on_disk(plan.mod, got[0]):
        return
    rel, path = got
    dst = os.path.join(plan.mod.data, *rel.split("/"))
    if not _queued(plan, path, dst):
        plan.copy(path, dst)


def bring_battle_textures(plan, src, faction, new):
    """The new faction's men in battle in the brought faction's own textures, not its frame's: every battle model
    this mod and the other one both have (the same meshes) gets new's texture entries as the other mod gives the
    faction (Medieval II's battle_models.modeldb; descr_model_battle.txt in both games) - the files this mod lacks
    come along. Before, its shared units wore the frame's colours (Scots in English surcoats). -> models changed."""
    return _modeldb_textures(plan, src, faction, new) + _text_battle_textures(plan, src, faction, new)


def _modeldb_textures(plan, src, faction, new):
    from . import modeldb as MD
    if MD.text_source(plan.mod):
        return 0                                        # M2EX reads descr_model_battle.txt (done below)
    sp, _ = MD.find(src)
    tp, dst = MD.find(plan.mod)
    if not sp or not tp:
        return 0
    try:
        theirs = MD.load(sp)
        db = MD._db_in_plan(plan, tp, dst)
    except (OSError, ValueError):
        return 0
    low, n = faction.lower(), 0
    for m in db.models:
        o = theirs.model(m.name)
        if o is None or [x[0].lower() for x in o.lods] != [x[0].lower() for x in m.lods]:
            continue                                    # another model of that name: not the same men
        done = False
        for key in ("textures", "attach"):
            rows = [r for r in getattr(o, key) if r[0].lower() == low]
            if not rows:
                continue
            for x in {x for r in rows for x in r[1:] if x and "/" in x}:
                _bring_file(plan, src, x)
            mine = getattr(m, key)
            want = [[new] + list(r[1:]) for r in rows]
            if [r for r in mine if r[0] == new] != want:
                setattr(m, key, [r for r in mine if r[0] != new] + want)
                done = True
        n += done
    if n:
        plan.binary(dst, db.dump().encode("latin-1"))
        plan.notes.append((plan.mod.rel(dst), "%d battle model(s): %s's men in %s's own textures" % (n, new, faction)))
    return n


def _battle_blocks(f):
    """{model type (lower): (first line, end)} of descr_model_battle.txt."""
    out, cur = {}, None
    for i in range(len(f)):
        t = tokens(f.text(i))
        if t[:1] == ["type"] and len(t) > 1:
            if cur:
                out[cur[0]] = (cur[1], i)
            cur = (" ".join(t[1:]).lower(), i)
    if cur:
        out[cur[0]] = (cur[1], len(f))
    return out


def _battle_slot(f, a, b, key):
    """Where a faction's line of this kind goes in the model block a..b of descr_model_battle.txt: after the block's
    last line of the same kind; a model_sprite with none yet after the last model_flexi line (before model_tri), a
    texture line after the last texture line, else before the first model line."""
    kinds = [(tokens(f.text(i))[:1] or [""])[0] for i in range(a, b)]

    def after_last(test):
        return next((a + k + 1 for k in range(len(kinds) - 1, -1, -1) if test(kinds[k])), None)
    at = after_last(lambda k: k == key)
    if at is not None:
        return at
    if key == "model_sprite":
        at = after_last(lambda k: k.startswith("model_flexi"))
        if at is not None:
            return at
        return next((a + k for k, w in enumerate(kinds) if w == "model_tri"), b)
    at = after_last(lambda k: k in ("texture", "texture_attachments"))
    if at is not None:
        return at
    return next((a + k for k, w in enumerate(kinds) if w.startswith("model")), b)


def _text_battle_textures(plan, src, faction, new):
    from .packs import _rebase_line, game_kind
    tp, sp = plan.mod.file("model_battle"), src.file("model_battle")
    if not tp or not sp:
        return 0
    f, theirs = plan.edit(tp), src.load(sp)
    game = game_kind(plan.mod)
    tb, sb = _battle_blocks(f), _battle_blocks(theirs)

    def own(lines, who):
        return [x for x in lines if tokens(x)[:1] and tokens(x)[0] in BATTLE_FACTION_KEYS and tokens(x)[1:2] == [who]]

    def body(lines):                                    # the model without the lines naming factions
        return [strip_comment(x).split() for x in lines if strip_comment(x).strip() and not (
            tokens(x)[0] in BATTLE_FACTION_KEYS and len(tokens(x)) > 2)]
    n = 0
    for name in sorted(tb, key=lambda k: -tb[k][0]):    # from the end: line numbers above stay
        if name not in sb:
            continue
        a, b = tb[name]
        mine = [f.text(i) for i in range(a, b)]
        got = [theirs.text(i) for i in range(*sb[name])]
        rows = own(got, faction)
        if not rows or body(mine) != body([x for x in got]):
            continue
        for ref in {r for x in rows for r in re.findall(r"[^,\s]+", strip_comment(x)) if "/" in r}:
            _bring_file(plan, src, ref)
        want = [_rebase_line(re.sub(r"^(\s*\S+\s+)%s(?![\w])" % re.escape(faction), lambda m: m.group(1) + new, x,
                                    count=1), game) for x in rows]
        old = [i for i in range(a, b) if f.text(i) in own(mine, new)]
        if [f.text(i) for i in old] == want:
            continue
        if not any(tokens(f.text(i))[:1] and tokens(f.text(i))[0] in BATTLE_FACTION_KEYS for i in range(a, b)):
            continue
        for i in reversed(old):                         # the frame's copies go
            f.delete(i, i + 1)
        b -= len(old)
        for x in want:                                  # each line among the lines of its own kind: the engine
            f.insert(_battle_slot(f, a, b, tokens(x)[0]), [x])   # reads a model's lines in groups - a model_sprite
            b += 1                                      # among the texture lines closed Rome before its menu
        n += 1
    if n:
        plan.note(f, "%d battle model(s): %s's men in %s's own textures" % (n, new, faction))
    return n


def recruit_owned(plan, new, shared):
    """The recruit lines as the units new owns: the units it shares with this mod are recruited where this mod
    recruits them (they were owned, never trained), and the lines it got from its frame for the frame's own units
    (clone.edb_factions; their ownership was not given - a brought faction owns its own) let it go - Medieval II stops
    at a town whose building recruits a unit the faction's ownership does not allow ('Settlement
    recruitment availability included unit'), Rome lists them as warnings."""
    from . import roster as R
    for u in shared:
        R.give_unit(plan, new, u)
    edu_p, edb_p = plan.mod.file("edu"), plan.mod.file("edb")
    if not edu_p or not edb_p:
        return
    edu, e = plan.edit(edu_p), plan.edit(edb_p)
    owned = {b[0].lower() for b in R._edu_blocks(edu) if new in R.ownership(edu, b)}
    gone = set()
    for i, unit, _, _ in reversed(R.recruit_lines(e, R.RECRUIT_KEYS)):
        names = R.factions_in(e.text(i))
        if not names or new not in names or unit.lower() in owned:
            continue
        if len(names) == 1:
            e.delete(i, i + 1)
        else:
            text = R.drop_faction(e.text(i), new)
            if text is None:
                continue
            e.set(i, text)
        gone.add(unit)
    if gone:
        plan.note(e, "%s left out of the recruit lines of %d unit(s) of its frame %s it does not own: %s" % (
            new, len(gone), plan.template, ", ".join(sorted(gone)[:8]) + (" ..." if len(gone) > 8 else "")))


def _edb_levels(f):
    """{(chain, level): {'head': line, 'lines': [lines inside the level], 'close': its closing line}}."""
    from .editors import building_blocks, chain_tree
    out = {}
    for chain, a, b in building_blocks(f):
        for lv in chain_tree(f, a, b)["levels"]:
            out[(chain.lower(), lv["name"].lower())] = {"head": lv["head"], "close": lv["close"],
                                                       "lines": list(range(lv["open"] + 1, lv["close"]))}
    return out


def _edb_key(text, units=None):
    """What a buildings line is, its factions lists aside: (its words, ('recruit', key, unit) or None) - the unit as
    this mod calls it (units: the other mod's name -> this one's)."""
    from .roster import RE_FACTIONS, recruit_of
    r = recruit_of(text)
    code = RE_FACTIONS.sub("", strip_comment(text))
    if r:
        u = (units or {}).get(r[1], r[1])
        code = code.replace('"%s"' % r[1], '"%s"' % u.lower(), 1)
        return tuple(code.replace(",", " ").split()), ("recruit", r[0], u.lower())
    return tuple(code.replace(",", " ").split()), None


def bring_buildings(plan, src, faction, new, names):
    """The new faction builds and recruits as the other mod lets the brought one - never as its frame (the frame
    only gave its lines a place): in each building level both mods have, the level and every line of it (recruit
    lines too) let it in where the other mod lets the faction in, and not where it does not; a level this mod has
    and the other mod does not keeps none of the frame's rights; the other mod's chains that name the faction and
    this mod lacks come with their levels, texts and pictures (Bring buildings' way); its own units are recruited
    where the other mod recruits them. -> (levels changed, chains brought)."""
    from . import packs
    from .roster import add_faction, covers, culture_of, drop_faction, factions_in, new_recruit_line, recruit_of
    from .editors import building_blocks
    sp, tp = src.file("edb"), plan.mod.file("edb")
    if not sp or not tp:
        return 0, []
    theirs, f = src.load(sp), plan.edit(tp)
    t_cult = src.culture(faction) if hasattr(src, "culture") else None
    n_cult = culture_of(plan, new)
    frame = plan.template
    s_levels, levels = _edb_levels(theirs), _edb_levels(f)
    owned = {u.lower() for u, _ in unit_pool(plan, new)}
    edu = plan.edit(plan.mod.file("edu"))
    from .packs import type_blocks
    owned |= {u.lower() for u, span in type_blocks(edu).items()
              if new in [o for v in packs._values(packs._block_lines(edu, span), "ownership") for x in v
                         for o in re.split(r"[\s,]+", x) if o]}

    def grants(text):
        return covers(factions_in(text), faction, t_cult) is not None

    changed, left, inserts = set(), 0, []
    for (chain, level), lv in levels.items():
        here = [lv["head"]] + lv["lines"]
        if (chain, level) not in s_levels:
            for i in here:                              # the frame's rights only: let go
                names_ = factions_in(f.text(i)) or []
                if new in names_ and frame in names_:
                    out = drop_faction(f.text(i), new)
                    if out is not None:
                        f.set(i, out)
                        left += 1
            continue
        sl = s_levels[(chain, level)]
        src_keys = {}                                   # the very line, and the unit's lines of the level
        for i in [sl["head"]] + sl["lines"]:
            keys = [("head",)] if i == sl["head"] else [k for k in _edb_key(theirs.text(i), names) if k]
            for key in keys:
                src_keys[key] = src_keys.get(key, False) or grants(theirs.text(i))
        done = set()
        for i in here:
            text = f.text(i)
            names_ = factions_in(text)
            if names_ is None:
                continue
            if i == lv["head"]:
                key = ("head",)
            else:                                       # the very line first, else a line of the same unit
                exact, unit = _edb_key(text)
                key = exact if exact in src_keys or unit is None else unit
            want = src_keys.get(key)
            if want is None:                            # the other mod has no such line: no frame's right kept
                if new in names_ and frame in names_:
                    out = drop_faction(text, new)
                    if out is not None:
                        f.set(i, out)
                        changed.add((chain, level))
                continue
            if want and key not in done and not covers(names_, new, n_cult):
                f.set(i, add_faction(text, new))
                changed.add((chain, level))
            elif not want and new in names_:
                out = drop_faction(text, new)
                if out is not None:
                    f.set(i, out)
                    changed.add((chain, level))
            if want:
                done.add(key)
        # its units the other mod recruits here, this mod's level has no line for
        have = {_edb_key(f.text(i))[1][2] for i in lv["lines"] if recruit_of(f.text(i))}
        for i in sl["lines"]:
            r = recruit_of(theirs.text(i))
            if not r or not grants(theirs.text(i)):
                continue
            unit = names.get(r[1], r[1])
            if unit.lower() not in owned or unit.lower() in have:
                continue
            real = next((u for u in type_blocks(edu) if u.lower() == unit.lower()), unit)
            line = new_recruit_line(f, new, real, chain, level)
            indent = re.match(r"\s*", f.text(lv["lines"][0]) if lv["lines"] else "")
            inserts.append((lv["close"], (indent.group(0) if indent else "") + line.strip()))
            have.add(unit.lower())
            changed.add((chain, level))
    for at, line in sorted(inserts, key=lambda x: -x[0]):
        f.insert(at, [line])
    # the other mod's chains the faction builds by name and this mod lacks: brought
    mine = {c.lower() for c, _, _ in building_blocks(f)}
    want_chains = []
    for chain, a, b in building_blocks(theirs):
        if chain.lower() in mine:
            continue
        if any(faction in (factions_in(theirs.text(i)) or []) for i in range(a, b)):
            want_chains.append(chain)
    # ... and the chains they require (building_present ...) this mod lacks too: else never buildable
    spans = {c.lower(): (c, a, b) for c, a, b in building_blocks(theirs)}
    for chain in want_chains:                           # grows while it is read: what a brought one needs, too
        _, a, b = spans[chain.lower()]
        for i in range(a, b):
            for need in re.findall(r"building_present(?:_min_level)?\s+(\w+)", strip_comment(theirs.text(i))):
                got = spans.get(need.lower())
                if got and got[0].lower() not in mine and got[0] not in want_chains:
                    want_chains.append(got[0])
    brought = []
    if want_chains:
        try:
            bman, bfiles = packs.collect_buildings(src, want_chains)
            cn, ln = packs.building_names(plan.mod, bman)
            packs.import_buildings(plan, bman, bfiles, [new], cn, ln, dict(names))
            brought = want_chains
        except (ValueError, OSError) as err:
            plan.warn(f, "%s's own buildings of the other mod not brought: %s" % (faction, err))
    if changed or left:
        plan.note(f, "%s builds and recruits as %s does in the other mod: %d level(s) set by it%s" % (
            new, faction, len(changed), "; %d right(s) of the frame %s in levels the other mod lacks let go" % (
                left, frame) if left else ""))
    return len(changed), brought


def unit_pool(plan, new):
    """[(unit type, upkeep)] of the land units new owns in plan's export_descr_unit (the brought and the shared ones),
    generals' bodyguards, siege engines, animal handlers and ships left out - what its garrisons are drawn from."""
    from .packs import _block_lines, _values, type_blocks
    edu = plan.edit(plan.mod.file("edu"))
    out = []
    for name, span in type_blocks(edu).items():
        lines = _block_lines(edu, span)

        def first(key):
            got = _values(lines, key)
            return [x.strip().lower() for x in got[0]] if got else []
        owners = [o for part in first("ownership") for o in re.split(r"[\s,]+", part) if o]
        attrs = [a for part in first("attributes") for a in re.split(r"[\s,]+", part) if a]
        if new not in owners or "general_unit" in attrs or (first("category") or [""])[0] in (
                "siege", "handler", "ship", "non_combatant"):
            continue
        cost = first("stat_cost")
        try:
            upkeep = int(float(cost[2]))
        except (IndexError, ValueError):
            upkeep = 0
        out.append((name, upkeep))
    return out


def start_of(plan, src, campaign, faction, new, names):
    """What the new faction's start takes from the brought one (start.py reads plan.bring_start): the pool its
    garrisons are drawn from (its own units), its leader's bodyguard, and its family in the other mod's
    descr_strat.txt - every named character with his traits and his bodyguard, the records (wives, the dead) and
    the family tree's relative lines. Its armies and towns stay there: towns are picked on this map."""
    from .packs import type_blocks
    from .strat import Strat
    pool = unit_pool(plan, new)
    have = {t.lower(): t for t in type_blocks(plan.edit(plan.mod.file("edu")))}
    out = {"pool": pool, "bodyguard": None, "family": {"men": [], "records": [], "relatives": []}}
    sp = src.campaign_file(campaign, "descr_strat.txt") if campaign else None
    if not sp or not os.path.isfile(sp):
        return out
    from .start import _strip_sub_faction, unit_name
    ss = Strat(src.load(sp))
    fb = ss.faction(faction)
    if fb is None:
        return out

    def here(line):
        """A unit line under the name its unit has in this mod, or None when this mod lacks it."""
        u = unit_name(line)
        got = names.get(u, u)
        return line.replace(u, have[got.lower()], 1).strip() if got.lower() in have else None
    known = _known_traits(plan)
    left_out = set()
    for c in fb.characters:
        if not c.named:
            continue
        body = ss.lines[c.start:c.end]
        units = [x for x in body if tokens(x)[:1] == ["unit"]]
        rest = []
        for x in body[1:]:
            if tokens(x)[:1] in (["unit"], ["army"]) or not x.strip():
                continue
            if known is not None and tokens(x)[:1] == ["traits"]:
                x, gone = keep_known_traits(x, known)
                left_out.update(gone)
                if x is None:
                    continue
            rest.append(x)
        guard = here(units[0]) if units else None
        if c.role == "leader" and guard:
            out["bodyguard"] = guard
        out["family"]["men"].append({"name": c.name, "line": _strip_sub_faction(body[0]), "rest": rest,
                                     "bodyguard": guard, "role": c.role})
    for x in ss.lines[fb.start:fb.end]:
        t = tokens(x)[:1]
        if t == ["character_record"]:
            out["family"]["records"].append(x)
        elif t == ["relative"]:
            out["family"]["relatives"].append(x)
    guard = out["bodyguard"] or next((m["bodyguard"] for m in out["family"]["men"] if m["bodyguard"]), None)
    for m in out["family"]["men"]:
        m["bodyguard"] = m["bodyguard"] or guard
    if guard is None:
        plan.warn(None, "%s's generals' bodyguard is not a unit of this mod - its family stays in the other mod "
                        "(only the leader and heir picked in the window come)" % faction)
        out["family"]["men"] = []
    if left_out:
        plan.warn(None, "%s's leader and family lose traits this mod's export_descr_character_traits.txt does not "
                        "define: %s (the game stops at a trait it cannot find)" % (faction, ", ".join(sorted(left_out))))
    return out


def _known_traits(plan):
    """{trait name (lower case)} this mod's export_descr_character_traits.txt defines, or None without that file
    (nothing to check against: every trait stays)."""
    p = plan.mod.find("export_descr_character_traits.txt")
    if not p:
        return None
    f = plan.files.get(p) or plan.mod.load(p)
    return {t[1].lower() for t in (tokens(x) for x in f.texts()) if len(t) > 1 and t[0] == "Trait"}


def keep_known_traits(line, known):
    """A descr_strat 'traits A 1 , B 2' line without the traits known (lower case) lacks: (the line, or None when
    nothing is left; [the names left out]) - the game stops at loading on a trait its traits file does not define
    ('Could not find X in traits database')."""
    i = line.find("traits")
    if i < 0:
        return line, []
    head, kept, gone = line[:i + len("traits")], [], []
    for part in strip_comment(line[i + len("traits"):]).split(","):
        name = (part.split() or [""])[0]
        if not name:
            continue
        if name.lower() in known:
            kept.append(part.strip())
        else:
            gone.append(name)
    if not gone:
        return line, []
    if not kept:
        return None, gone
    return "%s %s" % (head, " , ".join(kept)), gone


def bring_names(plan, src, faction, new):
    """The new faction's name lists (a copy of its frame's, made by clone.names) made the brought faction's own -
    its section of descr_names.txt, and every name's text the names table lacks."""
    from .moddata import name_sections
    from .strtables import strings, write_texts
    sp = src.file("names")
    tp = plan.mod.file("names")
    if not sp or not tp:
        return
    stexts = src.load(sp).texts()
    sh = name_sections(stexts)
    k = next((k for k, (_, o) in enumerate(sh) if faction in o), None)
    if k is None:
        plan.warn(None, "%s has no name lists in the other mod - %s keeps its frame's names" % (faction, new))
        return
    s = sh[k][0]
    e = sh[k + 1][0] if k + 1 < len(sh) else len(stexts)
    section = ["faction: %s" % new] + stexts[s + 1:e]
    f = plan.edit(tp)
    th = name_sections(f.texts())
    j = next((j for j, (_, o) in enumerate(th) if new in o), None)
    if j is not None:
        a = th[j][0]
        b = th[j + 1][0] if j + 1 < len(th) else len(f)
        f.raw[a:b] = [f.make(x) for x in section]
    else:
        slave = next((i for i, o in th if "slave" in o), None)
        f.insert(slave if slave is not None else len(f), section)
    # every name needs its text (a name in no table crashes the game): the other mod's, where this mod lacks it
    names = {strip_comment(x).strip() for x in section[1:]}
    names = {n for n in names if n and n not in ("characters", "surnames", "women") and " " not in n}
    have, theirs = strings(plan.mod, "names.txt"), strings(src, "names.txt")
    add = {n: theirs[n.upper()] for n in names if n.upper() not in have and n.upper() in theirs}
    if add:
        write_texts(plan, "names.txt", add)
    plan.note(f, "%s's name lists: %s's own (%d name(s), %d new text(s))" % (new, faction, len(names), len(add)))


def bring_cards(plan, src, faction, new, shared):
    """The cards and description pictures of the units new shares with this mod: the brought faction's own of the
    other mod (ui/units/<faction>/, ui/unit_info/<faction>/), not its frame's - in place of a copy queued before.
    -> how many."""
    from .clone import CARD_KINDS
    from .packs import type_blocks, _block_lines, _values
    edu = plan.edit(plan.mod.file("edu"))
    blocks = type_blocks(edu)
    dicts = []
    for u in shared:
        span = blocks.get(u)
        got = _values(_block_lines(edu, span), "dictionary") if span else []
        if got and got[0]:
            dicts.append(got[0][0].strip())
    n = 0
    for folder, pattern, _ in CARD_KINDS:
        # the frame's whole card folder copied under the new name (clone.art_files) would be written first and keep
        # its cards (a copy never replaces a file): let it go - every unit new owns gets its card one by one
        # (its own here, the rest by clone.unit_cards), and none of the frame's units it does not own
        whole = os.path.normcase(os.path.join(plan.mod.own(os.path.join(plan.mod.data, "ui", folder, new))
                                              if hasattr(plan.mod, "own") else os.path.join(plan.mod.data, "ui",
                                                                                              folder, new)))
        _drop_copies(plan, lambda c: os.path.isdir(c[0]) and os.path.normcase(c[1]) == whole)
        for d in dicts:
            rel = "ui/%s/%s/%s" % (folder, faction, pattern % d)
            pic = src.find(rel)
            if not pic:
                continue
            dst = os.path.join(plan.mod.data, "ui", folder, new, pattern % d)
            if plan.mod.find("ui/%s/%s/%s" % (folder, new, pattern % d)):
                continue                                # a card of its own here already (an earlier bring)
            _put_over(plan, pic, dst)
            n += 1
    if n:
        plan.note(None, "%d card(s) and description picture(s) of %s's own for the units %s shares with this mod"
                  % (n, faction, new))
    return n


def _agent_pictures(f, culture):
    """[(agent, its big picture, its recruit card)] of the culture's block of descr_cultures.txt (spy, assassin,
    diplomat, admiral...: the lines outside its braces naming .tga / .dds pictures)."""
    out, inside, depth = [], False, 0
    for text in (f.texts() if f is not None else []):
        code = strip_comment(text)
        t = tokens(text)
        if depth == 0 and t[:1] == ["culture"]:
            inside = t[1:2] == [culture]
        elif inside and depth == 0 and len(t) >= 4 and t[2].lower().endswith((".tga", ".dds")):
            out.append((t[0], t[2], t[3]))
        depth = max(0, depth + code.count("{") - code.count("}"))
    return out


def bring_agent_cards(plan, src, faction, new):
    """The agents' recruit cards and big pictures (spy, assassin, diplomat, admiral...): the game reads them per
    FACTION - ui/units/<faction>/<card>, ui/unit_info/<faction>/<picture>, Medieval II also '<religion>_<card>'. The
    brought faction's own of the other mod, under the names new's culture here gives them; its frame's where the
    other mod has none. -> how many."""
    from .roster import culture_of
    cp, sp = plan.mod.find("descr_cultures.txt"), src.find("descr_cultures.txt")
    if not cp:
        return 0
    mine = _agent_pictures(plan.files.get(cp) or plan.mod.load(cp), culture_of(plan, new))
    try:
        their_culture = src.culture(faction)
    except Exception:
        their_culture = None
    theirs = {a: (b, c) for a, b, c in _agent_pictures(src.load(sp) if sp else None, their_culture)}
    n = 0
    for agent, big, card in mine:
        tb, tc = theirs.get(agent, (big, card))
        for folder, name, their in (("units", card, tc), ("unit_info", big, tb)):
            if plan.mod.find("ui/%s/%s/%s" % (folder, new, name)):
                continue                                # a picture of its own here already
            got, low = [], their.lower()
            for d in src.dirs("ui/%s/%s" % (folder, faction)):
                for f in sorted(os.listdir(d)):
                    fl = f.lower()
                    if fl == low:                       # the card, and its religions' cards (Medieval II)
                        got.append((name + f[len(their):], os.path.join(d, f)))
                    elif not fl.startswith("#") and fl.endswith("_" + low):
                        got.append((f[:len(f) - len(their)] + name, os.path.join(d, f)))
            if not got:                                 # the frame's, as a new faction of it would have
                p = plan.mod.find("ui/%s/%s/%s" % (folder, plan.template, name))
                if p:
                    got.append((name, p))
            for to, path in got:
                _put_over(plan, path, os.path.join(plan.mod.data, "ui", folder, new, to))
                n += 1
    if n:
        plan.note(None, "%d agent card(s) and picture(s) for %s (spy, assassin, diplomat...): %s's own of the other "
                        "mod where it has them" % (n, new, faction))
    return n


def _window_key(key, new):
    """A string the New faction window writes (the names players read, its descriptions, its leader's and heir's
    titles): the window's text stays - it was filled from the brought faction and may have been changed there."""
    from . import titles
    up, n = key.upper(), new.upper()
    if up in (n, "ST_" + n, n + "_DESCR") or up.endswith("_%s_DESCR" % n):
        return True
    return any(titles.copied(key, "x", new, "x", "x", m2) is not None for m2 in (True, False))


def bring_texts(plan, src, faction, new):
    """Every string of the brought faction (a key naming it: its strengths, weaknesses, famous unit, victory and
    defeat lines, advice, titles of its people...) under the new faction's key, from the other mod's tables - not
    the frame's text swapped nor a plain line in its place; the keys the window writes stay as the window has them.
    -> how many."""
    from .clone import NOT_COPIED_TEXTS
    from .strtables import strings, write_texts
    fparts = faction.upper().split("_")
    n, done = 0, set()
    for path in plan.mod.text_files():
        name = os.path.basename(path)
        low = name.lower()
        if "regions_and_settlement_names" in low or low in NOT_COPIED_TEXTS or low == "names.txt":
            continue
        theirs = strings(src, name)
        values = {}
        for key, text in theirs.items():
            parts = key.split("_")
            hit = next((p for p in range(len(parts) - len(fparts) + 1) if parts[p:p + len(fparts)] == fparts), None)
            if hit is None:
                continue
            new_key = "_".join(parts[:hit] + [new.upper()] + parts[hit + len(fparts):])
            if _window_key(new_key, new):
                continue
            values[new_key] = text
        if values:
            write_texts(plan, name, values)
            n += len(values)
            done.update(values)
    if n:
        plan.note(None, "%d text(s) of %s's own from the other mod (its strengths, weaknesses, victory, advice...)"
                  % (n, faction))
        # the frame's story keys the copy left as plain lines: those the other mod gave are no longer said
        for k, (where, msg) in reversed(list(enumerate(plan.notes))):
            if "own story not copied" not in msg:
                continue
            head, _, keys = msg.rpartition(": ")
            left = [x.strip() for x in keys.split(",") if x.strip().upper() not in done]
            if left:
                plan.notes[k] = (where, re.sub(r"^\d+", str(len(left)), head) + ": " + ", ".join(left))
            else:
                del plan.notes[k]
    return n


def _kind(path):
    """A picture's file kind by its whole ending: 'x.tga.dds' -> '.tga.dds', 'x.texture' -> '.texture'."""
    name = os.path.basename(path).lower()
    return name[name.find("."):] if "." in name else ""


def _drop_copies(plan, gone):
    """The copies queued before that gone((src, dst)) says go, and their 'copy' lines in Preview with them."""
    out = [c for c in plan.copies if gone(c)]
    if not out:
        return
    plan.copies[:] = [c for c in plan.copies if not gone(c)]
    said = {"copy %s -> %s" % (plan.mod.rel(a), plan.mod.rel(b)) for a, b in out}
    plan.notes[:] = [x for x in plan.notes if not (x[0] == "" and x[1] in said)]


def _put_over(plan, src, dst):
    """The brought faction's own picture at dst, in place of a copy queued there before (the frame's picture named
    after the new faction): a copy onto a file already there is skipped at the write, so the first one queued would
    win (the user's game test: the brought Celts showed Gaul's boar on the faction-select button)."""
    own = plan.mod.own(dst) if hasattr(plan.mod, "own") else dst
    _drop_copies(plan, lambda c: os.path.normcase(c[1]) == os.path.normcase(own))
    if os.path.exists(own):
        # a file there already (an earlier try left the frame's picture under the new name): written over, with a
        # backup - a copy never replaces a file
        with open(src, "rb") as fh:
            plan.binary(own, fh.read())
    else:
        plan.copy(src, dst)


def bring_cas_textures(plan, src, rel, path):
    """The textures a brought campaign-map model (.cas: the 3D symbol, a figure) names inside it, from the other mod,
    where this mod lacks them - the game stops as the campaign loads without one ('Failed to find texture')."""
    from .castex import _rel, texture_at, _texture_there, texture_names
    rel = _rel(rel)
    try:
        with open(path, "rb") as fh:
            names = texture_names(fh.read())
    except OSError:
        return
    for tex in names:
        if _texture_there(plan.mod, rel, tex):
            continue
        got = texture_at(src, rel, tex)
        if not got:
            continue                                    # the other mod lacks it too: Check mod files says so
        dst = os.path.join(plan.mod.data, *got[0].split("/"))
        if not _queued(plan, got[1], dst):
            plan.copy(got[1], dst)


# the faction's lines in descr_sm_factions that name its own files: its 3D symbol on the campaign map and its movies
SM_FILES = ("symbol", "intro_movie", "victory_movie", "defeat_movie", "death_movie")


def bring_sm_files(plan, src, faction, new):
    """The brought faction's own symbol and movies (descr_sm_factions lines naming files): its line values put on
    new's lines, the files this mod lacks brought from the other mod (the user's game test: the Celts kept Gaul's
    3D symbol). A file the other mod lacks too leaves the line as the frame had it."""
    from .symbols import sm_values, _set_value
    theirs = src.load(src.file("sm_factions"))
    sm = plan.edit(plan.mod.file("sm_factions"))
    for key in SM_FILES:
        got = sm_values(theirs, key).get(faction)
        mine = sm_values(sm, key).get(new)
        if not got or not mine or got[1] == mine[1]:
            continue
        rel = got[1].replace("\\", "/")
        if not plan.mod.find(rel):
            path = src.find(rel)
            if not path:
                continue                                # neither mod has it: the frame's line stays
            dst = os.path.join(plan.mod.data, *rel.split("/"))
            if not _queued(plan, path, dst):
                plan.copy(path, dst)
            if rel.lower().endswith(".cas"):
                bring_cas_textures(plan, src, rel, path)
        _set_value(sm, mine[0], got[1])
        plan.note(sm, "%s's %s now %s (%s's own)" % (new, key, got[1], faction))


# a faction's ways in descr_sm_factions (not its files, names or colours - those come by their own steps): the brought
# faction's value in place of the frame's; special_faction_type (the papacy's) only when it has one itself
SM_WAYS = ("triumph_value", "custom_battle_availability", "can_sap", "prefers_naval_invasions", "can_have_princess",
           "has_family_tree", "special_faction_type", "can_horde")


def bring_sm_ways(plan, src, faction, new):
    """new's ways in descr_sm_factions.txt (SM_WAYS: can it sap walls, prefer invading by sea, have princesses and
    a family tree, appear in custom battles...) as the brought faction has them, not its frame's; a special faction
    type of the frame's (the papacy's) goes when the brought faction has none. A way the frame's block does not
    write is left out (the order of the words counts for the engines). -> how many changed."""
    theirs = src.load(src.file("sm_factions"))
    span = _block_span(theirs, faction)
    sm = plan.edit(plan.mod.file("sm_factions"))
    mine = _block_span(sm, new)
    if not span or not mine:
        return 0
    got = {}
    for i in range(*span):
        t = tokens(strip_comment(theirs.text(i)))
        if t[:1] and t[0] in SM_WAYS:
            got[t[0]] = strip_comment(theirs.text(i)).split(None, 1)[1].strip() if len(t) > 1 else ""
    n, gone = 0, []
    for i in reversed(range(*mine)):
        code = strip_comment(sm.text(i))
        t = tokens(code)
        if not t or t[0] not in SM_WAYS:
            continue
        if t[0] not in got:
            if t[0] == "special_faction_type":
                sm.delete(i, i + 1)
                gone.append(t[0])
            continue
        value = code.split(None, 1)[1].strip() if len(t) > 1 else ""
        if value != got[t[0]]:
            sm.set(i, sm.text(i).replace(value, got[t[0]], 1))
            n += 1
    have = {tokens(strip_comment(sm.text(i)))[0] for i in range(*_block_span(sm, new))
            if tokens(strip_comment(sm.text(i)))}
    lacking = sorted(k for k in got if k not in have)
    if n or gone:
        plan.note(sm, "%s's ways as %s's (%d changed%s)" % (new, faction, n, "; the frame's %s left out" %
                                                              ", ".join(gone) if gone else ""))
    if lacking:
        plan.warn(sm, "%s has %s in the other mod - not written for %s (its place in the block is the engine's "
                      "to say; add it by hand if it is wanted)" % (faction, ", ".join(lacking), new))
    return n


# a faction block's words the horde lines stand before (BI's order; M2EX / REX stop reading the file at a word out of
# place)
HORDE_BEFORE = ("can_homeless", "can_sap", "prefers_naval_invasions", "can_have_princess", "has_family_tree")


def _block_span(f, faction):
    """(first, end) lines of a faction's block in descr_sm_factions.txt, or None."""
    start = None
    for i in range(len(f)):
        t = tokens(strip_comment(f.text(i)))
        if t[:1] == ["faction"]:
            if start is not None:
                return start, i
            if len(t) > 1 and t[1].rstrip(",") == faction:
                start = i
    return (start, len(f)) if start is not None else None


def bring_horde(plan, src, faction, new, names):
    """A faction that moves as a horde in the other mod (Barbarian Invasion's Franks, Huns...) brings its horde lines
    (horde_* numbers and horde_unit) in place of the frame's - without them the game drops its horde units ('This horde
    unit has been assigned to a non-hording faction', the tester). horde_unit names follow the brought units'
    names here; a unit neither brought nor in this mod is left out. -> the lines written ([] when it has none)."""
    theirs = src.load(src.file("sm_factions"))
    span = _block_span(theirs, faction)
    if not span:
        return []
    want = [theirs.text(i) for i in range(*span) if tokens(strip_comment(theirs.text(i)))[:1] and
            tokens(strip_comment(theirs.text(i)))[0].startswith("horde_")]
    if not want:
        return []
    from .packs import type_blocks
    have = set(type_blocks(plan.edit(plan.mod.file("edu"))))
    lines, dropped = [], []
    for line in want:
        code = strip_comment(line)
        key, unit = (code.split(None, 1) + ["", ""])[:2]
        if key == "horde_unit":
            unit = unit.strip()
            here = names.get(unit, unit)
            if here not in have:
                dropped.append(unit)
                continue
            line = line.replace(unit, here, 1) if here != unit else line
        lines.append(line)
    sm = plan.edit(plan.mod.file("sm_factions"))
    span = _block_span(sm, new)
    if not span:
        return []
    a, b = span
    old = [i for i in range(a, b) if (tokens(strip_comment(sm.text(i)))[:1] or [""])[0].startswith("horde_")]
    for i in reversed(old):
        sm.delete(i, i + 1)
    b -= len(old)
    first = [(tokens(strip_comment(sm.text(i)))[:1] or [""])[0] for i in range(a, b)]
    if "custom_battle_availability" in first:            # the horde lines come right after it
        at = a + first.index("custom_battle_availability") + 1
    else:
        at = old[0] if old else next((a + k for k, w in enumerate(first) if w in HORDE_BEFORE), None)
    if at is None:
        at = b
        while at > a + 1 and not strip_comment(sm.text(at - 1)).strip():
            at -= 1                                     # before the blank / comment lines that close the block
    sm.insert(at, lines)
    plan.note(sm, "%s moves as a horde as %s does: its %d horde line(s)%s" % (
        new, faction, len(lines), "; left out (neither brought nor in this mod): " + ", ".join(dropped)
        if dropped else ""))
    return lines


def _queued(plan, src, dst):
    """The plan copies this very file there already."""
    own = plan.mod.own(dst) if hasattr(plan.mod, "own") else dst
    return any(a == src and os.path.normcase(b) == os.path.normcase(own) for a, b in plan.copies)


def _strat_block(src, model, faction, new, game):
    """(lines, {data-relative path: file}) of the other mod's descr_model_strat block `model` made for this mod:
    only the brought faction's texture line (named new) and the ones naming no faction, paths as this mod writes
    them, with the files they name."""
    from . import stratmodels as SM
    from .packs import _on_disk, _rebase_line
    f = src.load(src.file("model_strat"))
    a, b = SM.model_types(src)[model]["span"]
    lines, files = [], {}
    for i in range(a, b):
        t = tokens(f.text(i))
        if t[:1] and t[0] in SM.LINK_KEYS and len(t) >= 3:
            if t[1] != faction:
                continue
            line = re.sub(r"(%s\s+)%s(?![\w])" % (t[0], re.escape(faction)), lambda m: m.group(1) + new, f.text(i),
                          count=1)
        else:
            line = f.text(i)
        lines.append(_rebase_line(line, game))
        for ref in re.findall(r"[^,\s]+", strip_comment(f.text(i))):
            if "/" in ref:
                got = _on_disk(src, ref)
                if got:
                    files[got[0]] = got[1]
    while lines and not lines[-1].strip():
        lines.pop()
    return lines, files


def bring_characters(plan, src, faction, new):
    """The brought faction's characters on the campaign map and in battle (descr_character.txt): each figure it has
    and the new faction has a place for gets the brought one - a strat model this mod lacks comes with its block
    (descr_model_strat.txt) and files, a battle model this mod lacks with its own (Bring units' way). -> how many
    figures changed."""
    from . import packs
    from . import stratmodels as SM
    mod = plan.mod
    if not src.file("character") or not mod.file("character") or not mod.file("model_strat"):
        return 0
    game = packs.game_kind(mod)
    sf = src.load(src.file("character"))
    theirs = {e["type"]: e for e in SM._entries(sf) if faction in e["factions"]}
    sk = SM.model_types(src)
    ms = plan.edit(mod.file("model_strat"))
    added = []
    n = 0
    for ctype, e in theirs.items():
        models = [m for _, m in e["models"]]
        if not models:
            continue
        here = SM.model_types(mod, plan.edit)
        for m in models:
            if m in here or m in added or m not in sk:    # a figure named twice (R-20261216: spanish_general) once
                continue
            lines, files = _strat_block(src, m, faction, new, game)
            while ms.raw and not ms.text(len(ms.raw) - 1).strip():
                del ms.raw[-1]
            ms.raw.extend(ms.make(x) for x in [""] + lines + [""])
            for rel, path in files.items():
                dst = os.path.join(mod.data, *rel.split("/"))
                if not mod.find(rel) and not _queued(plan, path, dst):
                    plan.copy(path, dst)
                    if rel.lower().endswith(".cas"):    # the textures the model names inside it
                        bring_cas_textures(plan, src, rel, path)
            added.append(m)
        try:
            if SM.set_figure(plan, new, ctype, models):
                n += 1
        except ValueError as err:
            plan.warn(None, "%s's %s on the campaign map stays its frame's: %s" % (new, ctype, err))
        n += _bring_strat_card(plan, src, sf, e, ctype, new)
    if added:
        plan.note(ms, "campaign-map figure(s) of %s brought: %s" % (faction, ", ".join(added)))
    n += _bring_battle_models(plan, src, theirs, new)
    return n


def _card_value(ref):
    """A strat_card's picture as this mod writes it: rooted at a data folder ('bi/data/x', 'data/x') -> 'data/x'."""
    return "data/" + _data_rel(ref) if re.match(r"(?i)^(?:[A-Za-z0-9_]+[/\\])?data[/\\]", ref) else ref


def _bring_strat_card(plan, src, sf, e, ctype, new):
    """new's character card of this type on the campaign map (descr_character.txt 'strat_card') as the brought
    faction has it, its picture brought when this mod lacks it - not its frame's. -> 1 when changed."""
    from . import stratmodels as SM
    i = next((i for i in range(e["head"], e["end"]) if tokens(sf.text(i))[:1] == ["strat_card"]), None)
    if i is None or len(tokens(sf.text(i))) < 2:
        return 0
    ref = tokens(sf.text(i))[1]
    _bring_file(plan, src, ref)
    value = _card_value(ref)
    f = plan.edit(plan.mod.file("character"))

    def find():
        mine = next((x for x in SM._entries(f) if x["type"] == ctype and new in x["factions"]), None)
        if mine is None:
            return None, None
        return mine, next((i for i in range(mine["head"], mine["end"])
                           if tokens(f.text(i))[:1] == ["strat_card"]), None)
    mine, at = find()
    if mine is None or (at is not None and tokens(f.text(at))[1:2] == [value]):
        return 0
    if len(mine["factions"]) > 1:                       # shared with others: the frame's entry stays theirs
        SM._own_entry(f, mine, new)
        mine, at = find()
    if at is None:
        lead = next((i for i in range(mine["head"], mine["end"]) if tokens(f.text(i))[:1] == ["dictionary"]),
                    mine["head"])
        f.insert(lead + 1, ["strat_card\t\t%s" % value])
    else:
        f.set(at, re.sub(r"^(\s*strat_card\s+)\S+", lambda m: m.group(1) + value, f.text(at), count=1))
    plan.note(f, "%s's %s card on the campaign map: %s (the brought faction's own)" % (new, ctype, value))
    return 1


def _bring_battle_models(plan, src, theirs, new):
    """The battle_model lines of the new faction's characters: the brought faction's, the model brought when this
    mod lacks it."""
    from . import packs
    from . import stratmodels as SM
    from .packs import type_blocks
    mod = plan.mod
    sf = src.load(src.file("character"))
    want = {}                                           # character type -> battle model
    for ctype, e in theirs.items():
        for i in range(e["head"], e["end"]):
            t = tokens(sf.text(i))
            if t[:1] == ["battle_model"] and len(t) > 1:
                want[ctype] = t[1]
    if not want:
        return 0
    mb = mod.file("model_battle")
    have = {k.lower() for k in type_blocks(plan.edit(mb))} if mb else set()
    lack = sorted({m for m in want.values() if m.lower() not in have})
    renamed = {}
    if lack:
        try:
            manifest, files = packs.collect_models(src, lack)
            renamed = packs.import_models(plan, manifest, files, [new]) or {}
        except ValueError as err:
            plan.warn(None, "%s's battle figures stay its frame's: %s" % (new, err))
            return 0
    f = plan.edit(mod.file("character"))
    n = 0
    for e in SM._entries(f):
        if e["type"] not in want or new not in e["factions"]:
            continue
        model = renamed.get(want[e["type"]], want[e["type"]])
        for i in range(e["head"], e["end"]):
            t = tokens(f.text(i))
            if t[:1] == ["battle_model"] and len(t) > 1 and t[1] != model:
                if len(e["factions"]) > 1:                  # shared with others: the frame's entry stays theirs
                    break
                f.set(i, re.sub(r"^(\s*battle_model\s+)\S+", lambda m: m.group(1) + model, f.text(i), count=1))
                n += 1
    if n:
        plan.note(f, "%s's characters in battle wear the brought models: %s" % (
            new, ", ".join(sorted({renamed.get(m, m) for m in want.values()}))))
    return n


def _lbc_sections(f, faction):
    """[(first, end)] of the faction's sections of descr_lbc_db.txt: its 'faction' line and its 'model' lines (the
    blank lines after them stay where they are)."""
    out, i, n = [], 0, len(f)
    while i < n:
        t = tokens(f.text(i))
        if t[:1] == ["faction"] and len(t) > 1 and t[1] == faction:
            j = i + 1
            while j < n and tokens(f.text(j))[:1] in ([], ["model"]):
                j += 1
            while j > i + 1 and not strip_comment(f.text(j - 1)).strip():
                j -= 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


def bring_townsfolk(plan, src, faction, new):
    """The people walking its towns in battle (Rome, descr_lbc_db.txt): the brought faction's own models and shares
    in place of the frame's copy, each battle model this mod lacks brought with its files (Bring units' way); one
    neither mod has is left out, said. -> the model lines written."""
    from . import packs
    from .packs import type_blocks
    if packs.game_kind(plan.mod) == "medieval2" or not src.file("lbc_db"):
        return []
    theirs = src.load(src.file("lbc_db"))
    want = [theirs.text(i) for a, b in _lbc_sections(theirs, faction) for i in range(a + 1, b)
            if tokens(theirs.text(i))[:1] == ["model"] and len(tokens(theirs.text(i))) > 1]
    if not want:
        return []
    path = plan.mod.file("lbc_db")
    if not path:
        plan.warn(None, "%s's townsfolk stay the game's: this mod has no descr_lbc_db.txt" % new)
        return []
    models = list(dict.fromkeys(tokens(x)[1] for x in want))
    mb = plan.mod.file("model_battle")
    have = {k.lower() for k in type_blocks(plan.edit(mb))} if mb else set()
    lack, dropped, renamed = [], [], {}
    for m in models:
        if m.lower() in have:
            continue
        try:
            packs.collect_models(src, [m])
            lack.append(m)
        except ValueError:
            dropped.append(m)                           # the other mod lacks it too
    if dropped:
        plan.warn(None, "%s's townsfolk: left out, neither mod has the battle model(s) %s" % (new, ", ".join(dropped)))
    if lack:
        try:
            manifest, files = packs.collect_models(src, lack)
            renamed = packs.import_models(plan, manifest, files, [new]) or {}
        except ValueError as err:
            plan.warn(None, "%s's townsfolk: %s - the ones this mod has are used" % (new, err))
            dropped += lack
            lack = []
    lines = []
    for x in want:
        m = tokens(x)[1]
        if m in dropped:
            continue
        here = renamed.get(m, m)
        lines.append(re.sub(r"(?<!\S)%s(?!\S)" % re.escape(m), lambda _: here, x, count=1) if here != m else x)
    if not lines:
        return []
    f = plan.edit(path)
    spans = _lbc_sections(f, new)
    for a, b in reversed(spans):
        f.delete(a, b)
    block = ["faction %s" % new] + lines
    if spans:                                           # the frame's copy (clone.faction_blocks): theirs in its place
        f.insert(spans[0][0], block)
    else:
        f.insert(len(f), ([""] if len(f) and f.text(len(f) - 1).strip() else []) + block)
    plan.note(f, "%s's townsfolk in battle come from %s: %s%s" % (
        new, faction, ", ".join(renamed.get(m, m) for m in models if m not in dropped),
        " (brought: %s)" % ", ".join(renamed.get(m, m) for m in lack) if lack else ""))
    return lines


def bring_figures(plan, src, faction, new):
    """descr_model_strat.txt: each campaign-map figure this mod has too gets new's texture line in the brought
    faction's texture (the picture copied in when this mod lacks it). -> how many."""
    p_src, p_tgt = src.find("descr_model_strat.txt"), plan.mod.find("descr_model_strat.txt")
    if not p_src or not p_tgt:
        return 0
    theirs = _texture_lines(src.load(p_src).texts(), faction)
    from .packs import game_kind
    game = game_kind(plan.mod)
    f = plan.edit(p_tgt)
    n = 0
    cur = None
    for i in range(len(f)):
        t = strip_comment(f.text(i)).replace(",", " ").split()
        if len(t) >= 2 and t[0] == "type":
            cur = t[1]
        elif len(t) >= 3 and t[0] == "texture" and t[1] == new and cur in theirs:
            rel = _data_rel(theirs[cur])                  # 'bi/data/x' (from the game's root) -> under data
            ref = ("data/" + rel) if game == "rome" else rel  # how this game writes its own lines
            if not plan.mod.find(rel) and not plan.mod.find(rel + ".dds"):     # Medieval II keeps x.tga as x.tga.dds
                got = src.find(rel) or src.find(rel + ".dds")
                if not got:
                    continue
                dst = os.path.join(plan.mod.data, *rel.split("/")) + (".dds" if got.lower().endswith(".dds") and
                                                                      not rel.lower().endswith(".dds") else "")
                if not _queued(plan, got, dst):
                    plan.copy(got, dst)
            f.set(i, re.sub(r"(texture\s+%s\s*,\s*)(\S+)" % re.escape(new), lambda m: m.group(1) + ref, f.text(i),
                            count=1))
            n += 1
    if n:
        plan.note(f, "%d campaign-map figure(s) of %s in %s's textures" % (n, new, faction))
    return n


def _texture_lines(texts, faction):
    out, cur = {}, None
    for line in texts:
        t = strip_comment(line).replace(",", " ").split()
        if len(t) >= 2 and t[0] == "type":
            cur = t[1]
        elif len(t) >= 3 and t[0] == "texture" and t[1] == faction and cur:
            out[cur] = t[2]
    return out


def _banner_places(mod, faction):
    """{banner texture (as its line names it, lower case, '/'): the banner blocks of descr_banners_new.xml in which
    the faction's line names it} - where a battle banner of the faction is shown, whatever its file is called."""
    out = {}
    xml = mod.find("descr_banners_new.xml") if mod else None
    if not xml:
        return out
    with open(xml, encoding="latin-1") as fh:
        text = fh.read()
    block = ""
    for m in re.finditer(r'<(\w+)\s+Name="([^"]*)"|Faction="([^"]+)"[^>]*?DiffuseMap="([^"]+)"', text):
        if m.group(1) is not None:                     # <Banner Name=...>, <RoyalBanner Name=...>
            block = ("%s %s" % (m.group(1), m.group(2))).lower()
        elif m.group(3).lower() == faction.lower():
            out.setdefault(m.group(4).replace("\\", "/").lower(), set()).add(block)
    return {k: frozenset(v) for k, v in out.items()}


def _place(e, banners):
    """Where a picture of a faction is shown, the same for every faction whatever the file is called: the line
    naming it ([file key, field]), the banner blocks it is in, the kind of picture."""
    rel = e.get("rel") or ""
    if rel.startswith("symbol:"):
        return rel
    if e.get("link"):
        return ("link",) + tuple(e["link"])
    x = e.get("extra")
    if x and x.get("kind") == "banner":
        return ("banner", banners.get((x.get("ref") or "").replace("\\", "/").lower()))
    if x:
        return ("extra", x.get("kind"))
    return ("label", e.get("label"))


def _by_place(pics, banners):
    """{place: picture} of the places that hold one picture only."""
    seen = {}
    for e in pics:
        seen.setdefault(_place(e, banners), []).append(e)
    return {k: v[0] for k, v in seen.items() if len(v) == 1}


def art_picks(src, campaign, faction, new, folder, frame=None):
    """{picture path under data: source picture} - the brought faction's pictures (Art) for the places the new
    faction's copies take (its name for the other's in each path); the pictures on sprite sheets cut out into
    folder first. frame = (this mod, the frame faction): a picture of the brought faction whose file does not carry
    its name (a mod's Wales flying 'faction_banner_scotland', a 'princess_scottland') goes where the frame's
    picture of the same place was copied - found by what names it (its line, its banner blocks, its kind), never
    by the file's name alone."""
    from . import factionart as FA
    out = {}
    try:
        pics = FA.faction_pictures(src, campaign, faction)
    except Exception:
        return out
    own = re.compile(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(faction), re.I)
    unplaced = []
    for e in pics:
        rel = e.get("rel") or ""
        if e.get("crop") and e.get("path"):
            try:
                from PIL import Image
                x, y, w, h = e["crop"]
                with Image.open(e["path"]) as im:
                    cut = im.convert("RGBA").crop((x, y, x + w, y + h))
                os.makedirs(folder, exist_ok=True)
                dst = os.path.join(folder, "%s_%s.png" % (faction, re.sub(r"\W+", "_", rel)))
                cut.save(dst)
                out[rel] = dst
            except Exception:
                continue
            continue
        if rel.startswith("symbol:") or not e.get("path"):
            continue
        if own.search(rel):                             # its own picture (shared ones - routing, rebels - stay)
            out[own.sub(new, rel)] = e["path"]
        else:
            unplaced.append(e)
    if frame and unplaced:
        mod, template = frame
        try:
            theirs = _by_place(pics, _banner_places(src, faction))
            mine = _by_place(FA.faction_pictures(mod, campaign, template), _banner_places(mod, template))
        except Exception:
            return out
        t_own = re.compile(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(template), re.I)
        for e in unplaced:
            key = _place(e, _banner_places(src, faction))
            if theirs.get(key) is not e:
                continue
            if key[0] == "banner" and key not in mine:  # the frame's banner shown in the most of the same blocks
                near = sorted(((len(k[1] & key[1]), k) for k in mine if k[0] == "banner" and k[1] and key[1]),
                              key=lambda x: -x[0])
                if not near or not near[0][0] or (len(near) > 1 and near[1][0] == near[0][0]):
                    continue
                key = near[0][1]
            if key not in mine:
                continue
            rel = mine[key].get("rel") or ""
            if t_own.search(rel):                       # the frame's own picture, copied under the new name
                out.setdefault(t_own.sub(new, rel), e["path"])
    return out


def blank_frame_pictures(plan, campaign, picks_done, folder):
    """A brought faction is made from zero (the user: 'I got the Huns' flags - flags, icons, pictures:
    zero, nothing'): every picture the frame's copy put under the new faction's name (its buttons, logos, flag,
    banners...) that the brought faction has no picture of its own for is made EMPTY (a clear picture of the same
    size and format) - never the frame's. The file is there, so the game finds it; the modder gives his own on the
    Art tab. [the data paths emptied]."""
    from . import factionart as FA
    t, new = plan.template, plan.new
    try:
        pics = FA.faction_pictures(plan.mod, campaign, t)
    except Exception:
        return []
    try:
        from .symbols import entries as symbol_entries
        pics = pics + symbol_entries(plan.mod, t)
    except Exception:
        pass
    own = re.compile(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(t), re.I)
    art = plan.opts.setdefault("art", {})
    blank, out = None, []
    # its campaign-select map is drawn with its own land lit (own_select_map / factionart), not left empty
    select_map = os.path.relpath(FA.map_name(plan.mod.campaign_dir(campaign), new), plan.mod.data).replace("\\", "/")
    for e in pics:
        rel = e.get("rel") or ""
        if rel.startswith("symbol:"):
            mine = rel                                  # its own flag slot / logos (symbols.give_own made them)
        elif own.search(rel):
            mine = own.sub(new, rel)
        else:
            continue                                    # shared with others (routing, rebels): not the frame's own
        if mine in art or mine in picks_done or mine.lower() == select_map.lower():
            continue
        if blank is None:
            try:
                from PIL import Image
                os.makedirs(folder, exist_ok=True)
                blank = os.path.join(folder, "empty_picture.png")
                Image.new("RGBA", (64, 64), (0, 0, 0, 0)).save(blank)
            except Exception:
                return out                              # no Pillow: the frame's copies stay (said in the note)
        art[mine] = blank
        out.append(mine)
    if out:
        plan.note(None, "%s from zero: %d picture(s) the brought faction has none of are left EMPTY, not %s's (%s) - "
                        "give its own on the Art tab" % (new, len(out), t, ", ".join(sorted(out)[:6]) +
                                                         (" ..." if len(out) > 6 else "")))
    return out


def select_screen_source(mod, campaign, template, bring):
    """Where the faction tab's select-screen pictures (the map, the leader's face) are read from: (mod, campaign,
    faction, frame_face). A faction brought from another mod (bring = {'src', 'faction', 'campaign'}) shows ITS
    pictures, never the frame's (a tester: the leader's face was still the template's); frame_face: the
    frame has a leader_pic of its own here, which Apply empties (blank_frame_pictures) when the brought faction has
    none - the screen then shows an empty picture, not the brought leader's portrait."""
    from .factionart import START_KINDS, start_kind, start_pictures
    if not bring:
        return mod, campaign, template, False
    try:
        from .moddata import ModData
        src = ModData(bring["src"])
        frame_face = any(start_kind(p) == START_KINDS[1] for p in start_pictures(mod, campaign, template))
        return src, bring.get("campaign") or campaign, bring["faction"], frame_face
    except Exception:
        return mod, campaign, template, False


def own_select_map(plan, campaign, new):
    """A brought faction is made from zero (a report: 'not a clone - pictures of the clone stayed'): its
    faction-select map is never its frame's copy (the frame's land lit), nor this map with no land lit - its own
    land is lit, the towns it is given. With the Art copy on, the New faction Apply draws it once its start is written
    (factionart.apply_opts, own_map: its land as the plan leaves it); without it, it is drawn here from the towns
    picked. A picture of its own given wins. The picture's path when drawn here, or None."""
    from . import log
    from .factionart import default_map_colour, map_drawing, map_name, secondary_colour
    target = map_name(plan.mod.campaign_dir(campaign), new)
    rel = os.path.relpath(target, plan.mod.data).replace("\\", "/")
    art = plan.opts.setdefault("art", {})
    if rel in art or plan.opts.get("copy_art", True):
        return None
    regions = list((plan.opts.get("start") or {}).get("regions") or [])
    colour = (plan.opts.get("select_map") or {}).get("colour") or default_map_colour(plan.opts.get("primary_colour"))
    try:
        # the line round its land in its secondary colour, as the game's own select maps have (and the Art tab's)
        outline = secondary_colour(plan, new) or plan.opts.get("secondary_colour")
        im = map_drawing(plan.mod, campaign, regions, tuple(colour), None, tuple(outline) if outline else None)
    except Exception:
        im = None
    if im is None:
        return None
    folder = os.path.join(log.logs_dir() or os.path.expanduser("~"), "brought_pictures")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "map_%s.png" % new)
    im.save(path)
    art[rel] = path
    plan.note(None, "%s's faction-select map: this map with its %d town(s) lit" % (new, len(regions)))
    return path


def own_culture(plan, src, faction, new):
    """new takes the brought faction's own culture in plan's descr_sm_factions.txt, when this mod has it (its frame's
    otherwise, said so)."""
    culture = None
    try:
        culture = src.culture(faction)
    except Exception:
        pass
    known = {c for _, c in plan.mod.factions() if c}
    sm = plan.edit(plan.mod.file("sm_factions"))
    if culture and culture in known:
        inside = False
        for i in range(len(sm)):
            t = tokens(sm.text(i))
            if t[:1] == ["faction"]:
                inside = len(t) > 1 and t[1].rstrip(",") == new
            elif inside and t[:1] == ["culture"] and t[1:2] != [culture]:
                sm.set(i, re.sub(r"(culture\s+)\S+", lambda m: m.group(1) + culture, sm.text(i), count=1))
                break
    elif culture:
        plan.warn(sm, "%s's culture %s is not in this mod - %s keeps its frame's culture" % (faction, culture, new))


def bring_culture_pictures(plan, src, faction):
    """The other mod's ui/<culture>/ pictures this mod (and the game under it) lacks, for the brought faction's culture
    when this mod has that culture: a culture the mod has but never plays (Medieval II's mesoamerican: no event
    pictures, no fort or watchtower icons, no interface) left the brought faction with 'Couldn't find image
    data/ui/mesoamerican/eventpics/...' and 'UI image failed to load ... #fort.tga'. Building cards only of the levels
    this mod's export_descr_buildings.txt has; a picture this mod has is never replaced. -> the number copied."""
    try:
        culture = src.culture(faction)
    except Exception:
        return 0
    if not culture or culture not in {c for _, c in plan.mod.factions() if c}:
        return 0                                        # a culture this mod lacks: the frame's (said by own_culture)
    from .buildings import read_buildings
    from .gamepacks import in_packs
    levels = set()
    edb = plan.mod.file("edb")
    if edb:
        try:
            levels = {lv.name.lower() for b in read_buildings(plan.files.get(edb) or plan.mod.load(edb))
                      for lv in b.levels}
        except Exception:
            levels = set()
    got = {}
    for d in reversed(src.dirs("ui/" + culture)):      # the game's first, the other mod's own over it
        for root, _, files in os.walk(d):
            rel = os.path.relpath(root, d).replace("\\", "/")
            for name in files:
                rp = name if rel == "." else rel + "/" + name
                if rp.lower().startswith("buildings/"):
                    stem = re.sub(r"_constructed$", "", os.path.splitext(name)[0].lstrip("#").lower())
                    if not any(stem == lv or stem.endswith("_" + lv) for lv in levels):
                        continue
                got[rp.lower()] = (rp, os.path.join(root, name))
    queued = {os.path.normcase(os.path.abspath(c[1])) for c in plan.copies}
    roots = plan.mod.roots()
    n = 0
    for rp, path in sorted(got.values()):
        rel = "ui/%s/%s" % (culture, rp)
        if plan.mod.find(rel) or in_packs(roots, rel):
            continue                                    # this mod's own (or the game's): kept
        dst = plan.mod.own(os.path.join(plan.mod.data, "ui", culture, *rp.split("/")))
        if os.path.normcase(os.path.abspath(dst)) in queued:
            continue
        plan.copy(path, dst)
        n += 1
    if n:
        plan.note(None, "%d picture(s) of the culture %s this mod lacked brought from the other mod's ui/%s/ (event "
                        "pictures, icons, portraits, interface)" % (n, culture, culture))
    return n


class Preview:
    """The mod as Apply will leave it for a brought faction's units and buildings - read only, for the window's tabs
    before Apply (the tester: only the Faction tab showed the brought faction, Units & armies and Buildings the
    frame's): load() gives the plan's edited export_descr_unit / export_descr_buildings / descr_sm_factions, the rest
    is the mod's own."""

    def __init__(self, plan):
        self.plan = plan

    def __getattr__(self, key):
        return getattr(self.plan.mod, key)

    def load(self, path):
        f = self.plan.files.get(path)
        return f if f is not None else self.plan.mod.load(path)

    def culture(self, faction):
        from .roster import culture_of
        return culture_of(self.plan, faction)


def preview(mod, template, new, bring):
    """A Preview of what Apply makes of the brought faction (bring as overlay takes it) on the frame template under
    the name new: the frame's lines in the game's lists, then its own culture, units and building rights - the same
    steps Apply runs, nothing written."""
    from . import clone
    from .moddata import ModData
    from .plan import Plan
    src = ModData(bring["src"])
    faction = bring["faction"]
    plan = Plan(mod, template, new, {"bring": bring})
    clone.sm_factions(plan)
    clone.edb_factions(plan)
    own_culture(plan, src, faction, new)
    shared, _, names = bring_units(plan, src, faction, new)
    recruit_owned(plan, new, shared)
    bring_buildings(plan, src, faction, new, names)
    return Preview(plan)


# what a brought faction's Apply is busy with, for the window's status line: progress(text) when set (it takes a
# while on a big mod - minutes on a slow PC with nothing shown)
progress = None


def _step(text):
    if progress is not None:
        try:
            progress(text)
        except Exception:
            pass


def overlay(plan, campaign, bring):
    """Lay the brought faction (bring = {'src': its data folder, 'faction', 'campaign'}) over plan.new, made on its
    frame (build.build calls this before the start is written)."""
    from .moddata import ModData
    src = ModData(bring["src"])
    faction, new = bring["faction"], plan.new
    from .packs import game_kind
    if game_kind(src) != game_kind(plan.mod):
        raise ValueError("a faction goes between mods of one game (this one is %s, %s's %s)" % (
            game_kind(plan.mod), faction, game_kind(src)))
    _step("its culture")
    own_culture(plan, src, faction, new)
    _step("its units, with their models and cards")
    shared, brought, names = bring_units(plan, src, faction, new)
    recruit_owned(plan, new, shared)
    _step("its men's textures in battle")
    bring_battle_textures(plan, src, faction, new)
    _step("its buildings")
    bring_buildings(plan, src, faction, new, names)
    _step("its texts")
    bring_texts(plan, src, faction, new)
    _step("its cards")
    bring_cards(plan, src, faction, new, shared)
    bring_agent_cards(plan, src, faction, new)
    _step("its family")
    plan.bring_start = start_of(plan, src, bring.get("campaign") or campaign, faction, new, names)
    if plan.opts.get("copy_art", True):                 # its pictures where the frame's copies went (yours win)
        _step("its pictures")
        from . import log
        folder = os.path.join(log.logs_dir() or os.path.expanduser("~"), "brought_pictures")
        art = plan.opts.setdefault("art", {})
        picks = art_picks(src, bring.get("campaign") or campaign, faction, new, folder,
                          frame=(plan.mod, plan.template))
        for rel, pic in picks.items():
            if rel in art:
                continue
            if not rel.startswith("symbol:") and _kind(pic) == _kind(rel):
                dst = os.path.join(plan.mod.data, *rel.split("/"))  # the same format: the file itself, byte for byte
                _put_over(plan, pic, dst)                # over the frame's copy queued there
            else:
                art[rel] = pic                          # a cut-out or another format: made to fit (Art's way)
        blank_frame_pictures(plan, campaign, set(art) | set(picks), folder)
        bring_culture_pictures(plan, src, faction)
    _step("its symbol, movies and ways")
    bring_sm_files(plan, src, faction, new)
    bring_sm_ways(plan, src, faction, new)
    bring_horde(plan, src, faction, new, names)
    own_select_map(plan, campaign, new)
    _step("its names")
    if not plan.opts.get("names"):                      # a name list typed in the window wins (clone.names wrote it):
        bring_names(plan, src, faction, new)            # the other mod's took its place and the leader typed from it
    else:                                               # was refused
        plan.note(None, "%s's name lists: the ones typed in the window (not %s's of the other mod)" % (new, faction))
    _step("its characters on the campaign map and in battle")
    bring_characters(plan, src, faction, new)
    bring_figures(plan, src, faction, new)
    _step("its townsfolk")
    bring_townsfolk(plan, src, faction, new)
    plan.note(None, "brought from %s: %s as %s (made on %s; %d unit(s) shared, %d brought). Not brought: its towns "
                    "and armies (placed on this map), scripts and events naming it" % (
                        os.path.basename(os.path.dirname(os.path.abspath(bring["src"]))) or bring["src"], faction,
                        new, plan.template, len(shared), len(brought)))


__all__ = ["factions", "frame_of", "window_fields", "own_units", "overlay", "preview", "Preview", "art_picks", "own_select_map", "select_screen_source"]
