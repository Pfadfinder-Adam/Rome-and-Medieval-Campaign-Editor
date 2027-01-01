# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Wrong-game tests: on Rome's data no Medieval II-only function acts (and the reverse). Each is hidden / greyed in
the window, or its core function refuses in plain words (ValueError) - and then NOTHING is written: no file changed,
no file of the other game's format made, no backup."""

import os
import tempfile

import pytest

import scen_env as E
from campaign_editor.plan import Plan, backups

M2_ONLY_FILES = ("descr_banners_new.xml", "descr_sounds_accents.txt", "descr_faction_movies.xml",
                 "descr_religions.txt", "battle_models.modeldb", "descr_campaign_db.xml")
ROME_ONLY_FILES = ("descr_event_images.txt", "descr_banners.txt", "descr_standards.txt", "descr_sm_landmarks.txt")


def nothing_written(run):
    assert run.changed() == [], run.changed()[:10]
    assert backups(run.fresh()) == []


def refused(run, fn, *words):
    """fn() raises ValueError in plain words (none of Python's own errors), and nothing is written."""
    with pytest.raises(ValueError) as e:
        plan = fn()
        if plan is not None:            # a plan made: its write must refuse
            plan.apply()
    for w in words:
        assert w.lower() in str(e.value).lower(), str(e.value)
    nothing_written(run)
    return str(e.value)


# ---------------------------------------------------------------------------------------------------------------
def test_rome_has_no_religions_and_a_new_one_is_refused(rome):
    """Medieval II's religions (descr_religions.txt): plain Rome has none - a new religion is refused in words,
    no descr_religions.txt made."""
    from campaign_editor import religions as RL
    from campaign_editor.regionedit import apply_opts
    assert RL.names(rome.mod) == []

    def go():
        plan = Plan(rome.mod, None, "religion")
        apply_opts(plan, rome.campaign, {"new_religions": [{
            "name": "ce_faith", "shown": "Test Faith", "pip_from": "", "picture": None, "draw": (230, 120, 20),
            "factions": [], "temples": 0, "builders": []}]})
        return plan
    refused(rome, go)
    assert not os.path.exists(rome.path("descr_religions.txt"))


@pytest.mark.parametrize("way", ["event", "shadow", "revolt"])
def test_rome_refuses_a_faction_that_comes_later(rome, way):
    """'Comes later' ways (an emergent faction, a shadow, a split-off): Barbarian Invasion / Medieval II only -
    plain Rome is refused (emergence.NOT_ROME), nothing written."""
    from campaign_editor import emergence as EM
    from campaign_editor.build import build
    from helpers import ctx
    assert way not in EM.ways_for(rome.mod)
    c = ctx(rome)
    start = {"way": way, "regions": [], "leader": None, "playable": False, "denari": 2000}
    if way == "event":
        from campaign_editor.events import turn_date
        start.update(date=turn_date(rome.mod, rome.campaign, 3),
                     region=[r for r, o in E_owners(rome).items() if o == "slave"][0])
    else:
        start.update({"of": c.template, "re_emergent": True})
    refused(rome, lambda: build(rome.mod, rome.campaign, c.template, "ce_later", {
        "display_name": "Later", "short_name": "Later", "adjective": "Later", "raise_faction_limit": True,
        "primary_colour": (1, 2, 3), "secondary_colour": (4, 5, 6), "start": start}))


def E_owners(run):
    from campaign_editor.strat import Strat
    return Strat(run.mod.load(run.strat())).owners()


def test_m2_has_no_wonders_and_a_wonder_is_refused(m2):
    """Rome's wonders (descr_sm_landmarks.txt, 'landmark' lines): Medieval II has none - refused in words."""
    from campaign_editor import forts as FT
    from campaign_editor.edit import edit
    from helpers import ctx
    assert FT.landmark_types(m2.mod) == []
    c = ctx(m2)
    x, y = m2.mod.city_tiles(m2.campaign)[[r for r, o in E_owners(m2).items() if o == c.edited][0]]
    refused(m2, lambda: edit(m2.mod, m2.campaign, c.edited, {"resources": {"forts": {"added": [
        {"kind": FT.LANDMARK, "type": "pyramids", "xy": [x + 3, y + 3]}]}}}))


def test_rome_town_cannot_be_made_a_castle(rome):
    """Medieval II's castles: on Rome a town made a 'castle' is refused or left a city - never 'settlement castle'
    in descr_strat.txt."""
    from campaign_editor import masstown as MT
    region = [r for r, o in E_owners(rome).items() if o == "slave"][0]
    try:
        plan = Plan(rome.mod, "towns", "towns", {})
        MT.apply(plan, rome.campaign, {"towns": {region: {"kind": "castle", "level": None}}})
        if plan.changed_files():
            plan.apply()
    except ValueError:
        nothing_written(rome)
        return
    st = rome.lines(rome.strat())
    assert not any(x.split()[:2] == ["settlement", "castle"] for x in st)


@pytest.mark.parametrize("src_game,dst_game", [("rome", "m2"), ("m2", "rome")])
def test_unit_pack_of_the_other_game_is_refused(src_game, dst_game, request):
    """Units > Unit packs: a pack exported from one game is refused by the other (packs.import_pack), nothing
    written."""
    from campaign_editor import packs as P
    from campaign_editor import selftest as ST
    import shutil
    runs = {}
    for g in (src_game, dst_game):
        src = E.pristine(g)
        dst = os.path.join(E.SESSION, "%s_%s_%s" % (request.node.name[:40], src_game, g))
        shutil.copytree(src, dst)
        runs[g] = E.Run(g, dst)
    try:
        a, b = runs[src_game], runs[dst_game]
        c = ST.Ctx(a.data, a.campaign, tempfile.mkdtemp(dir=E.SESSION))
        unit = ST.unit_names(a.mod, c.foreign, 2)[-1:]
        path = os.path.join(E.SESSION, "pack_%s.zip" % src_game)
        P.export_pack(a.mod, unit, path)
        manifest, files = P.read_pack(path)
        assert manifest.get("game") == ("medieval2" if src_game == "m2" else "rome")
        target = [n for n, _ in b.mod.factions() if n != "slave"][0]
        msg = refused(b, lambda: P.import_pack(Plan(b.mod, "pack", "pack", {}), manifest, files, [target],
                                               P.plan_names(b.mod, manifest)), "packs go between mods of one game")
        assert msg
    finally:
        for r in runs.values():
            shutil.rmtree(r.root, ignore_errors=True)


# ---------------------------------------------------------------------------------------------------------------
def test_new_faction_writes_only_its_own_games_files(run):
    """New faction: Rome writes no Medieval II file (descr_banners_new.xml, accents, faction movies...) and no
    'settlement castle'; Medieval II writes none of Rome's (descr_event_images.txt, descr_banners.txt...)."""
    from campaign_editor import selftest as ST
    from helpers import ctx
    c = ctx(run)
    run.apply(ST.s_new_faction(c, run.mod))
    made = [p for p in run.changed() if os.path.basename(p) in
            (ROME_ONLY_FILES if run.m2 else M2_ONLY_FILES)]
    pristine = os.path.join(E._PRISTINE[run.game])
    made = [p for p in made if not os.path.exists(os.path.join(pristine, p))]
    assert made == [], made
    if not run.m2:
        assert not any(x.split()[:2] == ["settlement", "castle"] for x in run.lines(run.strat()))
        assert not any(x.strip().startswith("religion") for x in run.lines(run.strat()))


# ---------------------------------------------------------------------------------------------------------------
# The window: the other game's add-on is shown with a red line, no button writes it
@pytest.mark.parametrize("key,game", [("raze_settlement", "rome"), ("one_recruit_grid", "rome"),
                                      ("sack_settlement", "m2"), ("player_diplomacy", "m2")])
def test_other_games_addon_has_no_write_button(key, game, app, request):
    import shutil
    from campaign_editor import addons as AD
    from campaign_editor.gui_addons import AddonsPanel
    from campaign_editor.moddata import ModData
    src = E.pristine(game)
    dst = os.path.join(E.SESSION, request.node.name[:60].replace("[", "_").replace("]", ""))
    shutil.copytree(src, dst)
    run = E.Run(game, dst)
    try:
        a = next(x for x in AD.library() if x.key == key)
        assert not a.fits("medieval2" if game == "m2" else "rome")
        page = AddonsPanel(app, app)
        page.rebind(ModData(run.data))
        row = next(i for i, (_, parts) in enumerate(page.rows) if any(p.key == key for p in parts))
        page.lb.selection_clear(0, "end")
        page.lb.selection_set(row)
        page.show()
        app.update_idletasks()
        if page.addon().key != key:                 # the row has a part for this game: that part is shown
            assert page.addon().fits("medieval2" if game == "m2" else "rome")
            return

        def walk(w):
            for ch in w.winfo_children():
                yield ch
                yield from walk(ch)
        texts = [str(w.cget("text")) for w in walk(page) if w.winfo_class() in ("TButton", "TLabel")]
        assert not any(t in ("Put it in", "Update it", "Preview", "Take it out") for t in texts), texts
        assert any("the loaded mod is of the other game" in t for t in texts), texts
        page.destroy()
        nothing_written(run)
    finally:
        shutil.rmtree(dst, ignore_errors=True)

