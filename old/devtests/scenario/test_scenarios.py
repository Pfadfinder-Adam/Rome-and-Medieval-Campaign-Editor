# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Scenario tests: each user-facing function that writes is run through the code its button uses (the core
function the window calls - mostly the same calls as Tools > Test mod, selftest.py), on a fresh copy of the real game
data (Rome: Total War and Medieval II, see conftest.py / scen_env.py). Then the EXACT resulting lines of the game files
are checked (word by word - the game reads any run of spaces / tabs as one) and Undo this write / Restore a backup
(plan.restore_to, which both call) must give back every file byte-exact, with every created file gone."""

import os

import pytest

import scen_env as E
from helpers import (block_after, camp_rel, char_line, ctx, delta, has, lines_of, norm, owners, strat_rel,
                     text_rel, text_value)
from campaign_editor.plan import Plan


# ---------------------------------------------------------------------------------------------------------------
def test_isolation_settings_and_logs_go_to_the_temp_home():
    """log.home() is the temp folder; settings and the log are written there, never into old/CampaignEditor."""
    from campaign_editor import log, settings
    real = os.path.join(E.REAL_HOME, log.SETTINGS_NAME)
    before = os.path.getmtime(real) if os.path.exists(real) else None
    assert os.path.normcase(log.home()) == os.path.normcase(E.HOME)
    settings.put("scenario_probe", 1)
    log.write("scenario tests: isolation probe")
    assert os.path.isfile(os.path.join(E.HOME, log.SETTINGS_NAME))
    assert os.path.normcase(os.path.dirname(log.path())).startswith(os.path.normcase(E.HOME))
    assert (os.path.getmtime(real) if os.path.exists(real) else None) == before


# ---------------------------------------------------------------------------------------------------------------
# New faction (New faction tab > Apply: build.build)
def test_new_faction(run):
    from campaign_editor import selftest as ST
    c = ctx(run)
    regions = ST.near_rebels(c, run.mod, c.template, 2)
    names = ST.free_names(c, run.mod, c.template, 4)
    culture = run.mod.culture(c.template)
    p, s = c.colours[c.new]
    plan = ST.s_new_faction(c, run.mod)
    bdir = run.apply(plan)

    # descr_sm_factions.txt: the new faction's block, its culture and colours
    blk = block_after(run, "descr_sm_factions.txt", "faction %s" % c.new, stop=lambda l: l.startswith(";;;;"))
    assert blk[0] == "culture %s" % culture
    assert "primary_colour red %d, green %d, blue %d" % p in blk
    assert "secondary_colour red %d, green %d, blue %d" % s in blk
    # descr_strat.txt: playable, its own faction block, the two towns, the leader
    st = lines_of(run, strat_rel(run))
    play = st[[norm(x) for x in st].index("playable") + 1:[norm(x) for x in st].index("end")]
    assert c.new in [norm(x) for x in play]
    assert any(norm(x).startswith("faction %s," % c.new) for x in st)
    own = owners(run)
    assert [own.get(r) for r in regions] == [c.new, c.new]
    cap = run.mod.city_tiles(run.campaign)[regions[0]]
    lead = char_line(run, names[0], "named character, leader", 40, cap)
    if run.m2:
        lead = lead.replace("named character, leader, male", "named character, male, leader")
    assert lead in [norm(x) for x in st], "no line '%s'" % lead
    # the names players read: Test Kingdom
    big = "expanded.txt" if run.m2 else "expanded_bi.txt"
    assert text_value(run, text_rel(run, big), c.new.upper()) == "Test Kingdom"
    # victory conditions, name list, units it may recruit
    assert c.new in [norm(x) for x in lines_of(run, camp_rel(run, "descr_win_conditions.txt"))]
    assert has(run, "descr_names.txt", "faction: %s" % c.new)
    added, removed = delta(run, "export_descr_unit.txt")
    assert added and all(a.split()[0] in ("ownership", "era") and a.endswith(c.new) for a in added), added[:5]
    assert all(r.split()[0] in ("ownership", "era") for r in removed)
    # the faction list stays a list: no empty entry where the line ended in a comma (vanilla M2: 'era 0 ... sicily,')
    assert [a for a in added if ",," in a.replace(" ", "")] == []
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
# Edit faction (the faction's own tab > Apply: edit.edit)
def test_edit_faction_names_colours_money(run):
    from campaign_editor.edit import edit, read_faction
    c = ctx(run)
    f = c.edited
    now = read_faction(run.mod, run.campaign, f)
    plan = edit(run.mod, run.campaign, f, {
        "display_name": "Test Realm", "adjective": now["adjective"],
        "primary_colour": (150, 30, 160), "secondary_colour": (250, 250, 250), "denari": 12345})
    bdir = run.apply(plan)
    added, removed = delta(run, "descr_sm_factions.txt")
    assert added == ["primary_colour red 150, green 30, blue 160", "secondary_colour red 250, green 250, blue 250"]
    assert len(removed) == 2 and all(r.split()[0] in ("primary_colour", "secondary_colour") for r in removed)
    big = "expanded.txt" if run.m2 else "expanded_bi.txt"
    assert text_value(run, text_rel(run, big), f.upper()) == "Test Realm"
    added, removed = delta(run, strat_rel(run))
    assert added == ["denari 12345"] and len(removed) == 1 and removed[0].startswith("denari ")
    run.restore_and_check(bdir)


def test_edit_faction_garrison_and_rebel_town_taken(run):
    """s_edit: names, description, colours, money, a garrison, a rebel town taken, the capital."""
    from campaign_editor import selftest as ST
    from campaign_editor.edit import read_faction
    c = ctx(run)
    town = read_faction(run.mod, run.campaign, c.edited)["regions"][0]
    take = ST.near_rebels(c, run.mod, c.edited, 1)
    units = ST.unit_names(run.mod, c.edited, 2)
    plan = ST.s_edit(c, run.mod)
    bdir = run.apply(plan)
    assert owners(run)[take[0]] == c.edited
    st = [norm(x) for x in lines_of(run, strat_rel(run))]
    for u in units:
        assert any(x.startswith("unit %s exp" % u) for x in st), u
    added, _ = delta(run, strat_rel(run))
    assert "denari 12345" in added
    big = "expanded.txt" if run.m2 else "expanded_bi.txt"
    assert text_value(run, text_rel(run, big), c.edited.upper()) == "Test Realm"
    assert text_value(run, text_rel(run, big), c.edited.upper() + "_DESCR") == "Edited by the test mod."
    del town
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
# Characters placed by hand (Map / faction tab: edit(..., characters=...))
def test_characters_placed(run):
    from campaign_editor import selftest as ST
    from campaign_editor.edit import read_faction
    c = ctx(run)
    mod = run.mod
    cap = mod.city_tiles(run.campaign)[read_faction(mod, run.campaign, c.edited)["regions"][0]]
    names = ST.free_names(c, mod, c.edited, 2)
    a = ST.free_land(c, mod, cap)
    b = ST.free_land(c, mod, cap, "diplomat", False, skip={a})
    units = ST.unit_names(mod, c.edited, 3)
    plan = ST.s_chars(c, mod)
    bdir = run.apply(plan)
    added, removed = delta(run, strat_rel(run))
    want = [";; army placed with the Campaign Editor", char_line(run, names[0], "general", 28, a), "army"] + \
        ["unit %s exp 0 armour 0 weapon_lvl 0" % u for u in units] + \
        [";; diplomat placed with the Campaign Editor", char_line(run, names[1], "diplomat", 35, b)]
    assert added == want
    assert removed == []
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
# Diplomacy (core_attitudes / faction_standings) and alliances
def test_diplomacy_attitudes(run):
    from campaign_editor import selftest as ST
    c = ctx(run)
    plan = ST.s_diplomacy(c, run.mod)
    bdir = run.apply(plan)
    st = [norm(x) for x in lines_of(run, strat_rel(run))]
    if run.m2:      # Medieval II: faction_standings -1 .. 1 (Rome's 100 = good, 600 = hatred)
        key = "faction_standings"
    else:
        key = "core_attitudes"

    def value(a, b):
        for x in st:
            t = x.replace(",", " , ").split()
            if t[:1] == [key] and t[1] == a:
                rest = x.split(None, 3)
                if len(rest) == 4 and b in [y.strip() for y in rest[3].split(",")]:
                    return rest[2]
        return None
    if run.m2:
        assert value(c.edited, c.new) == "0.25" and value(c.new, c.edited) == "0.25"
        assert value(c.edited, c.other) == "-1.0"
    else:
        assert value(c.edited, c.new) == "100" and value(c.new, c.edited) == "100"
        assert value(c.edited, c.other) == "600"
    run.restore_and_check(bdir)


def test_alliance_and_war_at_start(run):
    from campaign_editor import selftest as ST
    from campaign_editor.diplomacy import kinds
    c = ctx(run)
    stance = kinds(ST._strat(run.mod, run.campaign))[1]
    plan = ST.s_alliance(c, run.mod)
    bdir = run.apply(plan)
    st = [norm(x) for x in lines_of(run, strat_rel(run))]

    def said(word, other):
        return any(x.startswith("%s %s" % (stance, c.edited)) and word in x and other in x.split(word, 1)[1]
                   for x in st)
    assert said("allied_to", c.new)
    assert said("at_war_with", c.foreign)
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
def test_victory_conditions(run):
    from campaign_editor import selftest as ST
    from campaign_editor.edit import read_faction
    c = ctx(run)
    cap = read_faction(run.mod, run.campaign, c.edited)["regions"][0]
    plan = ST.s_victory(c, run.mod)
    bdir = run.apply(plan)
    blk = block_after(run, camp_rel(run, "descr_win_conditions.txt"), c.edited)
    assert blk[:2] == ["hold_regions %s" % cap, "take_regions 20"], blk
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
def test_resources_moved_added_removed(run):
    from campaign_editor import resources as R
    from campaign_editor.edit import edit
    rs = R.read(run.mod.load(run.strat()))
    types = list(R.types(run.mod))
    taken = {r.xy for r in rs}
    pick, gone = rs[len(rs) // 2], rs[-1]
    to = next(p for d in range(1, 8) for dx in range(-d, d + 1) for p in [(pick.xy[0] + dx, pick.xy[1] + d)]
              if p not in taken and not R.problem(run.mod, run.campaign, p, taken))
    add = next(p for r in rs[::7] for p in [(r.xy[0] + 3, r.xy[1] + 2)]
               if p not in taken and p != to and not R.problem(run.mod, run.campaign, p, taken | {to}))
    plan = edit(run.mod, run.campaign, ctx(run).edited, {"resources": {
        "moved": {str(rs.index(pick)): list(to)}, "removed": [len(rs) - 1],
        "added": [{"type": types[0], "xy": list(add)}]}})
    bdir = run.apply(plan)
    added, removed = delta(run, strat_rel(run))
    assert sorted(added) == sorted(["resource %s, %d, %d" % (pick.kind, to[0], to[1]),
                                    "resource %s, %d, %d" % (types[0], add[0], add[1])])
    assert sorted(removed) == sorted(["resource %s, %d, %d" % (pick.kind, pick.xy[0], pick.xy[1]),
                                      "resource %s, %d, %d" % (gone.kind, gone.xy[0], gone.xy[1])])
    run.restore_and_check(bdir)


def test_forts_and_watchtowers_added(run):
    """A fort and a watchtower near the edited faction's capital (two tiles apart, the Map's own check)."""
    from campaign_editor import forts as FT
    from campaign_editor import selftest as ST
    from campaign_editor.edit import edit, read_faction
    c = ctx(run)
    mod = run.mod
    cap = mod.city_tiles(run.campaign)[read_faction(mod, run.campaign, c.edited)["regions"][0]]
    now = FT.read(mod, run.campaign)
    taken = {f.xy for f in now} | ST.taken_tiles(c, mod)
    spots = []
    for d in range(2, 9):
        for dx in range(-d, d + 1):
            for dy in (-d, d):
                p = (cap[0] + dx, cap[1] + dy)
                kind = ("fort", "watchtower")[len(spots)] if len(spots) < 2 else None
                if kind and p not in taken and not FT.problem(mod, run.campaign, p, taken | set(spots), kind):
                    spots.append(p)
    plan = edit(mod, run.campaign, c.edited, {"resources": {"forts": {"added": [
        {"kind": "fort", "xy": list(spots[0])}, {"kind": "watchtower", "xy": list(spots[1])}]}}})
    bdir = run.apply(plan)
    added, removed = delta(run, strat_rel(run))
    assert removed == []
    fort = [a for a in added if a.startswith("fort")]
    tower = [a for a in added if a.startswith("watchtower")]
    assert len(fort) == 1 and fort[0].replace(",", "").split()[1:3] == [str(spots[0][0]), str(spots[0][1])], added
    assert len(tower) == 1 and tower[0].replace(",", "").split()[1:3] == [str(spots[1][0]), str(spots[1][1])], added
    run.restore_and_check(bdir)


def test_rome_wonder_beside_a_new_watchtower_is_judged_alike_on_placing_and_on_apply(rome):
    """The Map lets a wonder be placed right beside a watchtower placed before it (forts.problem with kind None
    checks no distance); Apply must then take what the Map took - not stop on 'right beside another fort or
    watchtower'."""
    from campaign_editor import forts as FT
    from campaign_editor import selftest as ST
    from campaign_editor.edit import edit, read_faction
    run = rome
    c = ctx(run)
    mod = run.mod
    wonders = FT.landmark_types(mod)
    assert wonders
    cap = mod.city_tiles(run.campaign)[read_faction(mod, run.campaign, c.edited)["regions"][0]]
    taken = {f.xy for f in FT.read(mod, run.campaign)} | ST.taken_tiles(c, mod)
    tower = wonder = None
    for d in range(2, 9):
        for dx in range(-d, d + 1):
            for dy in (-d, d):
                p = (cap[0] + dx, cap[1] + dy)
                if tower is None and p not in taken and not FT.problem(mod, run.campaign, p, taken, "watchtower"):
                    tower = p
    for q in ((tower[0] + 1, tower[1]), (tower[0] - 1, tower[1]), (tower[0], tower[1] + 1), (tower[0], tower[1] - 1)):
        # what the Map's place() asks for a wonder: FT.problem(mod, camp, xy, taken(None, True)) - no kind
        if q not in taken and not FT.problem(mod, run.campaign, q, list(taken) + [tower]):
            wonder = q
            break
    assert wonder, "no tile beside the watchtower takes a wonder"
    plan = edit(mod, run.campaign, c.edited, {"resources": {"forts": {"added": [
        {"kind": "watchtower", "xy": list(tower)}, {"kind": FT.LANDMARK, "type": wonders[0], "xy": list(wonder)}]}}})
    bdir = run.apply(plan)
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
# Many towns at once (masstown), Town window
def test_masstown_buildings_and_garrisons(run):
    from campaign_editor import masstown as MT
    from campaign_editor import selftest as ST
    c = ctx(run)
    plan = ST.s_masstown(c, run.mod)
    # what the step asked for, read back out of its own call: rebuild it the same way
    c2 = ctx(run)
    towns = MT.towns(run.mod, run.campaign)
    known = MT.known_buildings(run.mod)
    mine = [t for t in towns if t["owner"] == c2.edited]
    build = {}
    for chain, b in known.items():
        if MT.is_core(chain) or not b.levels:
            continue
        lv = b.levels[0].name
        fits = [t for t in mine if MT.building_fit(known, t, chain, lv)[0] in ("add", "upgrade", "set")]
        if len(fits) >= 2:
            build = {t["region"]: (chain, lv) for t in fits[:3]}
            break
    bdir = run.apply(plan)
    added, _ = delta(run, strat_rel(run))
    for region, (chain, lv) in build.items():
        assert "type %s %s" % (chain, lv) in added
    assert any(a.startswith("unit ") for a in added)
    run.restore_and_check(bdir)


def test_town_population_and_owner(run):
    """Town window: a rebel town given to the edited faction, population 2600 (the level follows)."""
    from campaign_editor import masstown as MT
    from campaign_editor import selftest as ST
    c = ctx(run)
    region = ST.towns_of(c, run.mod, "slave")[-1]
    plan = Plan(run.mod, "town", region, {})
    MT.apply(plan, run.campaign, {"population": {region: 2600}, "owners": {region: c.edited}, "level_follows": True})
    bdir = run.apply(plan)
    assert owners(run)[region] == c.edited
    st = [norm(x) for x in lines_of(run, strat_rel(run))]
    i = st.index("region %s" % region)
    blk = st[i:i + 8]
    assert "population 2600" in blk, blk
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
# Map: army for another faction with its general, a town moved
def test_map_army_with_general(run):
    from campaign_editor import selftest as ST
    from campaign_editor.edit import bodyguard_unit, first_units
    c = ctx(run)
    mod = run.mod
    region = ST.towns_of(c, mod, c.other)[0]
    free = mod.free_tile(run.campaign, region, ST.taken_tiles(c, mod))
    units = first_units(mod, run.campaign, c.other, "army", free)
    guard = bodyguard_unit(mod, run.campaign, c.other)
    units = [guard] + [u for u in units if u != guard]
    name = ST.free_names(c, mod, c.other, 1)[0]
    plan = ST.s_map(c, mod)
    bdir = run.apply(plan)
    added, removed = delta(run, strat_rel(run))
    assert removed == []
    assert added[:3] == [";; army placed with the Campaign Editor",
                         char_line(run, name, "named character", 30, free), "army"]
    assert added[3:] == ["unit %s exp 0 armour 0 weapon_lvl 0" % u for u in units]
    run.restore_and_check(bdir)


def test_map_town_moved_one_tile(run):
    from campaign_editor import mapedit as ME
    from campaign_editor.edit import edit, read_faction
    c = ctx(run)
    mod = run.mod
    region = read_faction(mod, run.campaign, c.edited)["regions"][-1]
    x, y = mod.city_tiles(run.campaign)[region]
    to = next((x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (2, 0), (0, 2))
              if not ME.place_problem(mod, run.campaign, "city", region, (x + dx, y + dy)))
    plan = edit(mod, run.campaign, c.edited, {"places": [{"what": "city", "region": region, "to": to}]})
    bdir = run.apply(plan)
    assert run.fresh().city_tiles(run.campaign)[region] == to
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
def test_region_and_town_renamed_everywhere(run):
    from campaign_editor import regionrename as RR
    from campaign_editor import selftest as ST
    c = ctx(run)
    region = ST.towns_of(c, run.mod, "slave")[0]
    town = run.mod.regions(run.campaign)[region]["settlement"]
    plan = Plan(run.mod, "rename", region)
    RR.rename(plan, run.campaign, region, region + "_CE", town + "_CE")
    bdir = run.apply(plan)
    regions = run.mod.regions(run.campaign)
    assert region + "_CE" in regions and region not in regions
    assert regions[region + "_CE"]["settlement"] == town + "_CE"
    assert owners(run).get(region + "_CE") == "slave"
    names = text_rel(run, "%s_regions_and_settlement_names.txt" % run.campaign) if not run.m2 else \
        text_rel(run, "%s_regions_and_settlement_names.txt" % run.campaign)
    assert text_value(run, names, region + "_CE") is not None
    assert text_value(run, names, town + "_CE") is not None
    assert text_value(run, names, region) is None
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
def test_family_new_son(run):
    from campaign_editor import family as FM
    from campaign_editor import selftest as ST
    c = ctx(run)
    fam = FM.read(run.mod.load(run.strat()), c.edited)
    head = list(fam["tree"][0])
    plan = ST.s_family(c, run.mod)
    son = plan.opts["family"]["new"][0]["name"]
    bdir = run.apply(plan)
    added, removed = delta(run, strat_rel(run))
    rec = [a for a in added if a.startswith("character_record %s," % son)]
    assert len(rec) == 1 and "age 3" in rec[0] and "male" in rec[0], added
    rel = [a for a in added if a.startswith("relative %s," % head[0])]
    assert len(rel) == 1 and son in [x.strip() for x in rel[0].split(None, 1)[1].split(",")][2:], rel
    run.restore_and_check(bdir)


def test_character_trait_and_retinue(run):
    from campaign_editor import family as FM
    from campaign_editor import selftest as ST
    c = ctx(run)
    plan = ST.s_character(c, run.mod)
    ch = next(iter(plan.opts["family"]["people"].values()))
    bdir = run.apply(plan)
    added, _ = delta(run, strat_rel(run))
    t = ch["traits"][-1][0]
    assert any(a.startswith("traits") and (" %s 1" % t) in (" " + a.split(None, 1)[1]) for a in added), added
    if ch.get("ancillaries"):
        assert any(a.startswith("ancillaries") and ch["ancillaries"][-1] in a for a in added), added
    del FM
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
def test_new_trait_copied(run):
    from campaign_editor import selftest as ST
    from campaign_editor import traitsedit as TE
    c = ctx(run)
    path = TE.file_of(run.mod, "trait")
    src = next(iter(TE.blocks(run.mod.load(path), "trait")))
    plan = ST.s_traits(c, run.mod)
    bdir = run.apply(plan)
    rel = "export_descr_character_traits.txt"
    added, removed = delta(run, rel)
    assert removed == []
    assert "Trait CETestTrait" in added
    src_blk = block_after(run, rel, "Trait %s" % src, stop=lambda l: l.startswith(";-") or l.startswith("Trait "))
    new_blk = block_after(run, rel, "Trait CETestTrait", stop=lambda l: l.startswith(";-") or l.startswith("Trait "))
    levels = [x.split()[1] for x in src_blk if x.startswith("Level ")]
    assert [x.split()[1] for x in new_blk if x.startswith("Level ")] == [lv + "_CETestTrait" for lv in levels]
    vnv = text_rel(run, "export_VnVs.txt")
    for lv in levels:
        assert text_value(run, vnv, lv + "_CETestTrait") is not None
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
def test_roster_unit_and_building_given(run):
    from campaign_editor import roster as R
    from campaign_editor import selftest as ST
    c = ctx(run)
    r = R.roster(run.mod, c.edited)
    u = next((x["type"] for x in r["units"] if not x["has"]), None)
    plan = ST.s_roster(c, run.mod)
    bdir = run.apply(plan)
    from campaign_editor.units import read_units
    edu = {x.type: x for x in read_units(run.fresh().load(run.mod.file("edu")))}
    own = [norm(x) for x in lines_of(run, "export_descr_unit.txt")]
    i = own.index("type %s" % u)
    ownership = next(x for x in own[i:] if x.startswith("ownership"))
    assert c.edited in [y.strip() for y in ownership.split(None, 1)[1].split(",")], ownership
    added, _ = delta(run, "export_descr_buildings.txt")
    assert any(('"%s"' % u) in a and c.edited in a for a in added)
    del edu
    run.restore_and_check(bdir)


def test_strat_figure_changed(run):
    from campaign_editor import selftest as ST
    from campaign_editor import stratmodels as SM
    c = ctx(run)
    figs = SM.figures(run.mod, c.edited)
    plan = ST.s_figures(c, run.mod)
    want = plan.opts["figures"]
    bdir = run.apply(plan)
    added, removed = delta(run, "descr_character.txt")
    kind, models = next(iter(want.items()))
    assert added == ["strat_model %s" % m for m in models], (added, removed)
    del figs
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
# Units: New unit (copy), its texts, Delete unit
def test_new_unit_copied_with_texts(run):
    from campaign_editor import selftest as ST
    c = ctx(run)
    src = ST.unit_names(run.mod, c.edited, 1)[0]
    plan = ST.s_units(c, run.mod)
    bdir = run.apply(plan)
    rel = "export_descr_unit.txt"
    blk = block_after(run, rel, "type ce test guard", stop=lambda l: l.strip().startswith("type "))
    assert blk[0].split(";")[0].strip() == "dictionary ce_test_guard"
    own = next(x for x in blk if x.startswith("ownership"))
    assert own == "ownership %s, %s" % (c.edited, c.new)
    src_blk = block_after(run, rel, "type %s" % src, stop=lambda l: l.strip().startswith("type "))
    keep = lambda b: [x for x in b if x and not x.startswith(("dictionary", "ownership"))]     # noqa: E731
    assert keep(blk) == keep(src_blk)
    added, _ = delta(run, "export_descr_buildings.txt")
    assert added and all(norm(a).startswith('recruit_pool "ce test guard"' if run.m2 else 'recruit "ce test guard"')
                         for a in added), added[:3]
    eu = text_rel(run, "export_units.txt")
    assert text_value(run, eu, "ce_test_guard") == "CE Test Guard"
    assert text_value(run, eu, "ce_test_guard_descr") == "Made by the test mod"
    assert text_value(run, eu, "ce_test_guard_descr_short") == "Test unit"
    run.restore_and_check(bdir)


def test_unit_texts_changed_then_unit_deleted(run):
    """New unit, then (two more writes) its texts changed and the unit deleted; Restore back to the first backup
    gives the original files."""
    from campaign_editor import editors as EDS
    from campaign_editor import selftest as ST
    c = ctx(run)
    first = run.apply(ST.s_units(c, run.mod))
    path = run.mod.text_file("export_units.txt")
    plan = Plan(run.mod, "unit texts", "ce_test_guard", {})
    EDS.set_text_values(plan, path, {"ce_test_guard": "CE Test Guard II",
                                     "ce_test_guard_descr_short": "Texts changed"})
    run.apply(plan)
    eu = text_rel(run, "export_units.txt")
    assert text_value(run, eu, "ce_test_guard") == "CE Test Guard II"
    assert text_value(run, eu, "ce_test_guard_descr_short") == "Texts changed"
    plan = Plan(run.mod, "unit", "ce test guard", {})
    EDS.delete_unit(plan, "ce test guard")
    run.apply(plan)
    assert not has(run, "export_descr_unit.txt", "type ce test guard")
    assert not any('"ce test guard"' in x for x in lines_of(run, "export_descr_buildings.txt"))
    run.restore_and_check(first)


# ---------------------------------------------------------------------------------------------------------------
def test_new_building_chain_copied(run):
    """New building (copy) with every level given a new name, built only by the edited faction."""
    from campaign_editor import editors as EDS
    c = ctx(run)
    edb = run.mod.load(run.mod.file("edb"))
    from campaign_editor.editors import building_blocks, fields
    chain = next(x for x in building_blocks(edb) if not x[0].startswith(("core_", "defenses", "port", "temple",
                                                                          "guild", "hinterland")))
    levels = next(fd.value.split() for fd in fields(edb, chain[1], chain[2]) if fd.key == "levels")
    names = {lv: "ce_lv%d" % i for i, lv in enumerate(levels)}
    plan = Plan(run.mod, "b", "b", {})
    EDS.copy_building(plan, chain[0], "ce_test_hall", names, factions=[c.edited])
    bdir = run.apply(plan)
    rel = "export_descr_buildings.txt"
    blk = block_after(run, rel, "building ce_test_hall", stop=lambda l: l.startswith("building "))
    assert next(x for x in blk if x.startswith("levels ")) == "levels " + " ".join(names[lv] for lv in levels)
    heads = [x for x in blk if x.split()[:1] and x.split()[0] in names.values() and "requires" in x]
    assert [h.split()[0] for h in heads] == list(names.values())
    for h in heads:
        inside = h[h.index("{") + 1:h.index("}")].replace(",", " ").split()
        assert inside == [c.edited], h
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
def test_events_added(run):
    from campaign_editor import events as EV
    from campaign_editor import selftest as ST
    c = ctx(run)
    x, y = run.mod.city_tiles(run.campaign)[ST.towns_of(c, run.mod, c.edited)[0]]
    d2, d4 = EV.turn_date(run.mod, run.campaign, 2), EV.turn_date(run.mod, run.campaign, 4)
    plan = ST.s_events(c, run.mod)
    bdir = run.apply(plan)
    added, removed = delta(run, camp_rel(run, "descr_events.txt"))
    assert removed == []
    assert added == ["event historic ce_test_news", "date %s" % d2, "position %d, %d" % (x, y),
                     "event earthquake ce_test_quake", "date %s" % d4, "position %d, %d" % (x, y)]
    if not run.m2:
        assert (d2, d4) == ("0 winter", "1 winter")     # Rome: year offset from the start + season, 2 turns a year
    he = text_rel(run, "historic_events.txt")
    assert text_value(run, he, "CE_TEST_NEWS_TITLE") == "Test news"
    assert text_value(run, he, "CE_TEST_NEWS_BODY") == "The test mod's event."
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
def test_campaign_rules_number(run):
    from campaign_editor import campaignrules as CR
    for name, title, own, base in CR.files(run.mod):
        rules = CR.read(own or base, medieval2=run.m2)
        num = next((r for r in rules if CR.check(r, "7") is None and r.value != "7"), None)
        if num:
            break
    plan = Plan(run.mod, "rules", "rules", {})
    CR.apply(plan, name, {num: "7"}, own, base)
    bdir = run.apply(plan)
    again = {r.ident: r for r in CR.read(own or base, medieval2=run.m2)}
    assert again[num.ident].value == "7"
    changed = [k for k, r in again.items() if k != num.ident and
               r.value != {x.ident: x for x in rules}.get(k, r).value]
    assert changed == []
    run.restore_and_check(bdir)


def test_campaign_start_values(run):
    from campaign_editor import campaignrules as CR
    got = [x for x in CR.files(run.mod, run.campaign) if x[0] == "descr_strat.txt"]
    name, _, own, base = got[0]
    rules = {r.key: r for r in CR.read(own, medieval2=run.m2)}
    ch = {rules[k]: "40" for k in ("brigand_spawn_value", "pirate_spawn_value") if k in rules}
    assert ch
    plan = Plan(run.mod, "rules", "campaign_start", {})
    CR.apply(plan, name, ch, own, base)
    bdir = run.apply(plan)
    added, removed = delta(run, strat_rel(run))
    assert sorted(added) == sorted("%s 40" % r.key for r in ch)
    assert sorted(r.split()[0] for r in removed) == sorted(r.key for r in ch)
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
def test_mercenary_pool(run):
    from campaign_editor import mercenaries as ME
    mod = run.mod
    path, pools = ME.read(mod, run.campaign)
    units = [u for u in ME.mercenary_units(mod) if "cheat" not in u.type]
    known = mod.regions(run.campaign)
    region = next(r for p in pools for r in p.regions if r in known)
    new = ME.Pool("ce_test_pool")
    pools.append(new)
    ME.give_regions(pools, new, [region])
    new.units = [ME.Unit(units[0].type, cost="100", max_="3", initial="3")]
    plan = Plan(mod, "mercenaries", run.campaign, {})
    ME.plan_pools(plan, run.campaign, pools)
    bdir = run.apply(plan)
    rel = camp_rel(run, "descr_mercenaries.txt")
    blk = block_after(run, rel, "pool ce_test_pool")
    assert blk[0] == "regions %s" % region
    assert blk[1] == "unit %s, exp 0 cost 100 replenish 0.05 - 0.15 max 3 initial 3" % units[0].type
    # the region left its old pool
    _, again = ME.read(run.fresh(), run.campaign)
    assert [p.name for p in again if region in p.regions] == ["ce_test_pool"]
    run.restore_and_check(bdir)


def test_rebel_type_new_and_given(run):
    from campaign_editor import rebels as RB
    from campaign_editor import selftest as ST
    c = ctx(run)
    path, types = RB.read(run.mod)
    first = next(t for t in types if t.units)
    info = run.mod.regions(run.campaign)
    region = [r for r in ST.towns_of(c, run.mod, "slave") if r in info][0]
    new = RB.RebelType("ce_test_rebels", "peasant_revolt", "3", units=list(first.units))
    new.words = "CE Test Rebels"
    plan = Plan(run.mod, "rebels", run.campaign, {})
    RB.plan_types(plan, run.campaign, types + [new], given={region: new.name})
    bdir = run.apply(plan)
    rel = E_rel(run, path)
    blk = block_after(run, rel, "rebel_type ce_test_rebels")
    assert blk[:3] == ["category peasant_revolt", "chance 3", "description ce_test_rebels"]
    assert blk[3:] == ["unit %s" % u for u in first.units]
    assert run.fresh().regions(run.campaign)[region]["rebels"] == "ce_test_rebels"
    run.restore_and_check(bdir)


def E_rel(run, path):
    return os.path.relpath(path, run.data).replace("\\", "/")


# ---------------------------------------------------------------------------------------------------------------
def test_religion_new_m2(m2):
    """Medieval II: a new religion copied from the first one, with its symbol, followed by the edited faction, a
    region's shares given (the Religions window: regionedit.apply_opts new_religions + religions)."""
    from campaign_editor import religions as RL
    from campaign_editor import selftest as ST
    from campaign_editor.regionedit import apply_opts
    run = m2
    c = ctx(run)
    names = RL.names(run.mod)
    region = ST.towns_of(c, run.mod, c.edited)[0]
    pic = os.path.join(E.SESSION, "ce_faith_%s.png" % os.getpid())
    assert ST.faith_symbol(pic)                     # the symbol drawn (the window: a picture picked)
    plan = Plan(run.mod, None, "religion")
    apply_opts(plan, run.campaign, {"new_religions": [{"name": "ce_faith", "shown": "Test Faith",
                                                       "pip_from": names[0], "picture": pic,
                                                       "factions": [c.edited]}],
                                    "religions": {region: dict({n: 0 for n in names}, **{names[0]: 60,
                                                                                          "ce_faith": 40})}})
    bdir = run.apply(plan)
    assert RL.names(run.fresh())[-1] == "ce_faith"
    rl = [norm(x) for x in lines_of(run, "descr_religions.txt")]
    assert "ce_faith" in rl and "religion ce_faith" in rl
    assert os.path.isfile(run.path("ui/pips/pip_ce_faith.tga"))
    blk = block_after(run, "descr_sm_factions.txt", "faction %s" % c.edited, stop=lambda l: l.startswith(";;;;"))
    assert "religion ce_faith" in blk, blk
    reg = [norm(x) for x in lines_of(run, "world/maps/base/descr_regions.txt")]
    i = reg.index(region)
    rel = next(x for x in reg[i:i + 12] if x.startswith("religions"))
    assert "ce_faith 40" in rel and "%s 60" % names[0] in rel, rel
    run.restore_and_check(bdir)


def test_religion_from_nothing_m2(m2):
    from campaign_editor import religions as RL
    from campaign_editor import selftest as ST
    run = m2
    c = ctx(run)
    plan = ST.s_religion_nothing(c, run.mod)
    bdir = run.apply(plan)
    assert "ce_sunfaith" in RL.names(run.fresh())
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
def test_addon_installed(run):
    """Add-ons: Sack Settlement (Rome) / Raze Settlement (Medieval II) put into the game's script/modules."""
    from campaign_editor import addons as AD
    key = "raze_settlement" if run.m2 else "sack_settlement"
    a = next(x for x in AD.library() if x.key == key)
    plan = Plan(run.mod, "addon", key, {})
    dst = AD.plan_install(plan, a, AD.read_settings(a, a.template()), run.mod)
    bdir = run.apply(plan)
    assert os.path.normcase(dst) == os.path.normcase(os.path.join(run.root, "script", "modules", key + ".nut"))
    with open(dst, encoding="utf-8") as fh:
        text = fh.read()
    assert text.strip(), "empty add-on script"
    assert AD.installed(run.fresh(), a) is not None
    run.restore_and_check(bdir)
    assert not os.path.exists(dst)


def test_module_builder_module(run):
    from campaign_editor import addons as AD
    from campaign_editor import modbuilder as MB
    import tempfile
    test = MB.new_recipe("CE Test module")
    test.update({"when": "player_turn", "once": True, "ifs": [MB.item("if", "turn", op=">=", v=2)],
                 "dos": [MB.item("do", "money", amount=1000, to="this"),
                         MB.item("do", "message", title="The Module builder works", body="1000 denarii.")]})
    assert MB.problems(test, run.mod) == []
    plan = Plan(run.mod, "addon", "ce_test_module", {})
    with tempfile.TemporaryDirectory() as d:
        text = MB.script(test)
        p = os.path.join(d, MB.key_of(test["title"]) + ".nut")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)
        a = AD.from_script(text, os.path.basename(p), p)
        AD.plan_install(plan, a, AD.read_settings(a, text), run.mod)
    bdir = run.apply(plan)
    dst = os.path.join(run.root, "script", "modules", "ce_test_module.nut")
    assert os.path.isfile(dst)
    msgs = os.path.join(run.data, "text", "custom_messages.txt")
    assert os.path.isfile(msgs)
    vals = {norm(x).split(" ", 1)[0]: norm(x).split(" ", 1)[1] for x in run.lines(msgs) if x.startswith("{")}
    assert vals.get("{ce_test_module_msg1}") == "The Module builder works"
    assert vals.get("{ce_test_module_msg1_body}") == "1000 denarii."
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
def test_faction_renamed_everywhere(run):
    from campaign_editor import factionrename as FR
    c = ctx(run)
    used = {c.template, c.edited, c.other, c.foreign, "slave"}
    old = next(n for n, _ in run.mod.factions() if n not in used)
    new = old + "_ce"
    assert not FR.problems(run.mod, old, new)
    plan = Plan(run.mod, "rename", new)
    FR.plan_rename(plan, run.campaign, old, new)
    bdir = run.apply(plan)
    names = [n for n, _ in run.mod.factions()]
    assert new in names and old not in names
    st = [norm(x) for x in lines_of(run, strat_rel(run))]
    assert any(x.startswith("faction %s," % new) for x in st)
    assert not any(x.startswith("faction %s," % old) for x in st)
    # no whole word old left in the faction files
    import re
    word = re.compile(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(old))
    for rel in ("descr_sm_factions.txt", "export_descr_unit.txt", "descr_character.txt", strat_rel(run)):
        left = [x for x in lines_of(run, rel) if word.search(x.split(";")[0])]
        assert left == [], (rel, left[:5])
    run.restore_and_check(bdir)


def test_leader_and_heir_titles(run):
    from campaign_editor import selftest as ST
    from campaign_editor.edit import read_faction
    c = ctx(run)
    now = read_faction(run.mod, run.campaign, c.edited)
    if "leader_title" not in now and "heir_title" not in now:
        pytest.skip("no leader / heir strings of %s in the text files" % c.edited)
    plan = ST.s_titles(c, run.mod)
    bdir = run.apply(plan)
    again = read_faction(run.fresh(), run.campaign, c.edited)
    assert again.get("leader_title") == "CE Duke" and again.get("heir_title") == "CE Prince"
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
def test_terrain_ground_painted(run):
    from campaign_editor import selftest as ST
    c = ctx(run)
    plan = ST.s_terrain(c, run.mod)
    bdir = run.apply(plan)
    ch = run.changed()
    assert any(x.endswith("map_ground_types.tga") for x in ch), ch
    run.restore_and_check(bdir)


def test_region_deleted(run):
    from campaign_editor import selftest as ST
    c = ctx(run)
    try:
        plan = ST.s_delete_region(c, run.mod)
    except ST.Skip as e:
        pytest.skip(str(e))
    bdir = run.apply(plan)
    run.restore_and_check(bdir)


# ---------------------------------------------------------------------------------------------------------------
# Undo this write / Restore a backup through the window (App methods, dialogs answered)
def test_app_undo_this_write(run, app, dialogs):
    from campaign_editor.edit import edit
    from campaign_editor.moddata import ModData
    app.mod = ModData(run.data)
    c = ctx(run)
    plan = edit(app.mod, run.campaign, c.edited, {"denari": 4321})
    bdir = plan.apply()                              # WRITTEN hook: the window offers Undo this write
    app.update()
    assert os.path.normcase(app._undo_bdir or "") == os.path.normcase(bdir)
    assert has(run, strat_rel(run), "denari 4321")
    app.load = lambda *a, **k: None                  # the window's own reload is not what is tested here
    from conftest import ANSWERS
    ANSWERS["Undo the last write?"] = 0              # 'Undo it'
    app.undo_write()
    assert run.changed() == []
    asked = [d["text"].split("\n")[0] for d in dialogs.dialogs]
    assert asked[-1] == "Undo the last write?", asked


def test_app_restore_two_backups_back(run, app, dialogs):
    """Tools > Restore a backup on the older of two writes: both undone, newest first."""
    import tkinter as tk
    from campaign_editor.edit import edit
    from campaign_editor.moddata import ModData
    app.mod = ModData(run.data)
    c = ctx(run)
    edit(app.mod, run.campaign, c.edited, {"denari": 111}).apply()
    edit(ModData(run.data), run.campaign, c.edited, {"denari": 222, "primary_colour": (1, 2, 3)}).apply()
    app.mod = ModData(run.data)
    app.load = lambda *a, **k: None
    app.restore()
    w = [x for x in app.winfo_children() if isinstance(x, tk.Toplevel)][-1]

    def find(top, cls):
        out = []
        for ch in top.winfo_children():
            out += find(ch, cls)
            if (ch.winfo_class() == cls) if isinstance(cls, str) else isinstance(ch, cls):
                out.append(ch)
        return out
    lb = find(w, tk.Listbox)[0]
    assert lb.size() == 2
    lb.selection_set(1)
    btn = [b for b in find(w, "TButton") if str(b.cget("text")) == "Undo back to here"][0]
    btn.invoke()
    assert run.changed() == []
    assert [d["kind"] for d in dialogs.dialogs][-2:] == ["ask", "showinfo"], dialogs.dialogs


def test_restore_refuses_a_backup_whose_copy_is_gone(run):
    """A backup with a file's copy deleted by hand: Restore refuses before touching anything."""
    from campaign_editor.edit import edit
    from campaign_editor.plan import WriteError, restore_to
    c = ctx(run)
    bdir = run.apply(edit(run.mod, run.campaign, c.edited, {"denari": 999}))
    for d, _, files in os.walk(bdir):
        for n in files:
            if n.lower() == "descr_strat.txt":
                os.remove(os.path.join(d, n))
    now = E.snapshot(run.root)
    with pytest.raises(WriteError):
        restore_to(run.fresh(), bdir)
    assert E.snapshot(run.root) == now
