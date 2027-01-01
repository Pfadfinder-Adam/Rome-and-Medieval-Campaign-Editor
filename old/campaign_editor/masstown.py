# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Buildings and garrisons for many towns at once (both games): every town of the campaign with its owner, level,
city / castle (Medieval II), buildings and garrison; a building level added to (or a chain taken out of) the
towns picked, each town checked the way the game would see it; garrisons drawn at random from the units each
owner may recruit, 2 to 6 per town (any range), under an upkeep cap.

Writes only descr_strat.txt, through a Plan (Preview, backup, Restore)."""

import re

from .buildings import (available, castles_allowed, population_of, ranks_ok, read_buildings, set_buildings, settlement_info,
                        settlement_kind, SETTLEMENT_LEVELS)
from .start import MAX_UNITS, _has_army, army_cap, _units, unit_entry, unit_name
from .strat import Strat, entry_type

PORT = re.compile(r"(^|_)port(_|$)", re.I)


def known_buildings(mod):
    edb = mod.file("edb")
    return {b.name: b for b in read_buildings(mod.load(edb))} if edb else {}


def owner_now(owner, region, given, me=None, chosen=None, give=None):
    """The town's owner as the next Apply leaves it: given = the Map's 'Give this town to' {region: faction}; me /
    chosen / give = the faction being edited, its towns list and who gets the towns it lets go (else the rebels)."""
    if region in (given or {}):
        return given[region]
    if me and chosen is not None:
        if region in chosen:
            return me
        if owner == me:
            return give or "slave"
    return owner


def towns(mod, campaign, only=None):
    """[{'region', 'name', 'owner', 'level', 'kind' ('city' | 'castle', None in a game without castles),
    'buildings' [(chain, level)], 'units' (in the army on the town), 'upkeep', 'port', 'unit_names', 'population',
    'army' (its leader's name), 'inside' (the units are the town's own garrison, no captain), 'tile' (x, y), 'near' [(character, faction, (x, y))] - armies of any faction on its tile
    or the 8 tiles round it that do not hold it (with no army of the owner on the tile the town starts empty: a garrison
    standing beside it is outside the walls - said plainly, a tester's mod showed none)}] in descr_strat's order.
    only: that region's town alone (the town window - HLR has 749)."""
    from .mapedit import ports
    from .start import unit_upkeep
    f = mod.load(mod.campaign_file(campaign, "descr_strat.txt"))
    s = Strat(f)
    regions = mod.regions(campaign)
    tiles = mod.city_tiles(campaign)
    try:
        port = ports(mod, campaign)
    except Exception:
        port = {}
    edu = mod.file("edu")
    upkeep = unit_upkeep(mod.load(edu)) if edu else {}
    castles = castles_allowed(mod, known_buildings(mod))
    armies = [(c, x.name) for x in s.factions for c in x.characters if c.xy and _has_army(s.lines[c.start:c.end])]
    on_towns = {tuple(t) for t in tiles.values()}
    out = []
    for fb in s.factions:
        for st in fb.settlements:
            if only is not None and st.region != only:
                continue
            lines = s.lines[st.start:st.end]
            level, items = settlement_info(lines)
            xy = tiles.get(st.region)
            army = next((c for c in fb.characters if xy and c.xy == xy and _has_army(s.lines[c.start:c.end])),
                        None)
            units = [unit_entry(l) for l in _units(s.lines[army.start:army.end])] if army else \
                list(st.garrison_entries)
            near = [] if army or st.garrison or not xy else [            # never another town's own garrison
                (c.name, owner, tuple(c.xy)) for c, owner in armies
                if max(abs(c.xy[0] - xy[0]), abs(c.xy[1] - xy[1])) <= 1 and (c.xy == xy or c.xy not in on_towns)]
            out.append({"region": st.region, "name": (regions.get(st.region) or {}).get("settlement") or st.region,
                        "owner": fb.name, "culture": _culture(mod, fb.name), "level": level,
                        "kind": settlement_kind(lines) if castles else None, "buildings": items,
                        "units": len(units), "upkeep": sum(upkeep.get(entry_type(u), 0) for u in units),
                        "port": st.region in port, "unit_names": units, "population": population_of(lines),
                        "army": army.name if army else None, "tile": tuple(xy) if xy else None, "near": near,
                        # the town's own garrison (no captain: 'garrisoned_army' in its block)
                        "inside": bool(not army and st.garrison),
                        # a named character holds it: his first unit is his bodyguard (kept by any garrison change)
                        "army_named": bool(army and army.named), "army_role": (army.role or "general") if army and
                        army.named else None})
    return out


def _culture(mod, faction):
    try:
        return mod.culture(faction)
    except Exception:
        return None


def is_core(chain):
    return chain.lower().startswith("core")


def building_fit(known, town, chain, level, mode="upgrade", any_owner=False, culture=None):
    """(what, why) for building level `level` of `chain` in a town (an entry of towns()):
    what = 'add' | 'upgrade' | 'set' | 'skip' | 'remove' (level None: the chain is taken out); why in plain words."""
    b = known.get(chain)
    have = next((lv for c, lv in town["buildings"] if c == chain), None)
    if is_core(chain):
        return "skip", "the governor's building follows the town's level - change the level instead"
    if level is None:
        return ("remove", "%s goes" % have) if have else ("skip", "has no %s" % chain)
    lv = b.level(level) if b else None
    if known and lv is None:
        return "skip", "%s %s is not in export_descr_buildings.txt" % (chain, level)
    if lv is not None:
        if lv.kind and town.get("kind") and lv.kind != town["kind"]:
            return "skip", "%s is built in %ss only - this is a %s, not a %s" % (level, lv.kind, town["kind"], lv.kind)
        if not ranks_ok(lv, town["level"]):
            return "skip", "%s needs a %s or bigger, this is a %s" % (level, lv.settlement_min.replace("_", " "),
                                                                      town["level"].replace("_", " "))
        if not any_owner and not available(lv, town["owner"], culture or town.get("culture")):
            return "skip", "%s may not build it (the level's faction list)" % town["owner"]
    if PORT.search(chain) and not town.get("port"):
        return "skip", "the town has no port on the map"
    if have == level:
        return "skip", "has it already"
    from .buildings import other_temple
    temple = other_temple([c for c, _ in town["buildings"]], chain)
    if temple:
        return "skip", "a town holds one temple only (the game stops at 'multiple temple buildings') - it has %s" % temple
    if have:
        names = [l.name for l in b.levels] if b else []
        higher = names.index(have) > names.index(level) if have in names and level in names else False
        if higher and mode != "set":
            return "skip", "has a higher level already (%s)" % have
        if mode == "skip":
            return "skip", "has %s already" % have
        return ("set" if higher else "upgrade"), "%s -> %s" % (have, level)
    why = "new"
    if lv is not None and lv.conditional():
        why += "; the game asks for more when it builds it (%s) - not checked here" % lv.conditional()[:80]
    return "add", why


# Medieval II: a castle's levels as the game names them (string_from_settlement_level); descr_strat.txt still
# writes the city word (village...), and a castle has no huge_city (the engine asserts !is_castle there)
CASTLE_SHOWN = {"village": "motte_and_bailey", "town": "wooden_castle", "large_town": "castle", "city": "fortress",
                "large_city": "citadel"}


def level_choices(kind):
    """[(the descr_strat word, the name shown)] of the levels a city / castle (kind; None in Rome) may have."""
    if kind == "castle":
        return [(lv, CASTLE_SHOWN[lv]) for lv in SETTLEMENT_LEVELS if lv in CASTLE_SHOWN]
    return [(lv, lv) for lv in SETTLEMENT_LEVELS]


def level_for(kind, level):
    """The level a town keeps when it becomes a city / castle: a huge_city castle is none - its top, large_city."""
    return "large_city" if kind == "castle" and level == "huge_city" else level


def town_fit(known, town, kind=None, level=None):
    """(what, why) for making a town a city / castle (kind; Medieval II) and / or of another level: 'set' or
    'skip', in plain words (a tester: change many towns between city and castle at once)."""
    from .buildings import kind_problem
    now_kind, now_level = town.get("kind"), town["level"]
    kind = kind if kind and town.get("kind") is not None else None
    if kind and kind == now_kind:
        kind = None
    level = level if level and level != now_level else None
    if not kind and not level:
        return "skip", "is that already"
    why = kind_problem(known, kind or now_kind, level or now_level) if (kind or now_kind) and known else None
    if why:
        return "skip", why
    parts = []
    if kind:
        parts.append("%s -> %s (its buildings converted the game's way)" % (now_kind, kind))
    if level:
        parts.append("%s -> %s (the governor's building follows)" % (now_level.replace("_", " "),
                                                                     level.replace("_", " ")))
    return "set", "; ".join(parts)


def _town_changes(plan, f, campaign, towns_opts):
    """{region: {'kind', 'level'}} written into descr_strat (f): the kind with buildings.with_kind, the level with
    the governor's building at the level's own and the population raised to the level's threshold."""
    from .buildings import castle_fits, core_chain, core_level_for, sized, with_kind
    known = known_buildings(plan.mod)
    s = Strat(f)
    where = {st.region: st for fb in s.factions for st in fb.settlements}
    for region in sorted(towns_opts, key=lambda r: -where[r].start if r in where else 0):
        st = where.get(region)
        if st is None:
            raise ValueError("%s has no town in descr_strat.txt" % region)
        ch = towns_opts[region]
        size = {"level": ch["level"]} if ch.get("level") else None
        start, end = st.start, st.end
        got = None
        if ch.get("kind"):                          # the header changed; the converted buildings come back
            raw, got = with_kind(plan, f, region, f.raw[start:end], ch["kind"], None, known, size)
            f.raw[start:end] = raw
            end = start + len(raw)
        raw = f.raw[start:end]
        level, items = settlement_info([l.rstrip("\r") for l in raw])
        if got is not None:
            items = [tuple(x) for x in got]
        new_level = ch.get("level") or level
        out = []
        for c, lv in items:                         # the governor's building of the new level (none: a village)
            b = known.get(c)
            if is_core(c) and b is not None:
                fit = core_level_for(b, new_level)
                if fit is not None:
                    out.append((c, fit.name))
                continue
            out.append((c, lv))
        if not any(is_core(c) for c, _ in out):     # a village grown: it gets the governor's building it now needs
            core = core_chain(known, settlement_kind([l.rstrip("\r") for l in raw]) or "city")
            fit = core_level_for(core, new_level) if core is not None else None
            if fit is not None:
                out.insert(0, (core.name, fit.name))
                plan.note(f, "%s: a %s needs a governor's building - %s %s given" % (region, new_level, core.name,
                                                                                    fit.name))
        raw, got_level = sized(plan, f, region, raw, out, size, known)
        raw = set_buildings(raw, out, f.make)
        f.raw[start:start + (end - start)] = raw
        castle_fits(plan, region, raw, got_level, known)


def random_garrison(pool, lo, hi, cap, rng):
    """[unit type]: between lo and hi units (rng picks how many) drawn from pool [(type, upkeep)], their upkeep
    together not above cap (None: no cap). Fewer than lo when even the cheapest do not fit under the cap."""
    if not pool:
        return []
    n = rng.randint(min(lo, hi), max(lo, hi))
    cheapest = min(u for _, u in pool)
    out, total = [], 0
    for k in range(n):
        left = n - k - 1
        cands = [t for t, u in pool if cap is None or total + u + cheapest * left <= cap]
        if not cands:
            cands = [t for t, u in pool if cap is None or total + u <= cap]
            if not cands:
                break
        t = rng.choice(cands)
        out.append(t)
        total += dict(pool)[t]
    return out


def garrison_pool(mod, faction, siege=False):
    """[(unit type, upkeep)] a garrison of this faction may be drawn from: the land units it may own AND some
    building lets it recruit (else the land units it may own; the rebels: their mercenaries too), generals'
    bodyguards left out, siege engines too only when asked."""
    from .roster import roster
    from .units import faction_units
    units = faction_units(mod, faction, mercs=faction == "slave")
    land = [u for u in units if not u.general and (siege or u.category not in ("siege", "handler"))]
    try:
        recruits = {u["type"] for u in roster(mod, faction)["units"] if u["has"] and u["recruit"]}
    except Exception:
        recruits = set()
    picked = [u for u in land if u.type in recruits] or land
    return [(u.type, u.upkeep) for u in picked]


def recruitable_here(mod, town):
    """{unit type} the town's own buildings recruit for its owner (both games: recruit / recruit_pool lines of the
    exact building levels the town holds, their factions list letting the owner in; the rebels: any line)."""
    from .roster import covers, factions_in, recruit_lines
    edb = mod.file("edb")
    if not edb:
        return set()
    f = mod.load(edb)
    have = set((c, l) for c, l in town["buildings"])
    owner, culture = town["owner"], town.get("culture")
    out = set()
    for i, unit, chain, level in recruit_lines(f):
        if (chain, level) in have and (owner == "slave" or covers(factions_in(f.text(i)), owner, culture)):
            out.add(unit)
    return out


CHEAPEST_KINDS = 2              # a town that recruits nothing: its garrison is drawn from the 2 cheapest unit types


def town_pool(mod, town, pool):
    """The part of pool [(type, upkeep)] the town itself could raise (the user: 'no catapult in a village
    without a siege workshop, no heavy infantry where there are no barracks'): the units its buildings recruit;
    a town that recruits none of them gets the cheapest units of the pool (peasants, levy spearmen) - the base
    every town has. (pool unchanged when empty)"""
    if not pool:
        return pool
    here = recruitable_here(mod, town)
    got = [(t, u) for t, u in pool if t in here]
    if got:
        return got
    prices = sorted(set(u for _, u in pool))[:CHEAPEST_KINDS]
    return [(t, u) for t, u in pool if u in prices]


def rebel_types(mod):
    """{rebel type: [unit names]} of descr_rebel_factions.txt (the units the game raises for a revolt of that type;
    a region names its type in descr_regions.txt) - the one reader (Check mod files uses it too)."""
    p = mod.find("descr_rebel_factions.txt")
    out, cur = {}, None
    for line in mod.load(p).texts() if p else []:
        t = line.split(";")[0].split("//")[0].strip()              # Rome comments with // too
        if t.startswith("rebel_type"):
            cur = t.split()[1] if len(t.split()) > 1 else None
            if cur:
                out.setdefault(cur, [])
        elif t.startswith("unit") and cur and t[4:5] in (" ", "\t"):
            out[cur].append(t[4:].strip())
    return out


# vanilla's own rebel garrisons, units per town by level (median); a mod's
# own rebel towns are measured first (level_sizes)
VANILLA_SIZES = {"medieval2": {"village": 5, "town": 4, "large_town": 7, "city": 6, "large_city": 8, "huge_city": 9},
                 "rome": {"village": 3, "town": 3, "large_town": 4, "city": 4, "large_city": 5, "huge_city": 6}}


def level_sizes(mod, campaign, owner="slave"):
    """{settlement level: units} the game itself gives such towns: the median of this mod's own towns of owner by
    level (the rebels' starting garrisons), a level the mod has none of from vanilla's measured medians."""
    import statistics
    from .limits import game_kind
    by = {}
    for t in towns(mod, campaign):
        if t["owner"] == owner and t["units"]:
            by.setdefault(t["level"], []).append(t["units"])
    out = dict(VANILLA_SIZES["medieval2" if game_kind(mod) == "medieval2" else "rome"])
    for level, ns in by.items():
        out[level] = int(round(statistics.median(ns)))
    return out


def rebel_pool(mod, campaign, region, near=3, siege=False):
    """[(unit type, upkeep)] for a rebel town: the units of its region's rebel type (descr_regions names it,
    descr_rebel_factions lists them - what the game itself raises there); without one, the units of the rebel
    armies nearest to it (local troops, so a Greek town gets Greek rebels); garrison_pool when neither."""
    from .units import read_units
    edu = mod.file("edu")
    known = {u.type.lower(): u for u in read_units(mod.load(edu))} if edu else {}
    kind = (mod.regions(campaign).get(region) or {}).get("rebels")
    got = []
    for name in rebel_types(mod).get(kind, []):
        u = known.get(name.lower())
        if u and not u.general and u.category != "ship" and (siege or u.category not in ("siege", "handler")) and \
                u.type not in [x for x, _ in got]:
            got.append((u.type, u.upkeep))
    if got:
        return got
    return nearest_rebels(mod, campaign, region, near, siege)


def nearest_rebels(mod, campaign, region, near=3, siege=False):
    """[(unit type, upkeep)] of the rebel armies nearest to the town (its own garrison first; the armies are
    copied as a list of types, never moved); garrison_pool when the rebels have no army."""
    from .units import read_units
    f = mod.load(mod.campaign_file(campaign, "descr_strat.txt"))
    s = Strat(f)
    fb = s.faction("slave")
    xy = mod.city_tiles(campaign).get(region)
    edu = mod.file("edu")
    units = {u.type: u for u in read_units(mod.load(edu))} if edu else {}
    armies = []
    for c in fb.characters if fb and xy else []:
        lines = s.lines[c.start:c.end]
        if c.xy and _has_army(lines):
            got = [unit_name(l) for l in _units(lines)]
            armies.append(((c.xy[0] - xy[0]) ** 2 + (c.xy[1] - xy[1]) ** 2, got))
    out = []
    for _, got in sorted(armies, key=lambda a: a[0])[:near]:
        for t in got:
            u = units.get(t)
            if u and not u.general and (siege or u.category not in ("siege", "handler")) and \
                    t not in [x for x, _ in out]:
                out.append((t, u.upkeep))
    return out or garrison_pool(mod, "slave", siege)


def apply(plan, campaign, opts):
    """opts: 'build' {region: (chain, level)} | 'remove' {region: chain} (the towns' buildings, checked as the
    window showed them), 'garrisons' {region: [unit type]}, 'add_units' (the units join the army in the town
    instead of replacing it), 'towns' {region: {'kind': 'city' | 'castle' | None, 'level': level or None}},
    'population' {region: number}, 'owners' {region: faction} (the town handed over - edit.map_changes, the one
    place towns change hands)."""
    from .buildings import resize
    from .edit import _garrisons, map_changes
    f = plan.edit(plan.mod.campaign_file(campaign, "descr_strat.txt"))
    if opts.get("level_follows") and opts.get("population"):
        # 'the level follows the population': a town the people do not fit grows (or shrinks) to the level that
        # holds them, its governor's building with it - instead of the population being cut to the level
        from .buildings import level_for_population, pop_problem
        towns = dict(opts.get("towns") or {})
        for st in (x for fb in Strat(f).factions for x in fb.settlements):
            pop = (opts["population"] or {}).get(st.region)
            if pop is None or (towns.get(st.region) or {}).get("level"):
                continue
            lines = [l.rstrip("\r\n") for l in f.texts()[st.start:st.end]]
            castle = settlement_kind(lines) == "castle"
            level = settlement_info(lines)[0]
            fits = level_for_population(int(pop), castle, plan.mod)
            if fits and fits != level and pop_problem(int(pop), level, castle, plan.mod):
                towns[st.region] = dict(towns.get(st.region) or {}, level=fits)
                plan.note(f, "%s: %d people do not fit a %s - the town becomes a %s" % (st.region, int(pop), level,
                                                                                       fits))
        opts = dict(opts, towns=towns)
    if opts.get("towns"):
        _town_changes(plan, f, campaign, opts["towns"])
    for region, pop in sorted((opts.get("population") or {}).items()):
        st = next((x for fb in Strat(f).factions for x in fb.settlements if x.region == region), None)
        if st is None:
            raise ValueError("%s has no town in descr_strat.txt" % region)
        pop = int(pop)
        if pop < 1:
            raise ValueError("%s: the population is a whole number above 0" % region)
        from .buildings import fit_population
        lines = [l.rstrip("\r\n") for l in f.texts()[st.start:st.end]]
        pop = fit_population(plan, f, region, pop, settlement_info(lines)[0], settlement_kind(lines) == "castle")
        f.raw[st.start:st.end] = resize(f.raw[st.start:st.end], f.make, population=pop)
        plan.note(f, "%s: population %d" % (region, pop))
    s = Strat(f)
    where = {st.region: st for fb in s.factions for st in fb.settlements}
    # every job of one town in ONE pass over its block, the towns from the file's end: a build and a remove in the
    # same town each cut the block by the span read before the first had made it longer, and the lines left over
    # stopped the game reading descr_strat.txt
    from .check import guild_buildings
    guilds = guild_buildings(plan.mod) if opts.get("build") else set()
    jobs = {}
    for r, x in (opts.get("build") or {}).items():
        jobs.setdefault(r, []).append((x, None))
    for r, c in (opts.get("remove") or {}).items():
        jobs.setdefault(r, []).append((None, c))
    for region in sorted(jobs, key=lambda r: -where[r].start if r in where else 0):
        st = where.get(region)
        if st is None:
            raise ValueError("%s has no town in descr_strat.txt" % region)
        raw = f.raw[st.start:st.end]
        _, items = settlement_info([l.rstrip("\r") for l in raw])
        going = {c for b, c in jobs[region] if c}
        for build, chain in jobs[region]:
            if build:
                ch, lv = build
                other = other_guild(items, ch, guilds, going)
                if other:
                    # R-20261213-158BCF: a second guild building stops Medieval II at the campaign start
                    plan.warn(f, "%s: %s not built - the town has the guild building %s already; Medieval II allows "
                                 "one guild building a town (the game stops at the campaign start: 'there is already "
                                 "a guild building here!'). Take %s out first." % (region, ch, other, other))
                    continue
                if any(c == ch for c, _ in items):
                    items = [(c, lv if c == ch else l) for c, l in items]
                else:
                    items = items + [(ch, lv)]
                plan.note(f, "%s: %s %s" % (region, ch, lv))
            else:
                items = [(c, l) for c, l in items if c != chain]
                plan.note(f, "%s: %s taken out" % (region, chain))
        f.raw[st.start:st.end] = set_buildings(raw, items, f.make)
    picked = opts.get("garrisons") or {}
    by_owner = {}
    for region, types in picked.items():
        st = where.get(region)
        if st is None:
            raise ValueError("%s has no town in descr_strat.txt" % region)
        by_owner.setdefault(st.owner, {})[region] = list(types)
    for owner, got in by_owner.items():
        _garrisons(plan, f, Strat(f), campaign, faction=owner, picked=got, add=bool(opts.get("add_units")))
    if opts.get("owners"):                          # last: the block moves with what was just written into it
        map_changes(plan, campaign, {"owners": dict(opts["owners"])})
    return plan


def other_guild(items, chain, guilds, going=()):
    """The guild building (a chain of export_descr_guilds.txt) a town has already when `chain` is a guild's too and
    another than it; None otherwise. `going`: chains taken out of the town in the same Apply."""
    if chain.lower() not in guilds:
        return None
    return next((c for c, _ in items if c != chain and c.lower() in guilds and c not in going), None)


__all__ = ["towns", "building_fit", "town_fit", "random_garrison", "garrison_pool", "rebel_pool", "town_pool",
           "recruitable_here", "rebel_types", "level_sizes", "nearest_rebels", "VANILLA_SIZES", "apply", "known_buildings", "is_core",
           "MAX_UNITS", "army_cap", "SETTLEMENT_LEVELS", "level_choices", "level_for"]
