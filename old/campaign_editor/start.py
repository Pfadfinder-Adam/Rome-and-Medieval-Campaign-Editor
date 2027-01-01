# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The new faction's start in descr_strat.txt: lists, block, settlements,
characters and diplomacy."""

import re
from types import SimpleNamespace

from .emergence import DEAD_WORDS
from .strat import FEMALE_KINDS, Strat, RE_XY, character_line, first_names, unit_line, village_block
from .textio import strip_comment, tokens


# a surname missing from the name list is not a stop (Rome the same: 'The
# surname %s wasn't found in the names database - This isn't fatal, but may be undesirable'); a missing FIRST name stays
# refused (the game crashes on it)
SURNAME_WHY = " (the game only notes it in its log: 'This isn't fatal')"

def _set_xy(text, xy):
    return RE_XY.sub("x %d, y %d" % xy, text, 1)


def _strip_sub_faction(text):
    return re.sub(r"(character\s*,?\s*)sub_faction\s+\S+\s*,\s*", r"\1", text, count=1)


def default_army(strat, template):
    """The unit lines of the template leader's army (or of its first general)."""
    fb = strat.faction(template)
    if not fb:
        return []
    chars = [c for c in fb.characters if c.role == "leader"] or [c for c in fb.characters if c.kind in ("named character", "general")]
    if not chars:
        return []
    c = chars[0]
    return [l for l in strat.lines[c.start:c.end] if tokens(l)[:1] == ["unit"]]


MAX_UNITS = 20          # the original games' stack; REX / M2EX: army_cap
ENGINE_UNITS = 40


def army_cap(mod):
    """The most units a stack (army, garrison, navy) may hold in this mod: 20 in the original games; with REX / M2EX
    40 - their 'ARMY SIZE = 40 UNITS' option (shared by both: 'HD_40_40'; the player picks
    it in the game's options; with 20 picked the units past 20 are left out with a line in the log, no crash -
    Check mod files says so). Wholesome Queen's campaign UI editor (40-card rack) pointed to it."""
    from .limits import engine_of
    try:
        return ENGINE_UNITS if engine_of(mod) else MAX_UNITS
    except Exception:
        return MAX_UNITS


def unit_upkeep(edu):
    """{unit type: upkeep} from stat_cost (turns, cost, upkeep, ...)."""
    out, cur = {}, None
    for l in edu.texts():
        t = tokens(l)
        if t[:1] == ["type"]:
            cur = " ".join(strip_comment(l).split()[1:])
        elif t[:1] == ["stat_cost"] and cur and len(t) >= 4:
            try:
                out[cur] = int(t[3])
            except ValueError:
                pass
    return out


def template_pool(strat, template, upkeep):
    """[[unit line, count]] of the template's own starting armies, bodyguards
    of named characters left out, cheapest upkeep first."""
    pool = {}
    fb = strat.faction(template)
    for c in fb.characters if fb else []:
        if c.kind not in ("named character", "general"):
            continue                        # admirals' fleets and agents are not an army's pool
        units = _units(strat.lines[c.start:c.end])
        if c.named and units:
            units = units[1:]
        for l in units:
            name = unit_name(l)
            pool.setdefault(name, [l, 0])
            pool[name][1] += 1
    return sorted(pool.values(), key=lambda e: (upkeep.get(unit_name(e[0]), 0), unit_name(e[0])))


def _own_garrison(plan, f, s, template, region, st, block_raw, start, own_held):
    """A town taken with its own garrison ('garrisoned_army' + unit lines in its block, no captain - both games read
    it): a garrison picked by hand goes there; else its units give way to the new faction's own, as an army's do
    (start['garrison'] == 'keep' leaves them). An emptied one goes whole (Rome refuses 'garrisoned_army' with no
    unit). Returns the block's raw lines."""
    texts = f.texts()[st.start:st.end]
    a, b = st.garrison_at - st.start, st.garrison_end - st.start
    old = texts[a:b]
    pad = next((u[:len(u) - len(u.lstrip())] for u in old if tokens(u)[:1] == ["unit"]), "\t")
    picked = (start.get("garrisons") or {}).get(region)
    if picked is not None:
        lines = [unit_line(u, "\t", "\t\t\t") for u in picked][:army_cap(plan.mod)]
        why = "your garrison of %d unit(s) holds the town (its own garrison, no captain)" % len(lines)
    elif start.get("garrison", "replace") == "keep":
        own_held.add(region)
        return block_raw
    else:
        edu = plan.files.get(plan.mod.file("edu")) if plan.mod.file("edu") else None
        lines = brought_garrison(plan)
        if lines is None:
            lines = [u.strip() for u in cheap_garrison(s, template, unit_upkeep(edu) if edu is not None else {},
                                                       len(st.garrison))]
        if not lines:
            own_held.add(region)
            return block_raw
        why = "%d unit(s) of %s's own instead of the old garrison (the town's own, no captain)" % (
            len(lines), plan.new if getattr(plan, "bring_start", None) else template)
    new = [old[0]] + [pad + u for u in lines] if lines else []
    plan.note(f, "%s: %s" % (region, why if lines else "its old garrison leaves - the town is empty"))
    if lines:
        own_held.add(region)
    return block_raw[:a] + [f.make(x) for x in new] + block_raw[b:]


def brought_garrison(plan):
    """A faction brought from another mod (factionbring sets plan.bring_start = {'pool': [(its unit here, upkeep)],
    'bodyguard': unit line, 'family': [...]}): a town's garrison is drawn from its own units the way an empty town
    given on the map gets one (edit.AUTO_GARRISON: 3-6 units, their upkeep capped) - None when not brought."""
    b = getattr(plan, "bring_start", None)
    if not b:
        return None
    import random
    from .edit import AUTO_GARRISON
    from .masstown import random_garrison
    return ["unit\t\t%s\t\t\t\texp 0 armour 0 weapon_lvl 0" % u
            for u in random_garrison(b["pool"], *AUTO_GARRISON, random.Random())]


def cheap_garrison(strat, template, upkeep, n):
    """n unit lines from the template pool: the cheapest few, one of each in turn."""
    order = [e[0] for e in template_pool(strat, template, upkeep)][:3]
    return [order[i % len(order)] for i in range(n)] if order else []


def balanced_army(strat, template, new_towns, upkeep, garrison):
    """A leader's army sized like the other factions' start, not a copy of the
    template leader's (often among the strongest in the mod).

    Target: the median size and upkeep of the leader armies of factions with
    about as many towns (up to max(3, towns + 2)). The garrison that joins
    with the capital counts toward it. The rest is the template leader's
    bodyguard plus an escort from the units of the template's own starting
    armies (bodyguards left out), cheapest first, one of each in turn.
    Returns (unit lines, target units, target upkeep)."""
    def army(c):
        return _units(strat.lines[c.start:c.end])

    def cost(lines):
        return sum(upkeep.get(unit_name(l), 0) for l in lines)

    limit = max(3, new_towns + 2)
    leaders = [army(c) for fb in strat.factions if fb.name != "slave" and len(fb.settlements) <= limit
               for c in fb.characters if c.role == "leader"]
    leaders = [a for a in leaders if a] or [army(c) for fb in strat.factions for c in fb.characters
                                            if c.role == "leader" and army(c)]
    if not leaders:
        return default_army(strat, template), 0, 0
    sizes = sorted(len(a) for a in leaders)
    costs = sorted(cost(a) for a in leaders)
    size_t, cost_t = sizes[len(sizes) // 2], costs[len(costs) // 2]

    lead = default_army(strat, template)
    out = lead[:1]                                    # the bodyguard
    have_n = len(out) + len(garrison)
    have_c = cost(out) + cost(garrison)
    order = template_pool(strat, template, upkeep)
    while have_n < size_t and any(e[1] for e in order):
        for e in order:
            if not e[1] or have_n >= size_t:
                continue
            c = upkeep.get(unit_name(e[0]), 0)
            if have_c + c > cost_t * 1.1 and have_n > 1:
                have_n = size_t                       # the budget is spent
                break
            out.append(e[0])
            e[1] -= 1
            have_n += 1
            have_c += c
    return out, size_t, cost_t


def _family(plan, f, brought, capital, place, start):
    """The brought faction's family members other than the leader and the heir (named characters with their
    traits, each with his bodyguard), its records (wives, the dead) and the family tree's relative lines - the men
    placed beside the capital. -> (the men's raw lines, the records' and relatives' raw lines - these go after every
    character of the block: the game crashes on a character after the family tree)."""
    out = []
    taken = {(start.get(r) or {}).get("name", "").strip() for r in ("leader", "heir")}
    men = [m for m in brought["family"]["men"] if m["name"] not in taken]
    for m in men:
        xy = place(capital, m["name"])
        out.append(f.make(_set_xy(m["line"], xy)))
        out.extend(f.make(x) for x in m["rest"])
        out.append(f.make("army"))
        out.append(f.make(m["bodyguard"]))
        out.append(f.make(""))
    tree = [f.make(x) for x in brought["family"]["records"] + brought["family"]["relatives"]]
    if tree:
        tree.append(f.make(""))
    if men or tree:
        plan.note(f, "%s's family from the other mod beside %s: %d man / men with their bodyguards, %d record(s), "
                     "%d family-tree line(s)" % (plan.new, capital, len(men), len(brought["family"]["records"]),
                                                 len(brought["family"]["relatives"])))
    return out, tree


def in_any_list(plan, name):
    """Whether a men's first name is in some list of descr_names.txt as this plan leaves it - '_' and space alike,
    as the game matches it. The game looks a name up over EVERY list (a mod's leaders may wear names of another
    list): only a name in no list crashes it."""
    from .moddata import all_pools
    from .namelists import _same
    path = plan.mod.file("names")
    if not path:
        return False
    f = plan.files.get(path) or plan.mod.load(path)
    want = _same(name)
    return any(_same(k) == want for pools in all_pools(f.texts()).values() for k in pools.get("characters", []))


def _own_name(plan, f, chunk, name, kind, pool, used, owner=None):
    """A character who joins a new faction with a town (a clone or a brought one), his first name not in its name
    list (a Gaul's captain joining the Celts): he takes a free name of its own list - a character of a faction whose
    list lacks his name crashes the game as the campaign loads ('Couldn't find name ... in the names database').
    owner: the faction he joins (the plan's new one when None). -> (chunk, name)."""
    owner = owner or plan.new
    from .namelists import _same, strat_name
    names = first_names(pool, kind)
    first = strat_name(name, names)[0]
    if not names or _same(first) in map(_same, names):
        return chunk, name
    fresh = next((n for n in names if n not in used), None)
    if fresh is None:
        plan.warn(f, "%s keeps his name - %s's name list has no free one" % (name, owner))
        return chunk, name
    used.add(fresh)
    head = chunk[0]
    chunk = [head.replace(name, fresh, 1)] + list(chunk[1:])
    plan.note(f, "%s takes the name %s from %s's own name list" % (name, fresh, owner))
    return chunk, fresh


def _has_army(lines):
    return any(tokens(l)[:1] == ["army"] for l in lines)


def _units(lines):
    return [l for l in lines if tokens(l)[:1] == ["unit"]]


def unit_entry(line):
    """The unit of a line with its exp / armour / weapon (strat.unit_entry) - what a garrison or an army window
    carries, so a change keeps each unit's numbers."""
    from .strat import unit_entry as _e
    return _e(line)


def unit_name(line):
    """'unit   east horse archer   exp 0 armour 0 weapon_lvl 0' -> 'east horse archer'."""
    body = line.strip()[len("unit"):].strip()
    m = re.split(r"\s+exp\s+\d+", body)
    return m[0].strip()


def _with_buildings(plan, f, region, raw, picked, size=None):
    """The settlement block with the buildings picked by hand, checked against
    export_descr_buildings: the level exists, the faction may build it, and the
    settlement is big enough."""
    from .buildings import available, castle_fits, ranks_ok, read_buildings, set_buildings, sized, with_kind
    edb = plan.files.get(plan.mod.file("edb")) or (plan.mod.load(plan.mod.file("edb")) if plan.mod.file("edb") else None)
    known = {b.name: b for b in read_buildings(edb)} if edb is not None else {}
    kind = (plan.opts.get("kinds") or {}).get(region)
    if kind:                                  # Medieval II: a city or a castle (the header, buildings converted)
        raw, picked = with_kind(plan, f, region, raw, kind, picked, known, size)
    raw, town_level = sized(plan, f, region, raw, picked or [], size, known)
    castle_fits(plan, region, raw, town_level, known)
    if picked is None:
        return raw
    culture = plan.mod.culture(plan.template)
    for chain, level in picked:
        b = known.get(chain)
        lv = b.level(level) if b else None
        if known and not lv:
            raise ValueError("%s: %s %s is not in export_descr_buildings.txt" % (region, chain, level))
        if lv and not available(lv, plan.new, culture, plan.template):
            plan.warn(f, "%s: %s is not for %s's faction list (%s)" % (region, level, plan.template, lv.requires))
        if lv and not chain.lower().startswith("core") and not ranks_ok(lv, town_level):
            plan.warn(f, "%s: %s needs a %s, the settlement is a %s" % (region, level, lv.settlement_min, town_level))
    if len({c for c, _ in picked}) != len(picked):
        # the game does not check it (the game creates each building line as
        # it comes): said, not refused
        plan.warn(f, "%s: two levels of one building chain - the game puts up both as written" % region)
    plan.note(f, "%s: %d building(s) set by hand (%s)" % (region, len(picked), town_level))
    return set_buildings(raw, picked, f.make)


def build_start(plan, campaign, start):
    """start = {
        'regions': [...], 'capital': region,
        'leader': {'name': 'First Surname', 'age': 40},
        'heir': {...} or None,
        'army': [unit lines] or None (template leader's army),
        'denari': 5000, 'ai': 'balanced smith' or None,
        'playable': True, 'diplomacy': 'neutral' | 'template',
        'way': 'map' | 'event' | 'shadow' | 'revolt' (emergence.py; not 'map': no towns, no leader, starts dead),
        'of': the faction it shadows / splits off, 're_emergent': may come back, 'date' / 'region': its event}"""
    mod, t, new = plan.mod, plan.template, plan.new
    path = mod.campaign_file(campaign, "descr_strat.txt")
    f = plan.edit(path)
    s = Strat(f)
    if s.faction(new):
        raise ValueError("descr_strat.txt already has a faction block for %s" % new)
    tb, hf = s.faction(t), f
    if not tb:
        # the template plays in no block of this campaign (a culture none of whose factions plays here: New faction
        # from zero picks such a frame - R-20261218, 'poland does not play'): its header lines come from the
        # campaign it plays in, else a plain header; nothing else of the template's block is needed for a new start
        for camp in mod.campaigns():
            try:
                of = mod.load(mod.campaign_file(camp, "descr_strat.txt"))
                ob = Strat(of).faction(t) if camp != campaign else None
            except Exception:
                ob = None
            if ob:
                tb, hf = ob, of
                plan.note(f, "%s plays in no block of %s: its header lines are taken from the campaign %s"
                          % (t, campaign, camp))
                break
        else:
            if t not in [n for n, _ in mod.factions()]:
                raise ValueError("%s does not play in the campaign %s (descr_strat.txt has no block for it), so it "
                                 "cannot be the template here - pick a faction of this campaign" % (t, campaign))
            tb = SimpleNamespace(start=0, end=0, header="faction\t%s, balanced smith" % t)
            plan.note(f, "%s plays in no campaign: %s gets a plain header (AI balanced smith)" % (t, new))
    head_lines = []                                # the template's header lines but faction / denari (read now,
    for i in range(tb.start + 1, tb.end):         # before any line of the file moves)
        tk = tokens(strip_comment(hf.text(i)))
        if not tk:
            continue
        if tk[0] in ("settlement", "character", "character_record", "relative", "army", "navy", "fleet") or \
                tk[0].startswith("{"):
            break
        if tk[0] == "superfaction" and not start.get("superfaction"):
            # the template's tie to its master (Rome: a Roman house under romans_senate - shared sight, wars together,
            # the Senate's missions) is the template's own: a new faction stands alone unless asked
            plan.note(f, "%s's 'superfaction %s' not taken: %s is no house of %s (New faction: tick 'one of %s's "
                         "houses' for that)" % (t, " ".join(tk[1:]), new, " ".join(tk[1:]), " ".join(tk[1:])))
            continue
        if tk[0] != "denari" and tk[0] not in DEAD_WORDS:      # dead at the start: the new faction's own choice
            head_lines.append(hf.text(i).rstrip("\r"))
    if start.get("way", "map") != "map":
        return _later_start(plan, f, s, tb, start, head_lines)
    from .regionedit import plan_land
    tiles, own = plan_land(plan, campaign)          # new regions of the same Apply count as regions
    new_regions = {r["name"] for r in (plan.opts.get("regions") or {}).get("new") or []}
    img = mod.region_map(campaign)
    plan.note(f, "map: %s (%dx%d)" % (mod.rel(mod.campaign_file(campaign, "map_regions.tga")), img.width, img.height))
    regions = list(start.get("regions") or [])
    if not regions:
        raise ValueError("pick at least one starting settlement")
    capital = start.get("capital") or regions[0]
    if capital not in regions:
        regions.insert(0, capital)
    else:
        regions.remove(capital)
        regions.insert(0, capital)

    picked_buildings = {r: [tuple(x) for x in v] for r, v in (start.get("buildings") or {}).items()}
    sizes = start.get("sizes") or {}
    moved_blocks = []          # raw lines of settlement blocks
    own_held = set()           # towns their own garrison holds (garrisoned_army in the block, no captain)
    joined = {}                # region -> raw character chunks that join with the town
    removals = []              # (start, end) ranges to delete
    edits = {}                 # line index -> new text (relocated characters)
    relocate = []              # (region, character) the old owner keeps
    losers = {}
    for r in regions:
        st = s.settlement_of(r)
        if st is None:
            if (r not in plan.mod.regions(campaign) and r not in new_regions) or not tiles.get(r):
                raise ValueError("%s is not a region of this campaign's map" % r)
            # the game makes such a region a rebel village: write that village out
            st = SimpleNamespace(owner="slave", start=None, end=None)
            block_raw = [f.make(l) for l in village_block(r, new)]
            plan.note(f, "%s: the rebel village (no settlement in descr_strat.txt) is written as a village" % r)
        else:
            if st.owner == new:
                continue
            block_raw = list(f.raw[st.start:st.end])
            if st.garrison_at is not None:
                block_raw = _own_garrison(plan, f, s, t, r, st, block_raw, start, own_held)
        if r in picked_buildings or r in sizes or r in (plan.opts.get("kinds") or {}):
            block_raw = _with_buildings(plan, f, r, block_raw, picked_buildings.get(r), sizes.get(r))
        moved_blocks.append(block_raw)
        if st.start is not None:
            removals.append((st.start, st.end))
        losers.setdefault(st.owner, []).append(r)
        tile = tiles.get(r)
        if not tile:
            plan.warn(f, "%s: no city pixel found in map_regions.tga - characters there were not checked" % r)
            continue
        for c in s.characters_at(tile):
            if c.owner == st.owner and (not c.named or st.owner == "slave") and c.role is None:
                chunk = list(f.raw[c.start:c.end])
                chunk[0] = _strip_sub_faction(chunk[0])
                joined.setdefault(r, []).append((c.name, c.kind, chunk))
                removals.append((c.start, c.end))
            else:
                relocate.append((r, c))
    for owner, rs in losers.items():
        fb = s.faction(owner)
        left = [x for x in fb.settlements if x.region not in regions]
        plan.note(f, "%s gives up %s" % (owner, ", ".join(rs)))
        if owner != "slave" and not left:
            plan.warn(f, "%s is left with no settlement - it starts as a horde or dies on turn 1" % owner)

    # A settlement takes one army at the start: a second army placed on a
    # garrisoned city tile is refused by the game and stays stuck on the tile.
    # Characters with an army that do not garrison a town stand on a free
    # tile of its region instead.
    removed = set()
    for a, b in removals:
        removed.update(range(a, b))
    armies_at = set()          # tiles with an army that stays where it is
    taken = set(tiles.values())
    for fb in s.factions:
        for c in fb.characters:
            if c.start in removed or not c.xy:
                continue
            taken.add(c.xy)
            if _has_army(s.lines[c.start:c.end]) and not any(c is x for _, x in relocate):
                armies_at.add(c.xy)

    def place(region, what):
        xy = mod.free_tile(campaign, region, taken, start=tiles.get(region), own=own(region))
        if not xy:
            raise ValueError("%s: no free land tile next to %s for %s - pick another town or edit "
                             "descr_strat.txt by hand" % (region, region, what))
        taken.add(xy)
        return xy

    for r, c in relocate:
        owner = s.faction(c.owner)
        keep = [x.region for x in owner.settlements if x.region not in regions and tiles.get(x.region)]
        if not keep:                   # no town of his own left: he steps out onto the land beside it (Discord: a
            xy = place(r, c.name)      # one-town faction's leader refused the whole new faction)
            edits[c.start] = _set_xy(f.text(c.start), xy)
            plan.warn(f, "%s: %s of %s stood in the town and %s has no other town - he now stands next to it "
                         "(%d, %d)" % (r, c.name, c.owner, c.owner, xy[0], xy[1]))
            continue
        xy = tiles[keep[0]]
        where = keep[0]
        if _has_army(s.lines[c.start:c.end]):
            if xy in armies_at:
                xy = place(keep[0], c.name)
                where = "next to " + keep[0]
            else:
                armies_at.add(xy)
        edits[c.start] = _set_xy(f.text(c.start), xy)
        plan.note(f, "%s: %s of %s moved to %s" % (r, c.name, c.owner, where))

    # ---- the new faction's own characters ----
    cap_xy = tiles.get(capital)
    if not cap_xy:
        raise ValueError("no city pixel for the capital %s in map_regions.tga" % capital)
    mode = start.get("army_mode") or "balanced"
    brought = getattr(plan, "bring_start", None)
    template_army = [brought["bodyguard"]] if brought and brought.get("bodyguard") else default_army(s, t)
    if not template_army and hf is not f:           # the template plays in another campaign: its leader's army there
        template_army = default_army(Strat(hf), t)
    if not template_army and not s.faction(t):      # it plays nowhere: its bodyguard unit from the unit file
        from .edit import bodyguard_unit
        try:
            bg = bodyguard_unit(mod, campaign, t)
        except Exception:
            bg = None
        if bg:
            template_army = ["unit\t\t%s\t\t\t\texp 0 armour 0 weapon_lvl 0" % bg]
    if not template_army and not start.get("army"):
        plan.warn(f, "the template leader has no army to copy - the leader starts with no units")
    pool = plan.name_pool(new) or plan.name_pool(t)
    pool_of = new if plan.name_pool(new) else t          # whose list the names are checked against, said so

    def merge(role_units, region, into):
        """Fold the armies that join with `region` into `into`'s units; the
        characters that led them are dropped. Agents without an army stay."""
        units = list(role_units)
        for name, kind, chunk in joined.get(region, []):
            if not _has_army(chunk):
                continue
            extra = _units(chunk)
            room = army_cap(plan.mod) - len(units)
            units.extend(extra[:max(room, 0)])
            plan.note(f, "%s: %s (%s) hands his %d unit(s) to %s"
                      % (region, name, kind, min(len(extra), max(room, 0)), into))
            if len(extra) > room:
                plan.warn(f, "%s: %d unit(s) of %s's garrison dropped - an army holds %d"
                          % (region, len(extra) - max(room, 0), name, army_cap(plan.mod)))
        joined[region] = [j for j in joined.get(region, []) if not _has_army(j[2])]
        return units

    # The towns' old garrisons (rebel levies, often costly mercenaries) give
    # way to the new faction's own units unless start['garrison'] == 'keep'.
    replace = start.get("garrison", "replace") != "keep"
    if replace:
        edu = plan.files.get(mod.file("edu"))
        upkeep_all = unit_upkeep(edu) if edu is not None else {}
        for r in regions:
            if r in (start.get("garrisons") or {}):
                continue                    # a garrison picked by hand replaces it below
            kept = []
            for name, kind, chunk in joined.get(r, []):
                units = _units(chunk)
                if not _has_army(chunk) or not units:
                    kept.append((name, kind, chunk))
                    continue
                if r == capital:
                    plan.note(f, "%s: %s (%s) and his %d unit(s) leave - the leader's army holds the town"
                              % (r, name, kind, len(units)))
                    continue
                fresh = brought_garrison(plan)
                if fresh is None:
                    fresh = cheap_garrison(s, t, upkeep_all, len(units))
                if not fresh:
                    kept.append((name, kind, chunk))
                    continue
                head = [l for l in chunk if tokens(l)[:1] != ["unit"]]
                at = next(i for i, l in enumerate(head) if tokens(l)[:1] == ["army"]) + 1
                chunk = head[:at] + fresh + head[at:]
                plan.note(f, "%s: %s keeps the town with %d unit(s) of %s's own instead of the old garrison"
                          % (r, name, len(fresh), new if brought else t))
                kept.append((name, kind, chunk))
            joined[r] = kept

    # who stands where: the leader garrisons the capital, the heir the next
    # chosen town, or a free tile by the capital when there is only one town
    spots = {"leader": (capital, cap_xy)}
    if start.get("heir"):
        if len(regions) > 1 and tiles.get(regions[1]) and not brought:   # a brought family stands by the capital
            spots["heir"] = (regions[1], tiles[regions[1]])
        else:
            spots["heir"] = (None, place(capital, "the heir"))
    held = {spots[r][0] for r in spots if spots[r][0]}          # towns one of our characters holds

    # Garrisons picked by hand: start['garrisons'] = {region: [unit type, ...]}.
    # In a town our leader or heir holds, they follow the bodyguard; elsewhere
    # they replace the old garrison, or a new captain leads them.
    custom = {}
    for r, types in (start.get("garrisons") or {}).items():
        if r not in regions:
            continue
        room = army_cap(plan.mod) - (1 if r in held else 0)
        custom[r] = [unit_line(tp) for tp in types][:room]
        if len(types) > room:
            plan.warn(f, "%s: %d unit(s) over the %d an army holds were left out" % (r, len(types) - room, army_cap(plan.mod)))
    captains = first_names(pool, "general")
    used = {c.name.split()[0] for fb in s.factions for c in fb.characters if c.name}
    used |= {start[r]["name"].split()[0] for r in ("leader", "heir") if start.get(r) and start[r].get("name")}
    # and the armies / agents placed by hand (written later): a captain never takes one of their names
    used |= {c["name"].split()[0] for c in start.get("characters") or [] if (c.get("name") or "").strip()}
    if brought:                                      # and the brought family's (on the map or in its records)
        fam = brought.get("family") or {}
        used |= {m["name"].split()[0] for m in fam.get("men", []) if m.get("name")}
        used |= {strip_comment(x).split(None, 1)[1].split(",")[0].split()[0] for x in fam.get("records", [])
                 if len(strip_comment(x).split(None, 1)) > 1}
    for r, lines in custom.items():
        agents = [j for j in joined.get(r, []) if not _has_army(j[2])]
        armies = [j for j in joined.get(r, []) if _has_army(j[2])]
        if r in own_held and r in (start.get("garrisons") or {}):
            continue                    # the picked units went into the town's own garrison (_own_garrison)
        for name, kind, chunk in (armies if r in held else armies[1:]):
            plan.note(f, "%s: %s (%s) and his old garrison leave - your garrison holds the town" % (r, name, kind))
        if r in held:
            joined[r] = agents
            continue
        if armies:
            name, kind, chunk = armies[0]
            head = [l for l in chunk if tokens(l)[:1] != ["unit"]]
            at = next(i for i, l in enumerate(head) if tokens(l)[:1] == ["army"]) + 1
            chunk = head[:at] + [f.make(l) for l in lines] + head[at:]
            plan.note(f, "%s: %s leads your garrison of %d unit(s)" % (r, name, len(lines)))
        else:
            name = next((n for n in captains if n not in used), captains[0] if captains else None)
            if not name:
                raise ValueError("%s: no name in the %s name list for a captain to lead the garrison" % (r, t))
            used.add(name)
            kind = "general"
            chunk = [f.make(character_line(f, name, "general", 30, tiles[r])),
                     f.make("army")] + [f.make(l) for l in lines]
            plan.note(f, "%s: captain %s leads your garrison of %d unit(s)" % (r, name, len(lines)))
        joined[r] = agents + [(name, kind, chunk)]

    heads = []                          # the leader's and the heir's lines (own() is the land's: a list here broke place())
    for role in ("leader", "heir"):
        who = start.get(role)
        if not who:
            continue
        from .namelists import _same, strat_name
        name = who["name"].strip()
        # a first name of two words in the list ('Ac Yanto') is written as the game splits it ('Ac_Yanto')
        first, rest, written = strat_name(name, (pool or {}).get("characters", []))
        if pool and _same(first) not in map(_same, pool.get("characters", [])) and not in_any_list(plan, first):
            raise ValueError("%s: '%s' is not in the %s name list - the game crashes on names it has no "
                             "string for; pick one from the list" % (role, first, pool_of))
        if rest and pool and rest not in pool.get("surnames", []):
            plan.warn(None, "%s: surname '%s' is not in the %s surname list - the game shows no surname%s"
                      % (role, rest, pool_of, SURNAME_WHY))
        region, xy = spots[role]
        if region in custom:
            units = template_army[:1] + custom[region]                # bodyguard + your garrison
            plan.note(f, "%s's army: bodyguard + your garrison of %d unit(s)" % (role, len(custom[region])))
        elif role == "heir":
            units = template_army[:1]                               # the bodyguard
        elif start.get("army"):
            units = list(start["army"])
        elif mode == "template":
            units = list(template_army)
        elif mode == "bodyguard":
            units = template_army[:1]
        elif brought:                                    # its bodyguard + the capital's garrison of its own units
            units = template_army[:1] + (brought_garrison(plan) or [])
            plan.note(f, "leader's army: bodyguard + %d unit(s) of %s's own (drawn as for an empty town)"
                      % (len(units) - 1, new))
        else:
            garrison = [u for _, _, c in joined.get(capital, []) if _has_army(c) for u in _units(c)]
            edu = plan.files.get(mod.file("edu"))
            upkeep = unit_upkeep(edu) if edu is not None else {}
            units, size_t, cost_t = balanced_army(s, t, len(regions), upkeep, garrison)
            plan.note(f, "leader's army: bodyguard + %d unit(s) (target like similar factions: %d units, "
                         "upkeep %d%s)" % (len(units) - 1, size_t, cost_t,
                                           ", the town's garrison included" if garrison else ""))
        if region:
            units = merge(units, region, name)
        heads.append(f.make(";;\t%s" % role))
        heads.append(f.make(character_line(f, written, "named character", who.get("age", 30), xy, role=role)))
        mine = next((m for m in (brought or {}).get("family", {}).get("men", []) if m["name"] == name), None)
        if mine:                                         # a brought faction's leader / heir: his own traits
            heads.extend(f.make(x) for x in mine["rest"])
        if units:
            heads.append(f.make("army"))
            heads.extend(f.make(u.rstrip("\r")) for u in units)
        heads.append(f.make(""))
        if role == "heir" and not region:
            plan.note(f, "heir %s stands next to %s (a town holds one army)" % (name, capital))
    if not heads:
        raise ValueError("the new faction needs a leader")
    if not start.get("characters") and not (start.get("heir") or {}).get("name"):
        plan.note(f, "AI: %s starts with one army, led by its faction leader: the computer seldom sends its leader out "
                     "of his town, so an AI-run %s may stand still. Give it a general with an army of his own (Units "
                     "& armies > New army, or an heir) to make it expand." % (new, new))

    header = tokens(tb.header)
    ai = start.get("ai") or " ".join(header[2:]) or "balanced smith"
    # the template's other header lines come along (M2TW: ai_label - the campaign AI's rule set in
    # descr_campaign_ai_db.xml, 'default' when missing; denari_kings_purse - its money every turn), in the games' order
    from .strat import ordered_header
    block = [f.make(";#######################################################################################>"),
             f.make("faction\t%s, %s" % (new, ai))] + \
        [f.make(t_) for t_ in ordered_header(["denari\t%d" % int(start.get("denari", 5000))] + head_lines)]
    block.append(f.make(""))
    for b in moved_blocks:
        block.extend(b)
        block.append(f.make(""))
    block.extend(heads)
    if start.get("characters"):
        armies_now = {c.xy for x in s.factions for c in x.characters
                      if c.xy and _has_army(s.lines[c.start:c.end]) and c.start not in removed}
        armies_now |= {spots[r][1] for r in spots}
        block.extend(extra_characters(plan, f, campaign, start["characters"], pool, armies_now))
    if brought and brought.get("family"):           # the rest of its family, beside the capital
        men, tree = _family(plan, f, brought, capital, place, start)
        block.extend(men)
    for r in regions:
        # a town without one of our own characters keeps its first joined army
        # as the garrison; any further armies there fold into that one
        group = joined.get(r, [])
        lead = next((j for j in group if _has_army(j[2])), None)
        for name, kind, chunk in group:
            if lead and _has_army(chunk) and chunk is not lead[2]:
                continue
            if lead and chunk is lead[2]:
                extra = [u for _, _, c in group if c is not chunk and _has_army(c) for u in _units(c)]
                room = max(army_cap(plan.mod) - len(_units(chunk)), 0)
                chunk = chunk + extra[:room]
                if len(extra) > room:
                    plan.warn(f, "%s: %d garrison unit(s) dropped - an army holds %d"
                              % (r, len(extra) - room, army_cap(plan.mod)))
            # its own name list: a name of another list is renamed - a clone too (a report: captain Acamus
            # joined epiros with Bruttium, his name not in its list, and Rome crashed as the campaign loaded)
            chunk, name = _own_name(plan, f, chunk, name, kind, pool, used)
            block.extend(chunk)
            block.append(f.make(""))
            plan.note(f, "%s: %s (%s) joins %s with the town" % (r, name, kind, new))
    if brought and brought.get("family"):           # its records and family tree after every character
        block.extend(tree)
    block.append(f.make(";#######################################################################################<"))
    block.append(f.make(""))

    # ---- write: edits and removals bottom-up, then the new block before slave ----
    for i, text in edits.items():
        f.set(i, text)
    slave = s.faction("slave")
    at = slave.start if slave else s.factions[-1].end
    # slave's own banner comments stay with it; the previous block's closing
    # banner (a comment ending in "<") stays with that block
    while at > 0 and f.text(at - 1).lstrip().startswith(";") and not f.text(at - 1).rstrip().endswith("<"):
        at -= 1
    shift = 0
    for a, b in sorted(removals, reverse=True):
        del f.raw[a:b]
        if a < at:
            shift += b - a
    at -= shift
    f.insert_raw(at, block)
    plan.note(f, "faction block for %s: %d settlement(s), capital %s, leader %s"
              % (new, len(moved_blocks), capital, start["leader"]["name"]))

    _lists_and_diplomacy(plan, f, start)


def _lists_and_diplomacy(plan, f, start):
    """The new faction into the playable / nonplayable list (after the template) and its diplomacy (indices from a
    fresh scan)."""
    t, new = plan.template, plan.new
    s = Strat(f)
    lst = s.playable if start.get("playable", True) else s.nonplayable
    if lst:
        items = lst["items"]
        after = next((j for j, n in items if n == t), None)
        if after is None:
            before_slave = [j for j, n in items if n == "slave"]
            after = (before_slave[0] - 1) if before_slave else (items[-1][0] if items else lst["start"])
        indent = re.match(r"\s*", f.text(items[0][0])).group(0) if items else "\t"
        f.insert(after + 1, [indent + new])
        plan.note(f, "%s added to the %s list" % (new, "playable" if start.get("playable", True) else "nonplayable"))
    s = Strat(f)
    from .diplomacy import KINDS, _line, rebels, set_relations, value_of
    if start.get("diplomacy") == "template":
        dip = s.diplomacy_lines()
        add = {k: [] for k in KINDS}
        for i, kind, a, value, targets in dip:
            v = value_of(kind, value)
            if v is None:
                continue
            if a == t:
                tg = [x for x in targets if x not in (new, t)]
                if tg:
                    add[kind].append(_line(kind, new, v, tg))
            elif t in targets and a != new:
                add[kind].append(_line(kind, a, v, [new]))
        for kind in ("faction_relationships", "faction_standings", "core_attitudes"):
            if not add[kind]:
                continue
            s = Strat(f)
            last = max((i for i, k, _, _, _ in s.diplomacy_lines() if k == kind), default=len(f) - 1)
            f.insert(last + 1, add[kind])
            plan.note(f, "%d %s line(s) for %s" % (len(add[kind]), kind, new))
    else:                                 # neutral to all, the rebels' enemy as every faction of the game is
        set_relations(plan, f, new, rebels(s, new))


def _later_start(plan, f, s, tb, start, head_lines):
    """A new faction that appears later (start['way'] 'event' | 'shadow' | 'revolt', start['of'] its partner,
    start['re_emergent'], start['date'] / start['region'] of the event): its descr_strat block starts dead - no
    towns, no characters, only its money - it goes on the nonplayable list, and descr_sm_factions / descr_events get
    their lines (emergence.py)."""
    from . import emergence
    new, campaign = plan.new, plan.campaign
    way = start["way"]
    if way not in emergence.ways_for(plan.mod):
        raise ValueError("%s cannot come into the campaign later here: %s" % (new, emergence.NOT_ROME))
    ai = start.get("ai") or " ".join(tokens(tb.header)[2:]) or "balanced smith"
    dead = ["dead_until_resurrected"] + (["re_emergent"] if start.get("re_emergent") else [])
    from .strat import ordered_header
    block = [f.make(";#######################################################################################>"),
             f.make("faction\t%s, %s" % (new, ai))] + \
        [f.make(x) for x in ordered_header(dead + ["denari\t%d" % int(start.get("denari", 5000))] + head_lines)] + \
        [f.make(";#######################################################################################<"),
         f.make("")]
    slave = s.faction("slave")
    at = slave.start if slave else s.factions[-1].end
    while at > 0 and f.text(at - 1).lstrip().startswith(";") and not f.text(at - 1).rstrip().endswith("<"):
        at -= 1
    f.insert_raw(at, block)
    plan.note(f, "faction block for %s: %s - no towns, no characters" % (new, emergence.describe(way, start.get("of"))))
    if start.get("playable"):
        plan.note(f, "%s goes on the nonplayable list: it starts dead (the games' own later factions are all "
                     "nonplayable)" % new)
    _lists_and_diplomacy(plan, f, dict(start, playable=False))
    emergence.set_way(plan, new, way, start.get("of"), both_ok=bool(start.get("both_ok")))
    if way == "shadow":                  # a shadow has no victory conditions (the game stops reading the file)
        from .wincond import drop
        drop(plan, campaign, new)
    if way == "event":
        emergence.set_event(plan, campaign, new, start.get("date"), start.get("region"))


# ---------------------------------------------------------------------------
# Field armies, agents and fleets placed by hand
# ---------------------------------------------------------------------------
class _Kinds(dict):
    """kind in the window -> (descr_strat character type, has an army): army and
    fleet, and any agent type the mod's descr_character.txt has (spy, assassin,
    diplomat; in Medieval II also merchant, priest, princess, inquisitor...)."""

    def __missing__(self, kind):
        if isinstance(kind, str) and kind.replace("_", "").isalpha() and kind not in ("general", "admiral"):
            return (kind, False)
        raise KeyError(kind)

    def __contains__(self, kind):
        try:
            self[kind]
            return True
        except KeyError:
            return False


KINDS = _Kinds({"army": ("general", True), "fleet": ("admiral", True)})


def general_here(c, lines, owner):
    """A new army's leader 'made a general' (Map > New army here): a NAMED CHARACTER on no relative line - descr_strat's
    'general' is only a captain, whatever unit he leads ('Captain <name>' in the game). Not for
    Rome's rebels: vanilla Rome has no rebel named character to show the game takes one (they stay 'general')."""
    from .strat import medieval
    return bool(c.get("general")) and (owner != "slave" or medieval(lines))


def kind_problem(mod, rtw_kind, faction, plan=None):
    """Why faction cannot have a character of descr_strat type rtw_kind, or None: descr_character.txt gives that type
    no line for it (Medieval II: only the rebels have heretics and witches, only the Pope inquisitors, the rebels no
    princess, merchant or priest) - the game cannot make him ('Descr link error: character type is not valid for this
    faction'). plan: descr_character.txt as the write leaves it (a new faction's blocks)."""
    p = mod.file("character")
    f = plan.files.get(p) if plan is not None and p else None
    have = mod.character_factions(f.texts() if f is not None else None).get(" ".join(rtw_kind.split()).lower())
    if have is None or faction.lower() in have:
        return None
    return "%s has no %s in descr_character.txt - the game cannot make one for it ('character type is not valid " \
           "for this faction'); pick another kind, or give %s a '%s' block there first" % (
               faction, rtw_kind, faction, rtw_kind)


def extra_characters(plan, f, campaign, chars, pool, armies_at, owner=None):
    """Lines for descr_strat for start['characters'] / opts['characters']:
    [{'kind': army|spy|assassin|diplomat|fleet, 'name', 'age', 'units', 'xy'}].
    Names must be in the name pool, tiles must pass tile_problem; an army or fleet with no unit is
    left out (said). armies_at is updated."""
    out = []
    owner = owner or plan.new
    from .strat import Strat as _Strat, faction_names
    # the game wants each name once per faction (strat.faction_names): a second Zyraxes of dacia added on the Map
    # was written beside the first
    have = {' '.join(x.split()).lower() for x in faction_names(_Strat(f), owner) if x}
    for n, c in enumerate(chars, 1):
        kind = c.get("kind")
        if kind not in KINDS:
            raise ValueError("character %d: unknown kind %r" % (n, kind))
        rtw_kind, army = KINDS[kind]
        if army and not c.get("units"):
            # an army is its units: with none it is no army (the game stops at an empty one) - left out, said
            plan.note(f, "%s %s has no unit - not written (an army goes with its last unit)" % (
                kind, (c.get("name") or "").strip()))
            continue
        if kind == "army" and general_here(c, f, owner):
            rtw_kind = "named character"
        why = kind_problem(plan.mod, rtw_kind, owner, plan)
        if why:
            raise ValueError(why)
        name = (c.get("name") or "").strip()
        if not name:
            raise ValueError("%s %d needs a name" % (kind, n))
        sub, names_from = None, pool
        if owner == "slave":                  # a rebel: a sub_faction, and a name from its list
            from .strat import Strat, rebel_look
            sub = c.get("sub_faction") or (rebel_look(Strat(f), tuple(c["xy"]), plan.mod, campaign)
                                           if c.get("xy") else None)
            names_from = (plan.name_pool(sub) or {}) if sub else pool
        from .namelists import _same, strat_name
        names = first_names(names_from, rtw_kind)
        first, rest, name = strat_name(name, names)
        whole = ' '.join(name.split()).lower()
        if whole in have:
            raise ValueError("%s: %s already has a character named %s - the game wants each name once in a "
                             "faction; pick another name" % (kind, owner, name))
        have.add(whole)
        if names_from and _same(first) not in map(_same, names):
            raise ValueError("%s: '%s' is not in the %s name list - the game crashes on names it has no string for"
                             % (kind, first, "women's" if rtw_kind in FEMALE_KINDS else "men's"))
        if rest and names_from and rest not in names_from.get("surnames", []):
            plan.warn(f, "%s: surname '%s' is not in the surname list - the game shows no surname%s"
                      % (kind, rest, SURNAME_WHY))
        xy = c.get("xy")
        if not xy:
            raise ValueError("%s %s is not placed on the map yet" % (kind, name))
        xy = tuple(xy)
        why = plan.mod.tile_problem(campaign, xy, rtw_kind, army, armies_at)
        if why:
            raise ValueError("%s %s at %d, %d: %s" % (kind, name, xy[0], xy[1], why))
        units = list(c.get("units") or [])
        if army:
            armies_at.add(xy)
        out.append(";;\t%s placed with the Campaign Editor" % kind)
        out.append(character_line(f, name, rtw_kind, c.get("age") or 30, xy, sub_faction=sub))
        if army:
            out.append("army")
            out += [unit_line(u) for u in units[:army_cap(plan.mod)]]
        out.append("")
        plan.note(f, "%s %s at %d, %d%s" % (kind, name, xy[0], xy[1],
                                              " with %d unit(s)" % min(len(units), army_cap(plan.mod)) if army else ""))
    return [f.make(l) for l in out]
