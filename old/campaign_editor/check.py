# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Check mod: read every file the tool works with and say what it found and
what it could not make sense of. Read-only - nothing is written.

The quick check reads the files; the deep one also rehearses the tool's own
work in memory for every faction (an edit that takes a rebel town with a
garrison, a new army, agent and fleet, and a new faction cloned from it) and
checks the result the way the game would read it."""

import os
import time
import traceback

from .buildings import core_chain, core_level_for, is_temple, read_buildings
from .strat import Strat, characters_after_tree
from .textio import strip_comment, tokens
from .units import read_units


# when a problem bites, worst first (Check mod files groups its PROBLEMS by these): (key, heading, words that put a
# problem there) - the first group whose words a problem holds takes it; the last takes the rest. The game's own
# order (REX / M2EX source): the files read at start-up (game_init_once_only - a bad one closes the window
# before the menu, no message), then the campaign's files when it loads (a bad one sends the player back to the
# menu), then battles and play
WHEN = [
    ("start", "the game closes before its menu (the files it reads at start-up)",
     ("is missing", "stops at the start", "stops at start", "stops at its start", "closes at the start",
      "reports at the start", "does not know", "no culture line", "no name list", "the game crashes",
      "two settlement blocks", "rehearsal for", "town pixel", "no such region", "wasteland region")),
    ("campaign", "the campaign does not load (the game goes back to its menu)", ()),
    ("load", "the campaign loads, but something is lost or the game stops on it",
     ("descr_strat", "the game stops", "core building", "governor's building", "without its towns", "temples",
      "off the map", "txt lacks", "children", "relative line", "byte for byte")),
    ("battle", "in battle", ("battle", "skeleton", "modeldb", "texture")),
    ("play", "while playing (later turns, events, winning)", ()),
]
# a stop in a file the game reads when the campaign loads, not at start-up: the campaign group
CAMPAIGN_FILES = ("descr_strat", "descr_regions", "map_regions", "town pixel", "wasteland", "settlement block",
                  "family tree", "descr_events", "rises in")
# read at start-up although their words say battle (battle_models.modeldb)
STARTUP_FILES = ("battle_models.modeldb cannot be read",)


# a crash that waits for a moment of play goes with the play group, whatever else it says
LATER = ("faction is played", "rebels appear", "victory conditions", "descr_win_conditions", "is destroyed")


def when_of(msg):
    """The WHEN key of a problem: 'start', 'campaign', 'load', 'battle' or 'play'."""
    low = msg.lower()
    if any(w in low for w in LATER):
        return "play"
    if any(w in low for w in STARTUP_FILES):
        return "start"
    for key, _, words in WHEN:
        if any(w in low for w in words):
            if key == "start" and any(w in low for w in CAMPAIGN_FILES):
                return "campaign"
            return key
    return WHEN[-1][0]


# where a problem is put right: (words in the problem, the button's words, the place - an App work or window)
FIXES = [
    (("load offers",), "Load the mod again (it offers the fix)", "load"),
    (("copy them in to set this mod's own engine settings",), "Copy them in", "engine_files"),
    (("untouched copies of the game's files",), "Take them out", "untouched_copies"),
    (("campaign rules", "max_number_of_children", "age of manhood"), "Open Campaign rules", "rules"),
    (("family tree", "children", "character_record"), "Open Characters (family tree)", "characters"),
    (("nonplayable lists",), "Open Edit faction (tick Playable)", "edit"),
    (("settlements tab", "population", "governor's building", "core building", "temples"),
     "Open Edit faction (Settlements)", "edit"),
    (("win condition", "descr_win_conditions"), "Open Edit faction (victory)", "edit"),
    (("emergent", "event", "shadow", "spawn"), "Open Events", "events"),
    (("export_descr_unit", "ownership", "battle model", "skeleton", "units in armies"), "Open Units",
     "units"),
    (("export_descr_buildings", "buildings in towns", "building"), "Open Buildings", "buildings"),
    (("town pixel", "map_regions", "region", "port", "off the map", "touch"), "Open Maps", "map"),
]


def fix_of(msg):
    """(button words, place) where the problem msg is put right, or None."""
    low = msg.lower()
    for words, label, place in FIXES:
        if any(w in low for w in words):
            return label, place
    return None


def grouped(problems):
    """[(heading, [problem...])] in WHEN order, empty groups left out."""
    out = []
    for key, heading, _ in WHEN:
        these = [p for p in problems if when_of(p) == key]
        if these:
            out.append((heading, these))
    return out


def _has_army(lines):
    return any(tokens(l)[:1] == ["army"] for l in lines)


def check_mod(mod, campaign, deep=False, progress=None, found=None):
    """A report (text) on the mod as the tool sees it; found (a list), when given, gets every problem's line."""
    out, problems = [], [] if found is None else found

    def say(msg):
        out.append(msg)

    def bad(msg):
        problems.append(msg)

    def step(msg):
        if progress:
            progress(msg)

    t0 = time.time()
    say("Mod: %s" % mod.data)
    say("Campaign: %s" % campaign)
    say("")
    # ---- files ----
    say("FILES")
    needed = [("sm_factions", True), ("names", True), ("edu", True), ("edb", True), ("character", False),
              ("model_strat", False), ("banners", False), ("traits", False), ("ancillaries", False)]
    for key, must in needed:
        p = mod.file(key)
        say("    %-28s %s" % (key, mod.rel(p) if p else ("MISSING" if must else "not there (fine)")))
        if not p and must:
            bad("%s is missing" % key)
    for name in ("descr_strat.txt", "descr_regions.txt", "map_regions.tga", "map_ground_types.tga",
                 "map_features.tga", "map_heights.tga", "descr_win_conditions.txt"):
        p = mod.campaign_file(campaign, name)
        say("    %-28s %s" % (name, mod.rel(p) if p else "MISSING"))
        if not p and name in ("descr_strat.txt", "descr_regions.txt", "map_regions.tga"):
            bad("%s is missing" % name)
    texts = mod.campaign_text_files(campaign)
    say("    %-28s %d file(s)" % ("text tables", len(texts)))
    say("")
    if problems:
        say("PROBLEMS")
        for p in problems:
            say("    " + p)
        return "\n".join(out)

    # ---- factions ----
    step("factions...")
    facs = mod.factions()
    names = [n for n, _ in facs]
    s = Strat(mod.load(mod.campaign_file(campaign, "descr_strat.txt")))
    in_strat = [fb.name for fb in s.factions]
    say("FACTIONS: %d in descr_sm_factions.txt, %d blocks in descr_strat.txt" % (len(names), len(in_strat)))
    for n in in_strat:
        if n not in names:
            bad("descr_strat.txt has a block for '%s', which descr_sm_factions.txt does not know" % n)
    from .eventimages import problem as defeated_problem
    why = defeated_problem(mod, len(names))
    if why:
        bad(why + "; Load offers to put it right")
    from .strat import headers_out_of_order
    for n, _ in headers_out_of_order(mod.load(mod.campaign_file(campaign, "descr_strat.txt"))):
        bad("%s: its first lines in descr_strat.txt are out of the games' order (e.g. denari before ai_label, "
            "or superfaction before dead_until_resurrected) - the game starts it without its towns; Load offers to put them in order" % n)
    from .strat import event_lines, faction_option_words, unlisted_factions
    from .strat import settlement_order_problems
    from .limits import engine_of as _eng
    eng = _eng(mod)

    def logged(head, then, engines=("REX.exe", "M2EX.exe")):
        """A stop of the original exe that REX / M2EX only log and go on past (their source): a note, no problem."""
        if eng in engines:
            say("    note: %s - %s logs it and goes on (%s)" % (head, eng[:-4], then))
            return True
        return False
    if eng not in ("REX.exe", "M2EX.exe"):          # both log 'Unexpected header' and skip the line
        for region, fac, word in settlement_order_problems(s)[:8]:
            bad("%s (%s): '%s' stands after the town's first building in descr_strat.txt - the game stops at the "
                "start ('Unexpected header %s, only buildings and garrisoned armies allowed after first building'); "
                "move it above the buildings" % (region, fac, word, word))
    for n in unlisted_factions(s):
        bad("%s: its block in descr_strat.txt is in none of the playable / unlockable / nonplayable lists at the "
            "file's top - the game stops at the start ('Faction %s not listed in playable/nonplayable header section.'); add it "
            "to one of the lists (Edit faction: tick Playable)" % (n, n))
    for why in faction_block_problems(s):
        bad(why)
    for why in faction_name_key_problems(mod):
        bad(why)
    for why in sound_faction_problems(mod, campaign, names):
        if PREBATTLE in why:
            bad("%s - the game reads this file only up to the first such line ('Wrong faction type'): the speeches after "
                "it and the sound files listed after it in descr_sounds.txt are missing in the game; take them out of "
                "the file or rename them to a faction of the mod" % why)
        elif not logged(why, "that name is skipped; take it out or name a faction of the mod", ("M2EX.exe",)):
            bad("%s - the original game may stop as it loads the file ('Unknown faction'); take "
                "them out of the file or rename them to a faction of the mod" % why)
    for why in export_buildings_key_problems(mod, eng):
        bad(why)
    from .strat import undiscovered_playable
    for n in undiscovered_playable(s):
        # M2EX logs it and leaves the faction discovered - the tester saw the plain game's
        # aztecs so: the factions after it load
        if logged("%s: playable (or unlockable) but 'undiscovered' in descr_strat.txt ('Playable faction <%s> marked "
                  "as undiscovred.')" % (n, n), "the faction is played as discovered", engines=("M2EX.exe",)):
            continue
        bad("%s: playable (or unlockable) but its block in descr_strat.txt says 'undiscovered' - Medieval II stops "
            "reading the factions there ('Playable faction <%s> marked as undiscovred.') and every faction after it "
            "is lost (no towns, no armies); untick Playable (Edit faction) or delete the 'undiscovered' line" % (n, n))
    ev = event_lines(s.lines)
    if ev:
        bad("descr_strat.txt has %d event line(s) at its top (line %s) - the game does not read them there "
            "('Events are no longer supported in strat.txt, and must be added to events.txt'); move them to "
            "descr_events.txt (Events)" % (len(ev), ", ".join(str(i + 1) for i in ev[:5])))
    from .limits import engine_of as _engine, game_kind as _kind
    from .strat import character_walls, trait_level_walls
    if not _engine(mod):                            # the original exes' walls (REX / M2EX: no number is a limit)
        for w in character_walls(s.lines, _kind(mod))[:8]:
            bad("descr_strat.txt: the game stops at the start ('%s'); lower it (Characters)" % w)
        tf = mod.find("export_descr_character_traits.txt")
        for name, n in trait_level_walls(mod.load(tf).texts()) if tf else []:
            bad("export_descr_character_traits.txt: the trait %s has %d levels - the game stops at the start ('Too "
                "many levels for trait(%s). Max is 10.')" % (name, n, name))
    if not _engine(mod):                            # REX / M2EX know more words there
        for fac, word, n in faction_option_words(s.lines, _kind(mod))[:8]:
            say("    note: descr_strat.txt line %d (%s): '%s' - the game does not know this word in a faction's head "
                "and skips the line without a word (a misspelling does nothing)" % (n, fac, word))
    from .campaignrules import strat_order_problems
    for why in strat_order_problems(mod.load(mod.campaign_file(campaign, "descr_strat.txt"))):
        bad(why)
    from .buildings import core_problem, pop_problem, population_of, settlement_info, settlement_kind
    from .masstown import known_buildings
    strat_f = mod.load(mod.campaign_file(campaign, "descr_strat.txt"))
    try:
        core_known = known_buildings(mod)
    except Exception:
        core_known = {}
    strat_lines = strat_f.texts()                   # once: a big map has hundreds of towns
    for fb in s.factions:
        for st in fb.settlements:
            lines = [l.rstrip("\r\n") for l in strat_lines[st.start:st.end]]
            why = pop_problem(population_of(lines), settlement_info(lines)[0], settlement_kind(lines) == "castle",
                              mod)
            if why and not logged("%s (%s): %s" % (st.region, fb.name, why), "the population set to the level's own"):
                bad("%s (%s): %s - the game stops reading descr_strat.txt there (towns, armies and diplomacy after "
                    "it are lost); set the population or the level on the Buildings tab or in the town's window" % (st.region, fb.name, why))
            why = core_problem(lines, core_known)
            if why and not logged("%s (%s): %s" % (st.region, fb.name, why), "the town keeps its level",
                                  ("M2EX.exe",)):
                bad("%s (%s): %s - the game stops at the campaign's start ('The castle core building level should be "
                    "EQUAL the settlement level!' / 'The core building level should be one less than the settlement "
                    "level!'); set its level or its governor's building in the town's window" % (st.region, fb.name,
                                                                                                   why))
    from .family import children_order_problems, read as read_family, records_too_old
    for fb in s.factions:                           # children oldest first, as the games want them
        try:
            wrong = children_order_problems(read_family(strat_f, fb.name, s))
        except Exception:
            continue
        for father, younger, older in wrong[:3]:
            bad("%s: %s's children - %s is written before the older %s; the game wants them oldest first ('... is "
                "supposed to be younger than ...')" % (fb.name, father, younger, older))
    from .family import child_ages, dropped_records
    ages = child_ages(mod)
    for fb in s.factions:                           # records the game leaves out of the family tree
        try:
            gone = dropped_records(read_family(strat_f, fb.name, s), ages)
        except Exception:
            continue
        for name, why in gone[:5]:
            if why == "woman":
                bad("%s: %s (off the map, character_record in descr_strat.txt) is a woman with no husband and no "
                    "father on the family tree - the game leaves her out ('is neither married, nor has a father and "
                    "will be ommited from the game'); put her on a relative line (Family tree)" % (fb.name, name))
            else:
                bad("%s: %s (off the map, character_record in descr_strat.txt) is a child with no father on the "
                    "family tree - the game leaves the child out ('The child character record %s has no father and "
                    "will be ommited'); give the child a father (Family tree)" % (fb.name, name, name))
    from .limits import manhood_age
    manhood = manhood_age(mod)
    for name, age in records_too_old(strat_f.texts(), manhood):     # a living man off the map must be a boy
        if logged("%s: a living man off the map (character_record) of %d, the age of manhood is %d"
                  % (name, age, manhood), "he stays off the map"):
            continue
        bad("%s: a living man off the map (character_record) of %d, the mod's age of manhood is %d - the game "
            "stops: 'is a live male of age > ... and so must be created as a named character'; make him %d or "
            "younger (Family tree), or raise the age of manhood (Campaign rules)" % (name, age, manhood, manhood - 1))
    from .limits import game_kind
    if game_kind(mod) == "medieval2":
        from .campaignrules import game_data, read as read_rules
        from .moddata import _ci
        from . import family as FM
        gd = game_data(mod)
        cdb = mod.find("descr_campaign_db.xml") or (_ci(gd, "descr_campaign_db.xml") if gd else None)
        cdb_rules = read_rules(cdb) if cdb else []
        rule = next((r for r in cdb_rules if r.key == "max_number_of_children"), None)
        for why in level_rule_problems(cdb_rules):
            bad(why)
        most_allowed = int(rule.value) if rule is not None and str(rule.value).isdigit() else None
        if most_allowed is not None:
            for fb in s.factions:
                try:
                    tree = FM.read(strat_f, fb.name, s)["tree"]
                except Exception:
                    continue
                for father, wife, kids in tree:
                    if len(kids) > most_allowed:
                        bad("%s: %s has %d children, descr_campaign_db.xml max_number_of_children is %d - the game "
                            "stops reading descr_strat.txt at that family's relative line; raise the number (Campaign rules... "
                            "at the top) or take a child out" % (fb.name, father, len(kids), most_allowed))
        for why in ai_label_problems(mod, strat_f):
            bad(why)
    no_culture = [n for n, c in facs if not c]
    if no_culture:
        bad("no culture line for: %s" % ", ".join(no_culture))
    missing_pool = [n for n in in_strat if n != "slave" and not (mod.name_pool(n) or {}).get("characters")]
    if missing_pool:
        bad("no name list in descr_names.txt for: %s" % ", ".join(missing_pool))
    say("    cultures: %s" % ", ".join(sorted({c for _, c in facs if c})))

    # ---- units, buildings ----
    step("units and buildings...")
    units = read_units(mod.load(mod.file("edu")))
    types = {u.type for u in units}
    say("UNITS: %d in export_descr_unit.txt (%d mercenaries, %d ships)" % (
        len(units), sum(u.mercenary for u in units), sum(u.category == "ship" for u in units)))
    from .units import edu_problems, officers_over
    from .limits import engine_of, game_kind
    no_owner = no_ownership_words([u.type for u in units if not u.ownership], engine_of(mod))
    if no_owner:
        (bad if no_owner[0] else say)(no_owner[1])
    from .units import projectile_names, unit_card
    from .models import mount_classes
    unit_problems = edu_problems(mod.load(mod.file("edu")).texts(), facs, game_kind(mod), engine_of(mod),
                                 projectile_names(mod, game_kind(mod)), set(mount_classes(mod)) or None)
    for m in unit_problems[:12]:
        bad(m)
    if len(unit_problems) > 12:
        bad("... and %d more export_descr_unit.txt problem(s) of the same kinds (the game stops at the start on each)" % (len(unit_problems) - 12))
    if engine_of(mod):                              # REX keeps 9 officers, M2EX 3, the rest ignored
        from .limits import officers_kept
        kept = officers_kept(mod)
        many = officers_over(mod.load(mod.file("edu")).texts(), kept)
        if many:
            say("    note: %d unit(s) with more than %d officer lines - %s keeps the first %d and ignores the rest "
                "(a log line, no stop), e.g. %s" % (len(many), kept, engine_of(mod)[:-4], kept, ", ".join(many[:3])))
    no_card = [u.type for u in units if u.category != "non_combatant" and not unit_card(mod, u)]
    if no_card:                                     # not a crash: logs/missing_images.txt + the generic card
        say("    note: %d unit(s) without a card of their own - the game shows its generic card (and lists them in "
            "logs/missing_images.txt), e.g. %s" % (len(no_card), ", ".join(no_card[:3])))
    blds = read_buildings(mod.load(mod.file("edb")))
    chains = {b.name: b for b in blds}
    say("BUILDINGS: %d chains, %d levels in export_descr_buildings.txt" % (
        len(blds), sum(len(b.levels) for b in blds)))
    from .buildings import reader_problems
    edb_problems = reader_problems(blds, mod.load(mod.file("edb")).texts(), facs, types, engine_of(mod))
    for m in edb_problems[:12]:
        bad(m)
    if len(edb_problems) > 12:
        bad("... and %d more export_descr_buildings.txt problem(s) of the same kinds (the game stops at the start on each)" % (len(edb_problems) - 12))
    if not any(b.lower().startswith("core") for b in chains):
        say("    (no core_building chain: settlements are not grown by the governor's building)")
    md = _modeldb_report(mod)
    if md:
        (bad if md[0] else say)(md[1])
        for fault, words in (md[2] if len(md) > 2 else []):
            (bad if fault else say)(words if fault else "    note: " + words)
    lost = skeleton_problems(mod)
    if lost:
        bad("%d battle model(s) name a skeleton descr_skeleton.txt lacks, e.g. %s - the game stops at the start "
            "(\"Unable to find skeleton\"); give them a skeleton this mod has (a model brought from a mod with "
            "animations of its own: bring it again - the nearest skeleton is taken now)"
            % (len(lost), ", ".join("%s (%s)" % (m, ", ".join(sk[:2])) for m, sk in lost[:3])))
    for m in bone_problems(mod):
        bad(m)
    lacking = weapons_texture_problems(mod)
    if lacking:
        bad("%d battle model(s) give a faction its texture but no weapons texture (texture_attachments) line, e.g. %s "
            "- in Medieval II its men look like bare skeletons in battle; vanilla gives every faction both"
            % (len(lacking), ", ".join("%s (%s)" % (m, ", ".join(fs[:3])) for m, fs in lacking[:3])))

    # ---- map ----
    step("map...")
    regions = mod.regions(campaign)
    tiles = mod.city_tiles(campaign)
    from .mapedit import ports
    prt = ports(mod, campaign)
    owners = s.owners()
    img = mod.region_map(campaign)
    say("MAP: %d x %d tiles, %d regions in descr_regions.txt, %d town pixels, %d ports" % (
        img.width, img.height, len(regions), len(tiles), len(prt)))
    say("    settlements in descr_strat.txt: %d; regions left out (the game makes rebel villages): %d" % (
        len(owners), sum(1 for r in regions if r not in owners and tiles.get(r))))
    for r in owners:
        if r not in regions:
            bad("settlement of '%s' in descr_strat.txt, but no such region in descr_regions.txt" % r)
        elif regions[r].get("wasteland"):
            bad("'%s' is a wasteland region (no town) but descr_strat.txt gives it a settlement" % r)
        elif r not in tiles:
            bad("region '%s' has no town pixel (black) in map_regions.tga" % r)
    for town, msg in region_label_problems(mod, campaign, regions):
        if town or not logged(msg, "the region shows no name"):
            bad(msg if town or eng else msg + " - the game stops at the start of the campaign")
    waste = [r for r in regions if regions[r].get("wasteland")]
    if waste:
        from .limits import engine_of
        say("    wasteland regions (REX / M2EX: no town, no owner): %d - %s" % (len(waste), ", ".join(waste[:5])))
        if not engine_of(mod):
            bad("%d wasteland region(s) (%s) but no REX / M2EX beside the game - the original exe knows no "
                "wasteland: put the engine in, or give them towns (right click their land on the Map)" % (
                    len(waste), ", ".join(waste[:5])))
        from . import resources as RS
        on = RS.on_wasteland(mod, campaign, RS.read(mod.load(mod.campaign_file(campaign, "descr_strat.txt"))))
        if on:
            bad("%d resource(s) of descr_strat.txt lie on a wasteland's land (%s) - %s; take them out or move them "
                "(Map: drag, right click)" % (len(on), ", ".join("%s at %d, %d in %s" % (r.kind, r.xy[0], r.xy[1], w)
                                                                 for r, w in on[:4]), RS.WASTE_WORDS))
    from .buildings import settlement_info as _info
    for fb in s.factions:                           # 'Settlement specifies port, but this region is not allowed a port'
        for st in fb.settlements:
            pb = [c for c, _ in _info(s.lines[st.start:st.end])[1] if c.lower().startswith(("port", "castle_port"))]
            if pb and st.region in regions and st.region not in prt:
                bad("%s (%s): its descr_strat.txt town has %s but the region has no port on the map - the game leaves "
                    "the port building out ('this region is not allowed a port'); place a port (Map) or take it out"
                    % (st.region, fb.name, ", ".join(pb)))
    # Medieval II: one guild building a town (the engine stops at the campaign's start: 'Adding guild building to
    # settlement buildings list, but there is already a guild building here!' - the
    # log of a report); a guild's building is named in export_descr_guilds.txt
    guilds = guild_buildings(mod)
    if guilds:
        for fb in s.factions:
            for st in fb.settlements:
                gs = [c for c, _ in _info(s.lines[st.start:st.end])[1] if c.lower() in guilds]
                if len(gs) > 1 and not logged("%s (%s): %d guild buildings in one town (%s)" % (
                        st.region, fb.name, len(gs), ", ".join(gs)), "the first one kept", ("M2EX.exe",)):
                    bad("%s (%s): its descr_strat.txt town has %d guild buildings (%s) - the game allows one and stops "
                        "at the campaign's start ('there is already a guild building here'); take all but one out "
                        "(Buildings)" % (st.region, fb.name, len(gs), ", ".join(gs)))
    from . import resources as RS2
    wet = [r for r in RS2.read(mod.load(mod.campaign_file(campaign, "descr_strat.txt")))
           if RS2.problem(mod, campaign, r.xy)]
    if wet:
        say("    note: %d resource(s) of descr_strat.txt lie on sea or off the map - the game ignores them ('positioned "
            "on an invalid tile'), e.g. %s" % (len(wet), ", ".join("%s at %d, %d" % (r.kind, r.xy[0], r.xy[1])
                                                                   for r in wet[:3])))
    no_pixel = [r for r in regions if r not in tiles and not regions[r].get("wasteland")]
    if no_pixel:
        bad("%d region(s) without a town pixel: %s" % (len(no_pixel), ", ".join(no_pixel[:5])))
    seen = {}
    for fb in s.factions:
        for st in fb.settlements:
            if st.region in seen:
                bad("%s has two settlement blocks (%s and %s) - the game crashes" % (st.region, seen[st.region], fb.name))
            seen[st.region] = fb.name

    # ---- the engine's limits, win conditions, rebels ----
    step("limits...")
    for msg, fault in engine_limits(mod, campaign, regions, units, blds, img):
        (bad if fault else say)(msg)
    for msg in win_condition_problems(mod, campaign, regions, names):
        bad(msg)
    for msg in rebel_problems(mod, units):
        bad(msg)
    for msg in custom_battle_problems(mod, units):
        bad(msg)
    for msg in misplaced_attribute_words(mod):
        say(msg)
    for msg in region_rebel_problems(mod, regions):
        bad(msg)
    for msg in slaves_problems(mod, regions):
        bad(msg)
    from .emergence import problems as later_problems       # emergent / shadow / split-off factions
    faults, notes = later_problems(mod, campaign)
    for msg in faults:
        bad(msg)
    for msg in notes:
        say("    note: " + msg)
    ring = town_ring_problems(mod, campaign)
    serious = [m for s_, m in ring if s_]
    for m in serious[:8]:
        bad(m)
    if len(serious) > 8:
        bad("... and %d more town / port placement problem(s) of the same kind" % (len(serious) - 8))
    for m in port_sea_problems(mod, campaign):
        bad(m)
    for m in town_tile_problems(mod, campaign) + double_port_problems(mod, campaign):
        bad(m)
    for m in port_tile_notes(mod, campaign):
        say("    note: " + m)
    for m in unknown_colour_problems(mod, campaign):
        bad(m)
    light = [m for s_, m in ring if not s_]
    if light:
        say("    note: %d town(s) touch another region's land (vanilla never does; the game may still run - "
            "HLR has 6), e.g. %s" % (len(light), light[0]))

    # ---- start positions ----
    step("characters...")
    nchar = sum(len(fb.characters) for fb in s.factions)
    say("CHARACTERS: %d in descr_strat.txt" % nchar)
    for n in characters_after_tree(s, game_kind(mod) == "medieval2"):    # Medieval II reads them mixed
        bad("%s: a character stands after the family tree lines - the game crashes" % n)
    from .strat import empty_armies, stray_units
    for _, a in stray_units(s):
        bad("%s - the game stops reading the factions there: this faction's family and every faction after it "
            "(the rebels too) are lost, and playing one of them crashes the start; take the line out or put it "
            "under an army" % a)
    for a in empty_armies(s):
        if not a.startswith("the garrison of "):     # a town's own one is said with its town below
            bad("%s: an army with no unit - the game stops reading the campaign there ('Must add at least one unit "
                "to an army') and every faction after it is lost; give it a unit or take it out" % a)
    unknown_units, unknown_buildings, off_map, bad_names = set(), set(), [], []
    pools = {}
    for fb in s.factions:
        pool = pools.setdefault(fb.name, mod.name_pool(fb.name) or {})
        first = set(pool.get("characters", []))
        for c in fb.characters:
            lines = s.lines[c.start:c.end]
            for l in lines:
                t = tokens(l)
                if t[:1] == ["unit"]:
                    from .start import unit_name
                    u = unit_name(l)
                    if u not in types:
                        unknown_units.add(u)
            if c.xy and not (0 <= c.xy[0] < img.width and 0 <= c.xy[1] < img.height):
                off_map.append("%s (%s)" % (c.name, fb.name))
            if fb.name != "slave" and first and c.name and c.name.split()[0] not in first and c.named:
                bad_names.append("%s (%s)" % (c.name, fb.name))
        for st in fb.settlements:
            for u in st.garrison:                   # the town's own garrison (garrisoned_army, no captain)
                if u not in types:
                    unknown_units.add(u)
            if st.garrison_at is not None and not st.garrison and not logged(
                    "%s: 'garrisoned_army' with no unit under it" % st.region, "the line skipped"):
                bad("%s: 'garrisoned_army' with no unit under it - the game stops ('must add at least one unit "
                    "to the garrison army'); give it units or take the line out" % st.region)
            _, bs = settlement_info(s.lines[st.start:st.end])
            temples = [c for c, _ in bs if is_temple(c)]
            if len(temples) > 1 and not logged("%s holds %d temples (%s)" % (st.region, len(temples), ", ".join(
                    temples)), "the town keeps them", ("M2EX.exe",)):
                bad("%s holds %d temples (%s) - the game stops: 'Settlement specified with multiple temple "
                    "buildings'; keep one" % (st.region, len(temples), ", ".join(temples)))
            lines = s.lines[st.start:st.end]
            core = core_chain(chains, settlement_kind(lines) or "city")
            want = core_level_for(core, settlement_info(lines)[0]) if core is not None else None
            if want is not None and not any(c.lower().startswith("core") for c, _ in bs):
                bad("%s (%s): a %s without its governor's building (%s %s) - the game stops: 'has not been given a "
                    "core building'" % (st.region, fb.name, settlement_info(lines)[0], core.name, want.name))
            for chain, level in bs:
                b = chains.get(chain)
                if not b or not b.level(level):
                    unknown_buildings.add("%s %s" % (chain, level))
    if unknown_units:
        bad("units in armies that export_descr_unit.txt lacks: %s" % ", ".join(sorted(unknown_units)[:8]))
    if unknown_buildings:
        bad("buildings in towns that export_descr_buildings.txt lacks: %s" % ", ".join(sorted(unknown_buildings)[:8]))
    if off_map:
        bad("characters off the map: %s" % ", ".join(off_map[:5]))
    for msg in building_condition_problems(mod):
        bad(msg)
    tree = building_tree_problems(mod)
    for msg in tree[:12]:
        bad(msg)
    if len(tree) > 12:
        bad("... and %d more problem(s) in the shape of export_descr_buildings.txt" % (len(tree) - 12))
    if bad_names:
        say("    note: %d named character(s) whose first name is not in their faction's list "
            "(fine if the game has the string), e.g. %s" % (len(bad_names), ", ".join(bad_names[:3])))
    from . import events as EV
    ep = EV.path_of(mod, campaign)
    for ev in EV.read(mod.load(ep)) if ep else []:
        why = EV.place_problem(mod, campaign, ev["kind"], ev.get("position"))
        if why:
            bad("descr_events.txt, event %s: %s" % (ev["name"], why))
    gaps = EV.text_gaps(mod, campaign)
    if gaps:
        say("    note: %d event(s) without their words in historic_events.txt - the game shows their scroll empty "
            "('Couldn't find title / description string'), no crash: %s; Events writes them" % (
                len(gaps), "; ".join("%s (%s: no %s)" % (n, w, " / ".join(k.rsplit("_", 1)[1] for k in lack))
                                     for n, w, lack in gaps[:5]) + (" ..." if len(gaps) > 5 else "")))
    from .diplomacy import foreign_lines
    foreign = foreign_lines(s)
    if foreign:
        bad("descr_strat.txt: %d diplomacy line(s) in the other game's form (line %s) - this game reads none of them "
            "and Medieval II loses the whole diplomacy at the start; Load offers to put them right"
            % (len(foreign), ", ".join(str(i + 1) for i, _ in foreign[:5])))
    say("DIPLOMACY: %d core_attitudes, %d faction_relationships lines" % (
        sum(1 for l in s.lines if tokens(l)[:1] == ["core_attitudes"]),
        sum(1 for l in s.lines if tokens(l)[:1] == ["faction_relationships"])))

    # ---- the menus (the Interface work's file) ----
    from . import lnt as LNT
    menu = LNT.problems(mod)
    for p in menu:
        bad(p)
    if LNT.find(mod):
        say("MENUS: %s - %s" % (os.path.basename(LNT.find(mod)), "%d problem(s)" % len(menu) if menu else "fine"))
        pickable = sum(len(lst["items"]) for lst in (s.playable, s.unlockable) if lst)
        try:
            short = LNT.slots_short(LNT.Lnt.load(LNT.find(mod)), pickable)
        except (OSError, LNT.LntError):
            short = []
        for page, have in short:
            bad("menu %s, page %s: %d faction slot(s) for %d playable faction(s) - the faction-select screen shows "
                "only %d; Interface > right click on a slot > Faction slots... adds the rest"
                % (os.path.basename(LNT.find(mod)), page, have, pickable, have))

    # ---- the rivers of the campaign map (map_features.tga) ----
    try:
        rivers = river_problems(mod, campaign)
    except (OSError, ValueError):
        rivers = None
    if rivers is not None:
        broken, shapes = rivers
        for x, y, n in broken[:8]:
            bad("map_features.tga: a river piece of %d tile(s) at %d, %d joins no sea, map edge, river source or "
                "other river by a side (touching by a corner does not count) - the game leaves it out of the map; "
                "join it in the Terrain editor (Rivers)" % (n, x, y))
        if len(broken) > 8:
            bad("map_features.tga: %d more river piece(s) like that" % (len(broken) - 8))
        squares = [s for s in shapes if s[0] == "square"]
        loops = [s for s in shapes if s[0] == "loop"]
        for _, x, y, n in [s for s in shapes if s[0] == "ring"][:8]:
            bad("map_features.tga: the river at %d, %d (%d tile(s)) closes into a ring with no river source on it - "
                "the game walks such a ring for ever and closes without a word while it builds the map; open it by "
                "one tile or put a river source on it (Terrain editor, Rivers)" % (x, y, n))
        if squares:
            from .limits import game_kind as _gk
            fault, words = river_square_words(squares, _gk(mod))
            (bad if fault else say)(words)
        if loops:
            say("    note: map_features.tga: %d river(s) rejoining themselves round land (first at %d, %d) - the "
                "guides warn of it, yet HLR runs with 6" % (len(loops), loops[0][1], loops[0][2]))
        say("RIVERS: %s" % ("%d piece(s) the game leaves out" % len(broken) if broken else "every river joined"))

    # ---- the textures named inside the campaign-map models (a missing one stops the game) ----
    from . import castex
    try:
        models = castex.used_models(mod)
        lost = castex.problems(mod)
    except OSError:
        models, lost = {}, []
    for p in lost:
        bad(p)
    for p in castex.path_problems(mod):
        bad(p)
    if models:
        say("MODEL TEXTURES: %d campaign-map model(s) that take their texture from the model - %s" % (
            len(models), "%d texture(s) not found" % len(lost) if lost else "every texture found"))

    for p in untouched_problems(mod):
        bad(p)

    # ---- what the factions the editor made still share with another faction (none stops the game) ----
    from . import traces
    try:
        made = traces.made_factions(mod)
    except Exception:
        made = {}
    for fac, tmpl in sorted(made.items()):
        step("Traces of another faction in %s..." % fac)
        try:
            lines = traces.summary(traces.traces(mod, campaign, fac))
        except Exception as e:
            lines = ["(not read: %s)" % e]
        if lines:
            say("")
            say("TRACES OF ANOTHER FACTION in %s (made from %s; nothing here stops the game - for a faction of its "
                "own: Art > Faction emblem, Recolour all its pictures..., Name list..., Roster):" % (fac, tmpl))
            for line in lines:
                say("    " + line)

    # ---- deep: rehearse the tool's work for every faction ----
    if deep:
        say("")
        say("REHEARSAL (in memory, nothing written): the editor tries its own work on every faction - a town taken, "
            "an army, a new faction made from it; a line below is about the editor, not a fault in your files")
        fails = rehearse(mod.data, campaign, step)
        ok = len([f for f in in_strat if f != "slave"]) - len(fails)
        say("    %d faction(s) fine" % ok)
        for fac, msg in fails:
            say("    %s: %s" % (fac, msg))
            if "internal" in msg or "Error" in msg:
                bad("rehearsal for %s: %s" % (fac, msg))

    say("")
    if problems:
        say("PROBLEMS (%d) - worst first, by when the game would meet them" % len(problems))
        for heading, these in grouped(problems):
            say("    -- %s --" % heading)
            for p in these:
                say("    " + p)
    else:
        say("No problems found.")
    say("(%.1f s)" % (time.time() - t0))
    return "\n".join(out)


def untouched_problems(mod):
    """A mod built on the plain game holding files that are the game's own, byte for byte (newmod.untouched_copies):
    one line naming the folders, with its 'Take them out' button (the user: copies shadow a modder's own)."""
    try:
        from .newmod import untouched_copies
        found = untouched_copies(mod.data)
    except Exception:
        return []
    if not found:
        return []
    folders = sorted({os.path.relpath(os.path.dirname(p), mod.data).replace("\\", "/") for p in found})
    return ["%d untouched copies of the game's files in this mod, byte for byte the game's own (%s%s) - nobody changed "
            "them, the game reads them from its own data anyway, and here they hide what you put in elsewhere (a "
            "campaign of your own, another mod's files). Take them out (backed up: Restore puts them back)."
            % (len(found), ", ".join(folders[:4]), " and %d more folder(s)" % (len(folders) - 4) if len(folders) > 4
               else "")]


def guild_buildings(mod):
    """{chain (lower case)} of the guilds' buildings (export_descr_guilds.txt 'building <chain>'), empty without it."""
    try:
        p = mod.find_any("export_descr_guilds.txt")
        if not p:
            return set()
        from .textio import strip_comment
        out = set()
        for line in mod.load(p).texts():
            t = strip_comment(line).split()
            if t[:1] == ["building"] and len(t) > 1:
                out.add(t[1].lower())
        return out
    except Exception:
        return set()


def level_rule_problems(rules):
    """Medieval II's descr_campaign_db.xml rules naming a settlement level (siege_gear_required_for_castle_level...)
    with a word the game does not know - it stops at its start (a report: 'Unknown settlement level :
    motte_and_bailey'; the game spells it moot_and_bailey there)."""
    from .campaignrules import level_problem
    out = []
    for r in rules:
        why = level_problem(r, r.value)
        if why:
            out.append("descr_campaign_db.xml: %s '%s' is %s - the game says 'Unknown settlement level' at its start "
                       "and leaves that rule unset (a mod's moat_and_bailey: it went on); pick one "
                       "in Campaign rules" % (r.key, r.value, why))
    return out


def ai_label_problems(mod, strat_f):
    """Medieval II: a faction's `ai_label` in descr_strat.txt that descr_campaign_ai_db.xml has no
    <faction_ai_label name=...> for (a report: M2EX stopped at the campaign's start with 'Could not link faction
    ... to AI label greek': a crash on that faction's turn). [] when the file is not found."""
    import re
    from .campaignrules import game_data
    from .moddata import _ci
    gd = game_data(mod)
    db = mod.find("descr_campaign_ai_db.xml")
    where = mod.rel(db) if db else "(the game's) data/descr_campaign_ai_db.xml"
    db = db or (_ci(gd, "descr_campaign_ai_db.xml") if gd else None)
    if not db:
        return []
    try:
        with open(db, "rb") as fh:
            names = re.findall(r"<\s*faction_ai_label\s+name\s*=\s*[\"']([^\"']+)", fh.read().decode("latin-1"))
    except OSError:
        return []
    known = {n.lower() for n in names}
    out = []
    for fb in Strat(strat_f).factions:
        for i in range(fb.start + 1, fb.end):
            t = tokens(strip_comment(strat_f.text(i)))
            if len(t) > 1 and t[0] == "ai_label" and t[1].lower() not in known:
                out.append("%s: ai_label %s in descr_strat.txt is not in %s (it has %s) - the game stops with "
                           "'Could not link faction ... to AI label %s'; pick one of those for it, or add that label "
                           "to the file" % (fb.name, t[1], where, ", ".join(sorted(set(names))) or "none", t[1]))
                break
    return out


def skeleton_problems(mod):
    """[(model, [skeletons])] of descr_model_battle.txt naming a skeleton the game does not load for this mod - the
    game stops at the start: "Unable to find skeleton '...'" (models brought from a mod with animations of its
    own). The game reads ONE route (packs.known_skeletons): the animation set when one loads - then
    descr_skeleton.txt is not read -, else descr_skeleton.txt, with descr_skeleton_ex.txt on top. [] when none is
    read. Names compared EXACTLY, letter case too: the engine finds a skeleton by its RESOURCE_ID."""
    from .models import TEXT_FILE
    from .packs import _block_lines, known_skeletons, type_blocks
    known = known_skeletons(mod, exact=True)
    path = mod.find(TEXT_FILE)
    if not known or not path:
        return []
    out = []
    f = mod.load(path)
    for name, span in type_blocks(f).items():
        gone = []
        for line in _block_lines(f, span):
            code = strip_comment(line).strip().split(None, 1)
            if len(code) == 2 and code[0].lower().startswith("skeleton") and "attachment" not in code[0].lower():
                gone += [x.strip() for x in code[1].split(",") if x.strip() and x.strip() not in known]
        if gone:
            out.append((name, sorted(set(gone))))
    return out


def bone_problems(mod, most=6):
    """Check's lines on Medieval II skeletons whose animations have another number of bones (animations.
    bone_mismatches): in battle the men move crookedly."""
    from .animations import bone_mismatches
    out = []
    for sk, n, counts, f in bone_mismatches(mod)[:most]:
        alls = sum(counts.values())
        out.append("skeleton %s has %d bones, but %d of its %d animations have another number (%s; e.g. %s) - in "
                   "battle its men move crookedly: the game lays an animation's bone turns on the skeleton's bones by "
                   "their numbers; give it animations made for %d bones in descr_skeleton.txt, or give its models "
                   "another skeleton" % (sk, n, alls - counts.get(n, 0), alls, ", ".join(
                       "%d with %d bones" % (c, b) for b, c in sorted(counts.items()) if b != n), f, n))
    return out


def weapons_texture_problems(mod):
    """[(model, [factions])] (Medieval II): a faction with a texture but no weapons / shields texture in a model that
    gives them - descr_model_battle.txt's 'texture_attachments' lines (vanilla: none missing of 690) and the
    battle_models.modeldb's own (vanilla: none of 701)."""
    text, db = weapons_texture_gaps(mod)
    return text + [(n, fs) for n, fs in db if n.lower() not in {t.lower() for t, _ in text}]


def weapons_texture_gaps(mod):
    """([(model, [factions])] of descr_model_battle.txt, the same of the battle_models.modeldb the mod reads)."""
    from .models import TEXT_FILE
    from .packs import _block_lines, _values, type_blocks
    text, db = [], []
    path = mod.find(TEXT_FILE)
    if path:
        f = mod.load(path)
        for name, span in type_blocks(f).items():
            lines = _block_lines(f, span)
            att = {v[0] for v in _values(lines, "texture_attachments") if len(v) > 1}
            if att:
                gone = sorted({v[0] for v in _values(lines, "texture") if len(v) > 1 and "/" not in v[0]} - att)
                if gone:
                    text.append((name, gone))
    try:
        from . import modeldb as MDB
        src, _ = MDB.find(mod)
        models = MDB.load(src).models if src else []
    except Exception:
        models = []
    for m in models:
        att = {r[0] for r in m.attach}
        gone = sorted({r[0] for r in m.textures} - att) if att else []
        if gone:
            db.append((m.name, gone))
    return text, db


def _modeldb_report(mod):
    """(fault, text) on Medieval II's battle_models.modeldb when the game reads it, or None."""
    from . import modeldb as MDB
    src, _ = MDB.find(mod)
    if not src or MDB.text_source(mod):
        return None
    try:
        db = MDB.load(src)
    except Exception as e:
        return True, "battle_models.modeldb cannot be read (%s) - a new faction or a unit pack cannot add its " \
                     "models' textures until it is put right" % e
    note = db.uncounted_note()
    if note:
        return False, "    note: " + note, db.problems()
    return False, "    battle_models.modeldb: %d models (%s)" % (len(db.models), mod.rel(src)), db.problems()


def building_condition_problems(mod):
    """[message]: export_descr_buildings.txt lines naming a hidden resource, a resource or a religion the mod does
    not have - the game stops at start ('Hidden resource condition, unrecognised hidden resource 'britain''; a
    tester's Barbarian Invasion units brought into plain Rome). One message per kind, with the first lines."""
    from .packs import known_conditions, _COND
    if not mod.file("edb"):
        return []
    known = known_conditions(mod)
    found = {}
    for n, line in enumerate(mod.load(mod.file("edb")).texts(), 1):
        body = line.split(";")[0]
        t = body.split()
        if not t or t[0] == "hidden_resources":
            continue
        if t[0] == "religious_belief" and len(t) > 1:
            rel = known["religion"]
            if rel is None or t[1].lower() not in rel:
                found.setdefault("religion", []).append("%s (line %d)" % (t[1], n))
            continue
        i = body.find("requires")
        if i < 0 or "(" in body[i:]:
            continue
        for m in _COND.finditer(body[i:]):
            have = known.get(m.group(2))
            if have is not None and m.group(3).lower() not in have:
                found.setdefault(m.group(2), []).append("%s (line %d)" % (m.group(3), n))
    words = {"hidden_resource": "hidden resource(s) the hidden_resources line does not list",
             "resource": "resource(s) descr_sm_resources.txt does not have",
             "religion": "religion(s) this game does not have (religious_belief)"}
    return ["export_descr_buildings.txt names %s - the game stops at start: %s" % (words[k], ", ".join(v[:5]) +
            (" and %d more" % (len(v) - 5) if len(v) > 5 else "")) for k, v in found.items()]


def building_tree_problems(mod):
    """[message] on the shape of export_descr_buildings.txt, each with its line: a chain named twice, a chain without
    levels, a level the 'levels' line names but no block holds, an 'upgrades' naming no level of its chain, a
    convert_to naming no chain (Medieval II) or no level of it, a 'building_present(_min_level)' naming no chain or
    no level of it - after 'not' too: the game looks every named chain / level up as it loads the file, negated or
    not, and refuses the whole file when one is missing (it stops at loading)."""
    import re
    if not mod.file("edb"):
        return []
    lines = mod.load(mod.file("edb")).texts()
    chains, at, blocks = {}, {}, []                # chain -> every level with a block (all its blocks); first line
    out = []
    upgrades, converts, presents = [], [], []       # (line, chain, name...)
    depth, cur, blk, in_up = 0, None, None, False
    for n, line in enumerate(lines, 1):
        code = strip_comment(line)
        t = tokens(code)
        if t[:1] == ["building"] and depth == 0 and len(t) > 1:
            cur = t[1]
            if cur in at:
                out.append("export_descr_buildings.txt line %d: the chain '%s' again (first at line %d) - the game "
                           "takes one of them" % (n, cur, at[cur]))
            chains.setdefault(cur, [])
            at.setdefault(cur, n)
            blk = {"name": cur, "at": n, "named": [], "declared": n, "levels": []}
            blocks.append(blk)
        elif cur is not None and t:
            if t[0] == "levels" and depth == 1:
                blk["named"], blk["declared"] = t[1:], n
            elif t[0] == "convert_to" and depth == 1 and len(t) > 1:
                converts.append((n, cur, t[1], None))
            elif depth == 2 and t[0] in blk["named"]:
                blk["levels"].append(t[0])
                chains[cur].append(t[0])
            elif depth == 3 and t[0] == "upgrades":
                in_up = True
            elif depth == 3 and t[0] == "convert_to" and len(t) > 1 and t[1].isdigit():
                converts.append((n, cur, None, int(t[1])))
            elif depth == 4 and in_up:
                # 'fleet_arsenal requires factions { roman, } and hidden_resource river' (HLR): the level, then
                # its conditions - only the words before 'requires' are levels
                words = [w for w in t if w not in ("{", "}")]
                if "requires" in words:
                    words = words[:words.index("requires")]
                upgrades.extend((n, cur, w) for w in words)
        # level names may hold '+' / '-' (HLR's granary: grain+1 .. grain+4)
        # 'not building_present X' too: the game looks X up whether the condition is negated or not
        for m in re.finditer(r"\bbuilding_present_min_level\s+([\w+\-]+)\s+([\w+\-]+)|\bbuilding_present\s+([\w+\-]+)",
                             code):
            presents.append((n, m.group(1) or m.group(3), m.group(2)))
        depth += code.count("{") - code.count("}")
        if depth < 3:
            in_up = False
        if depth <= 0:
            depth, cur = 0, (cur if code.count("}") == 0 else None)
    for b in blocks:
        if not b["named"] and not b["levels"]:
            out.append("export_descr_buildings.txt line %d: the chain '%s' has no levels" % (b["at"], b["name"]))
        for lv in b["named"]:
            if lv not in b["levels"]:
                out.append("export_descr_buildings.txt line %d: '%s' names the level '%s', which has no block of its "
                           "own" % (b["declared"], b["name"], lv))
    for n, c, w in upgrades:
        if w not in chains.get(c, ()):
            out.append("export_descr_buildings.txt line %d: '%s' upgrades to '%s', which is not one of its levels"
                       % (n, c, w))
    targets = {}
    for n, c, chain, idx in converts:               # the chain's convert_to, then its levels' indexes
        if chain is not None:
            targets[c] = chain
            if chain not in chains:
                out.append("export_descr_buildings.txt line %d: '%s' converts to the chain '%s', which does not exist"
                           % (n, c, chain))
        elif c in targets and targets[c] in chains and not 0 <= idx < len(chains[targets[c]]):
            out.append("export_descr_buildings.txt line %d: a level of '%s' converts to level %d of '%s', which has %d"
                       % (n, c, idx, targets[c], len(chains[targets[c]])))
    for n, c, lv in presents:
        if c not in chains:
            out.append("export_descr_buildings.txt line %d: a requirement names the building '%s', which does not "
                       "exist - the game stops at loading ('unrecognised building name'), with 'not' before it too; "
                       "take the condition out or name a building that exists" % (n, c))
        elif lv and lv not in chains[c]:
            out.append("export_descr_buildings.txt line %d: a requirement names the level '%s' of '%s', which it does "
                       "not have - the game stops at loading ('unrecognised building level'), with 'not' before it "
                       "too; take the condition out or name a level it has" % (n, lv, c))
    return out


def hidden_resources(mod):
    """The names on export_descr_buildings.txt's hidden_resources line."""
    for line in mod.load(mod.file("edb")).texts():
        t = tokens(line.split(";")[0])
        if t[:1] == ["hidden_resources"]:
            return t[1:]
    return []


def engine_limits(mod, campaign, regions, units, blds, img):
    """[(message, fault)] - the counts against the game's limits: factions against the engine's own
    max_factions (limits.faction_limit), the rest against the original exe's hard limits
    (limits.HARD_LIMITS). Over a limit is a fault on the original exe; with REX / M2EX beside the data only what
    the engine keeps is said: officers 3 (REX 9), rebel unit types 20, stacks 20
    / 40 - the rest grows."""
    from .limits import HARD_LIMITS, LIMIT_WORDS, faction_limit, game_kind, officers_kept
    kind = game_kind(mod)
    hard = HARD_LIMITS.get(kind, {})
    lim = faction_limit(mod)
    engine = lim.get("engine")
    counts = {"regions": len(regions) + 1, "map_size": max(img.width, img.height), "units": len(units),
              "chains": len(blds), "levels": max((len(b.levels) for b in blds), default=0),
              "hidden_resources": len(hidden_resources(mod))}
    exe = "Rome" if kind == "rome" else "Medieval II"
    if engine:                  # REX / M2EX: what the engine lifts grows; what it keeps is said
        out = [("LIMITS with %s beside the game: regions, map size, units, religions, building "
                "chains, levels, hidden resources - no limit; max_factions follows the factions on every Apply. "
                "Kept: %d officers per unit and 20 unit types per rebel type (the rest ignored, a log line), "
                "stacks of 20 (40 with the Army Size option)" % (engine[:-4], officers_kept(mod)), False)]
        big = big_stacks(mod, campaign)
        if big:
            how = ("Options > Game Settings > Army Size = 40 units, before a NEW campaign" if kind != "rome" else
                   "'ARMY SIZE = 40 UNITS' - not yet seen working in Rome (with REX): a game test kept 20 even with "
                   "ARMY_MODE:3 in preferences\\preferences.txt")
            out.append(("%d stack(s) hold more than 20 units (the most: %d) - the game keeps them only with %s; with "
                        "20 the units past 20 are left out (a line in the log, no crash)" % (len(big), max(big), how),
                        False))
        from .gamefix import engine_files_words
        words = engine_files_words(mod)
        if words:                               # a problem line, so Check mod files gives it its button
            out.append((words, True))
        return out
    out = [("LIMITS (the original %s exe: no REX / M2EX found beside the game)" % exe, False)]
    nfac = len(mod.factions())
    out.append(("    %-46s %5d of %d (%s)" % ("factions (slave included)", nfac, lim["max"],
                                             ("max_factions in %s" % os.path.basename(lim["file"])) if lim.get("written")
                                             else ("%s's default" % engine[:-4]) if engine else "the original exe"),
                False))
    if nfac > lim["max"]:
        out.append(("%d factions, the game takes %d - it closes at the start (\"Too many factions described\")"
                    % (nfac, lim["max"]), True))
    for key, most in hard.items():                  # the original exe only (an engine returned above)
        n = counts.get(key)
        over = n is not None and n > most
        out.append(("    %-46s %5s of %d%s" % (LIMIT_WORDS[key], n, most, "  <- OVER" if over else ""), False))
        if over:
            out.append(("%s: %d, the original game stops at %d - it may crash or refuse to load"
                        % (LIMIT_WORDS[key], n, most), True))
    return out


def big_stacks(mod, campaign):
    """[units] of every stack (an army's, a garrison's) in descr_strat.txt with more than 20 unit lines - REX / M2EX
    hold 40 with their 'ARMY SIZE = 40 UNITS' option (start.army_cap)."""
    try:
        f = mod.load(mod.campaign_file(campaign, "descr_strat.txt"))
    except Exception:
        return []
    out, run = [], 0
    for line in f.texts() + ["end"]:
        t = tokens(strip_comment(line))
        if t[:1] == ["unit"]:
            run += 1
        elif t:                                         # blank and comment lines stay inside the stack
            if run > 20:
                out.append(run)
            run = 0
    return out


def win_condition_problems(mod, campaign, regions, factions):
    """Regions and factions descr_win_conditions.txt names that do not exist (the game crashes when
    that faction is played - TWC "Crashes and how to fix them")."""
    p = mod.campaign_file(campaign, "descr_win_conditions.txt")
    if not p:
        return []
    out, known = [], set(factions)
    from .packs import game_kind
    m2 = game_kind(mod) == "medieval2"
    for i, line in enumerate(mod.load(p).texts()):
        t = tokens(line.split(";")[0])
        if t[:1] == ["short_campaign"]:
            t = t[1:]
            if m2 and t[:1] != ["hold_regions"]:
                out.append("descr_win_conditions.txt line %d: 'short_campaign %s' - Medieval II wants hold_regions "
                           "right after short_campaign (even an empty list) and reads no further: every faction after "
                           "it has no victory conditions; Load offers to put it right" % (i + 1, " ".join(t)))
        if t[:1] == ["hold_regions"]:
            for r in t[1:]:
                if r not in regions:
                    out.append("descr_win_conditions.txt line %d: region '%s' does not exist - the game crashes "
                               "when that faction is played" % (i + 1, r))
        elif t[:1] == ["outlive"]:                       # Medieval II: outlive <factions>
            for fac in t[1:]:
                if fac not in known:
                    out.append("descr_win_conditions.txt line %d: faction '%s' does not exist" % (i + 1, fac))
    if not m2:
        from .strat import Strat
        from .wincond import rome_stop
        sp = mod.campaign_file(campaign, "descr_strat.txt")
        # the game knows a name only for a faction of descr_sm_factions.txt that this campaign has
        here = {fb.name for fb in Strat(mod.load(sp)).factions} & known if sp else known
        stop = rome_stop(mod.load(p).texts(), here)
        if stop:
            out.append("descr_win_conditions.txt line %d: %s - the game stops reading the file there and every faction "
                       "after it has no victory conditions ('No win condition has been set for this campaign'); the "
                       "faction's Victory conditions, changed and applied, are written so the game reads them"
                       % (stop[0] + 1, stop[1]))
    return out


def custom_battle_availability(mod):
    """{faction: True / False} - descr_sm_factions.txt's custom_battle_availability (yes when the line is missing)."""
    p = _data_file(mod, "descr_sm_factions.txt")
    out, cur = {}, None
    if not p:
        return out
    for l in mod.load(p).texts():
        t = tokens(strip_comment(l).replace(",", " "))
        if t[:1] == ["faction"] and len(t) > 1:
            cur = t[1]
            out[cur] = True
        elif cur and t[:1] == ["custom_battle_availability"] and len(t) > 1:
            out[cur] = t[1].lower() != "no"
    return out


def custom_battle_problems(mod, units):
    """A faction open to custom / quick battles with no land unit it may field there (none in its ownership, by name,
    culture or 'all' - a unit with no ownership line is everyone's, the games' 'using all' - without no_custom): a quick battle that picks it makes an army of nothing and the game stops
    (a Discord player's REX log: 'there are no units in this army', then the general's unit)."""
    out = []
    cultures = dict(mod.factions())
    for fac, open_ in custom_battle_availability(mod).items():
        if not open_ or fac == "slave":
            continue
        owners = {fac, "all", cultures.get(fac) or fac}
        if not any((not u.ownership or owners & set(u.ownership)) and u.category not in ("ship", "non_combatant") and
                   "no_custom" not in u.attributes for u in units):
            out.append("%s has no unit for custom / quick battles (none in its ownership without no_custom) - a quick "
                       "battle that picks it stops the game; give it a unit (Units: ownership, take no_custom out) or "
                       "set 'custom_battle_availability no' in descr_sm_factions.txt" % fac)
    return out


def misplaced_attribute_words(mod):
    """Units whose stat_mental / stat_ground carry an engine word (steadfast, expendable, desert_raider ...) where REX's
    EDU header puts it: there it does nothing - the engine reads it only on 'attributes' (a game test, Rome with REX).
    One line a unit."""
    from .unitattrs import misplaced
    p = _data_file(mod, "export_descr_unit.txt")
    if not p:
        return []
    out, cur = [], None
    for i, l in enumerate(mod.load(p).texts()):
        code = strip_comment(l).strip()
        key, value = (code.split(None, 1) + ["", ""])[:2]
        if key == "type":
            cur = value.strip()
        elif cur and key in ("stat_mental", "stat_ground"):
            gone = misplaced(key, value.strip())
            if gone:
                out.append("export_descr_unit.txt line %d: %s's %s holds %s - it does nothing there, the engine "
                           "reads it only on 'attributes' (move it there in Units)" % (i + 1, cur, key, ", ".join(gone)))
    return out


def rebel_problems(mod, units):
    """Medieval II: rebel types listing units the slave faction may not own - the game crashes (TWC
    "Crashes and how to fix them"). Vanilla RTW has five such units and runs, so Rome is not checked."""
    from .limits import game_kind
    if game_kind(mod) != "medieval2":
        return []
    p = _data_file(mod, "descr_rebel_factions.txt")
    if not p:
        return []
    from .masstown import rebel_types
    owners = {u.type: set(u.ownership) for u in units}
    out = []
    for cur, names in rebel_types(mod).items():
        for u in names:
            if u not in owners:
                out.append("descr_rebel_factions.txt, %s: unit '%s' is not in export_descr_unit.txt" % (cur, u))
            elif owners[u] and "slave" not in owners[u]:      # no ownership line = every faction's
                out.append("descr_rebel_factions.txt, %s: unit '%s' has no 'slave' in its ownership - the game "
                           "crashes when these rebels appear" % (cur, u))
    return out


def region_rebel_problems(mod, regions):
    """A region whose rebels (descr_regions.txt, its third line) are no rebel_type of descr_rebel_factions.txt: the
    game stops after the campaign loads ('couldn't find rebel type ... in rebel database' - a tester's Medieval II,
    #343). Both games."""
    from .masstown import rebel_types
    if not mod.find("descr_rebel_factions.txt"):
        return []
    known = set(rebel_types(mod))
    return ["descr_regions.txt, %s: its rebels '%s' are no rebel type of descr_rebel_factions.txt - the game stops "
            "after the campaign loads; pick one in the region's window (Maps, right click > Edit region)" % (r, v["rebels"])
            for r, v in sorted(regions.items()) if v.get("rebels") and v["rebels"] not in known]


def region_label_problems(mod, campaign, regions, most=8):
    """[(town?, message)]: a region or town of descr_regions.txt with no {key} in the campaign's region and town names
    table (strtables.region_label_keys - letter for letter, as the game finds it). The game
    logs 'Couldn't find region / settlement name ... in stringtable'; a town left with no name stops the campaign's
    loading ('Trying to create a settlement with no name' - the tester: Medieval II back to the menu
    after a rename took Venice). Both games."""
    from .strtables import region_label_keys
    paths, keys = region_label_keys(mod, campaign)
    if keys is None:
        return []
    where = os.path.basename(paths[0])
    low = {k.lower(): k for k in keys}
    out = []
    for r, v in regions.items():
        for town, name in ((False, r), (True, v.get("settlement") or "")):
            if not name or name in keys:
                continue
            other = low.get(name.lower())
            but = " (only {%s} - the game finds the key letter for letter)" % other if other else ""
            if town:
                out.append((True, "descr_regions.txt, %s: its town '%s' has no {%s} in %s%s - the game stops at the "
                                  "start of the campaign ('Couldn't find settlement name', then 'Trying to create a "
                                  "settlement with no name') and goes back to its menu; give the town its name (Maps, "
                                  "right click > Edit region)" % (r, name, name, where, but)))
            else:
                out.append((False, "descr_regions.txt: region '%s' has no {%s} in %s%s ('Couldn't find region name "
                                   "in stringtable')" % (r, r, where, but)))
    towns = [m for m in out if m[0]]
    names = [m for m in out if not m[0]]
    return towns[:most] + names[:most]


def town_ring_problems(mod, campaign):
    """mapedit.ring_problems over the whole map: [(serious, message)]."""
    from .mapedit import owner_of, ports, ring_problems
    towns = mod.city_tiles(campaign)
    return ring_problems(mod, campaign, owner_of(mod, campaign), towns, ports(mod, campaign))


def port_sea_problems(mod, campaign):
    """Ports with no sea on any of their four sides (a report, Medieval II with M2EX: two ports dragged, then their
    land painted round them - 'Port at region 8 ... has no sea-adjacent dock - rejecting port', and the campaign
    crashed as it started). Every port of both games' own campaigns and HLR's 314 touch the sea by a side."""
    from .mapedit import ports
    out = []
    for r, xy in sorted(ports(mod, campaign).items()):
        if xy and not any(mod.is_sea(campaign, (xy[0] + dx, xy[1] + dy)) for dx, dy in ((1, 0), (-1, 0), (0, 1),
                                                                                        (0, -1))):
            out.append("the port of %s at %d, %d touches no sea on its four sides - the game rejects it ('has no "
                       "sea-adjacent dock') and the town's harbour stands without a port (a crash seen at the "
                       "campaign's start); drag the port onto the coast on the Map" % (r, xy[0], xy[1]))
    return out


def town_tile_problems(mod, campaign):
    """Towns on a tile the game puts no town on (mountains, dense forest, a river, ford or cliff - its
    is_settlement_placement_on_a_valid_tile): it skips the region ('invalid tile ... skipping region'), the land has
    no town and no owner, and Medieval II with M2EX crashed as the campaign started, in the AI's look at the
    neighbours (a report, two new regions' towns on mountains). The vanilla maps and HLR: none."""
    out = []
    for r, xy in sorted(mod.city_tiles(campaign).items()):
        why = mod.land_problem(campaign, tuple(xy))
        if why:
            out.append("the town of %s at %d, %d stands on %s - the game puts no town there and leaves %s empty, with "
                       "no owner (Medieval II crashes as the campaign starts); drag the town (Map) to flat open land"
                       % (r, xy[0], xy[1], "a river, ford or cliff" if why.startswith("a river") else why, r))
    # a region descr_strat.txt has no town for: the game puts its rebel village on the town tile only when no army or
    # agent of a faction stands there (PLACEMENT_BLOCKED by
    # an enemy of the rebels) - else it skips the region the same way (a report: Korosten and Rivne skipped,
    # the crash came once galitzia was given the towns next to them)
    from .strat import Strat
    p = mod.campaign_file(campaign, "descr_strat.txt")
    s = Strat(mod.load(p)) if p else None
    if s is not None:
        owned = set(s.owners())
        standing = {}
        for fb in s.factions:
            if fb.name == "slave":
                continue
            for c in fb.characters:
                if c.xy:
                    standing.setdefault(tuple(c.xy), "%s (%s)" % (c.name, fb.name))
        for r, xy in sorted(mod.city_tiles(campaign).items()):
            who = standing.get(tuple(xy)) if r not in owned else None
            if who:
                out.append("%s has no town in descr_strat.txt, and %s stands on its town tile %d, %d - the game puts "
                           "no rebel village there and leaves %s empty, with no owner (Medieval II crashes as the "
                           "campaign starts when a faction's town is next to it); move the character off it (Map)"
                           % (r, who, xy[0], xy[1], r))
    return out


def unknown_colours(mod, campaign):
    """[(colour, land tiles, [(x, y) up to 3], nearest region or None)] of map_regions.tga colours no region of
    descr_regions.txt has, on tiles map_heights.tga makes land - the engine stops
    the campaign's load there: 'cannot find this pixel colour(r,g,b) in the region_db'
    (a modder's report: the colour is on map_regions, yet the game does not find it). Its correct_region_map first gives a pixel
    whose sea / land disagrees with the heights its nearest fitting colour, so only land pixels count; black (town),
    white (port) and the sea's 41 140 / 141 are never a region's. nearest: a region whose colour is within 2 on every
    channel (a soft brush edge, a picture saved with smoothing). [] without numpy or a heights map of the size."""
    try:
        import numpy as np
    except ImportError:
        return []
    img = mod.region_map(campaign)
    heights = mod._optional_map(campaign, "map_heights.tga")
    w, h = img.width, img.height
    if not heights or (heights.width, heights.height) != (2 * w + 1, 2 * h + 1):
        return []
    px = np.frombuffer(bytes(img.raw), np.uint8).reshape(h, w, 3).astype(np.int32)
    hp = np.frombuffer(bytes(heights.raw), np.uint8).reshape(2 * h + 1, 2 * w + 1, 3)[1::2, 1::2]
    land = ~((hp[..., 0] == 0) & (hp[..., 1] == 0) & (hp[..., 2] > 0))       # the game's rule (land_by_heights)
    code = (px[..., 0] << 16) | (px[..., 1] << 8) | px[..., 2]
    regions = {tuple(v["colour"]): k for k, v in mod.regions(campaign).items() if v.get("colour")}
    known = [(c[0] << 16) | (c[1] << 8) | c[2] for c in list(regions) + [(0, 0, 0), (255, 255, 255)]]
    sea = (px[..., 0] == 41) & ((px[..., 1] == 140) | (px[..., 1] == 141))
    bad = land & ~sea & ~np.isin(code, known)
    out = []
    for c in np.unique(code[bad]):
        ys, xs = np.nonzero(bad & (code == c))
        col = (int(c) >> 16, (int(c) >> 8) & 255, int(c) & 255)
        near = next((r for rc, r in sorted(regions.items()) if max(abs(a - b) for a, b in zip(rc, col)) <= 2), None)
        out.append((col, len(xs), [(int(x), int(y)) for x, y in zip(xs[:3], ys[:3])], near))
    return sorted(out, key=lambda t: -t[1])


def unknown_colour_problems(mod, campaign, most=8):
    """unknown_colours in words for Check."""
    got = unknown_colours(mod, campaign)
    out = []
    for col, n, at, near in got[:most]:
        out.append("map_regions.tga: colour %d %d %d on %d land tile(s) (at %s) is no region's in descr_regions.txt "
                   "- the game stops loading the campaign ('cannot find this pixel colour ... in the region_db')%s"
                   % (col + (n, "; ".join("%d, %d" % t for t in at),
                             "; nearly %s's colour (a soft brush edge or a picture saved smoothed): paint those tiles "
                             "%s on the Map (Edit regions)" % (near, near) if near else
                             "; paint those tiles to a region on the Map (Edit regions), or give a region that colour")))
    if len(got) > most:
        out.append("map_regions.tga: %d more colour(s) no region has" % (len(got) - most))
    return out


def port_tile_notes(mod, campaign):
    """Ports on a tile the game's own map editor refuses a port on (mountains, dense forest, a river, ford or cliff -
    STRATEGY_MAP::is_port_placement_on_a_valid_tile). The campaign's load does not refuse it (that check is left
    out there), so a note; no vanilla map or HLR has one."""
    from .mapedit import ports
    out = []
    for r, xy in sorted(ports(mod, campaign).items()):
        why = mod.land_problem(campaign, tuple(xy))
        if why:
            out.append("the port of %s at %d, %d stands on %s - the game's own map editor puts no port there; "
                       "better on open coast (drag it on the Map)" % (r, xy[0], xy[1], why.replace(" runs there", "")))
    return out


def double_port_problems(mod, campaign):
    """Regions the game gives two port pixels (the first land next to a port, looking down, right, up, left -
    mapedit.port_land): 'we already have a port position in this region', and the other region has no port."""
    from .mapedit import PORT_LOOK_WORDS, double_ports
    return ["%s gets %d ports from the game (at %s): it gives a port to the first land next to it, looking %s - "
            "one of them is meant for a neighbour; drag it (Map) so that the neighbour's land is the first one"
            % (r, len(xs), "; ".join("%d, %d" % xy for xy in xs), PORT_LOOK_WORDS)
            for r, xs in sorted(double_ports(mod, campaign).items())]


def slaves_problems(mod, regions):
    """Rome: a region without the 'slaves' resource while the mod's other regions have it (every vanilla
    region does; HLR uses none - the mod's own rule counts)."""
    from .limits import game_kind
    if game_kind(mod) != "rome" or not regions:
        return []
    def res(v):
        return [x.strip() for x in str(v.get("resources") or "").split(",")]
    without = [r for r, v in regions.items() if "slaves" not in res(v)]
    if not without or len(without) * 2 > len(regions):
        return []
    return ["%d region(s) lack the 'slaves' resource the mod's other regions have: %s" % (
        len(without), ", ".join(sorted(without)[:6]))]


def _data_file(mod, name):
    return mod.find(name)


def rehearse(data, campaign, step=None, workers=None):
    """For every faction: an edit (take the nearest rebel town with a garrison,
    add an army, a spy and a fleet) and a new faction cloned from it - all in
    memory - then the file checks. [(faction, what went wrong)]. The factions are rehearsed side by side on the
    computer's cores (workers: how many processes, None for one per core); the result is the same as one after
    another."""
    from .cores import run_all
    from .moddata import ModData
    base = ModData(data)
    s0 = Strat(base.load(base.campaign_file(campaign, "descr_strat.txt")))
    owners, tiles = s0.owners(), base.city_tiles(campaign)
    rebels = [r for r, o in owners.items() if o == "slave" and tiles.get(r)]
    armies0 = {c.xy for fb in s0.factions for c in fb.characters if c.xy and _has_army(s0.lines[c.start:c.end])}
    facs = [fb.name for fb in s0.factions if fb.name != "slave"]

    def said(i):
        if step:
            step("rehearsing %s (%d/%d)..." % (facs[i], i + 1, len(facs)))
    got = run_all(_rehearse_one, [(data, campaign, fac, rebels, tiles, armies0) for fac in facs], workers, said)
    return [x for one in got for x in one]


def _rehearse_one(data, campaign, fac, rebels, tiles, armies0):
    """rehearse's work for one faction: its [(faction, what went wrong)] (run in a process of its own)."""
    from .build import build
    from .edit import edit, read_faction
    from .moddata import ModData
    from .units import faction_units
    fails = []
    try:
        mod = ModData(data)
        now = read_faction(mod, campaign, fac)
        if not now["regions"]:
            return fails
        cap = tiles.get(now["regions"][0])
        units = [u.type for u in faction_units(mod, fac)][:3]
        ships = [u.type for u in faction_units(mod, fac, ships=True, mercs=True)][:2]
        from .strat import faction_names
        from .strat import first_names
        pool_names = first_names(mod.name_pool(fac), "general") or ["X"]
        used_names = set(faction_names(Strat(mod.load(mod.campaign_file(campaign, "descr_strat.txt"))), fac))
        free = [n for n in pool_names if n not in used_names] or pool_names
        first = free[0]
        spare = (free[1:] + free)[:2]           # the rehearsal's spy and fleet: names of their own
        take = sorted(rebels, key=lambda r: abs(tiles[r][0] - cap[0]) + abs(tiles[r][1] - cap[1]))[:1] if cap else []
        land = sea = None
        if cap:
            for d in range(2, 12):
                for dx in range(-d, d + 1):
                    for dy in (-d, d):
                        xy = (cap[0] + dx, cap[1] + dy)
                        if land is None and not mod.tile_problem(campaign, xy, "general", True,
                                                                 armies0 | set(tiles.values())):
                            land = xy
                        if sea is None and ships and not mod.tile_problem(campaign, xy, "admiral", True, set()):
                            sea = xy
                if land and (sea or not ships):
                    break
        chars = []
        if land and units:
            chars.append({"kind": "army", "name": first, "age": 30, "units": units, "xy": land})
        if cap:
            chars.append({"kind": "spy", "name": spare[0], "age": 25, "units": [], "xy": cap})
        if sea:
            chars.append({"kind": "fleet", "name": spare[1], "age": 30, "units": ships, "xy": sea})
        plan = edit(mod, campaign, fac, {"take": take, "garrisons": {r: units[:2] for r in take if units},
                                         "characters": chars})
        _file_checks(plan, mod, campaign, fac, "edit", fails)
        mod = ModData(data)
        plan = build(mod, campaign, fac, "zzcheck", {
            "display_name": "Check", "short_name": "Check", "adjective": "Check", "copy_art": False,
            "raise_faction_limit": True,                  # in memory only: a full campaign still rehearses
            "start": {"regions": now["regions"][:1] + take, "leader": {"name": first}}})
        _file_checks(plan, mod, campaign, fac, "new faction", fails)
    except ValueError as e:
        fails.append((fac, "refused: %s" % e))
    except Exception as e:
        fails.append((fac, "%s: %s | %s" % (type(e).__name__, e, traceback.format_exc().splitlines()[-2].strip())))
    return fails


def _file_checks(plan, mod, campaign, fac, what, fails):
    s = Strat(plan.files[mod.campaign_file(campaign, "descr_strat.txt")])
    from .limits import game_kind
    msgs = ["internal: character after the family tree of %s" % n
            for n in characters_after_tree(s, game_kind(mod) == "medieval2")]
    seen = set()
    for fb in s.factions:
        for st in fb.settlements:
            if st.region in seen:
                msgs.append("internal: two settlement blocks for %s" % st.region)
            seen.add(st.region)
    depth = sum(l.count("{") - l.count("}") for l in s.lines)
    if depth:
        msgs.append("internal: braces do not balance (%+d)" % depth)
    for m in msgs:
        fails.append((fac, "%s: %s" % (what, m)))


def mod_summary(mod, campaign=None):
    """A short picture of the mod for the log (so every report shows what the mod is - a tester's idea): the game
    and engine, its campaigns, factions and cultures, regions and who holds the towns, how many units and building
    chains, the map's size, and which of its files are its own (the rest the game's). No game files, just counts and
    names; never raises (a part that cannot be read says so)."""
    import collections
    out = []

    def part(title, fn):
        try:
            out.append("    %-11s %s" % (title, fn()))
        except Exception as e:
            out.append("    %-11s (not read: %s)" % (title, e))
    from .limits import engine_of, game_kind
    out.append("Mod at a glance: %s" % mod.data)
    part("game", lambda: "%s, engine %s" % (game_kind(mod), engine_of(mod) or "none (the original exe)"))
    camps = mod.campaigns()
    campaign = campaign or ("imperial_campaign" if "imperial_campaign" in camps else (camps[0] if camps else None))
    part("campaigns", lambda: ", ".join(camps) or "none")
    facs = mod.factions()
    part("factions", lambda: "%d: %s" % (len(facs), ", ".join(n for n, _ in facs)))
    part("cultures", lambda: ", ".join(sorted({c for _, c in facs if c})))
    if campaign:
        def towns():
            s = Strat(mod.load(mod.campaign_file(campaign, "descr_strat.txt")))
            held = collections.Counter(s.owners().values())
            return "%d regions; towns held: %s" % (len(mod.regions(campaign)), ", ".join(
                "%s %d" % (k, v) for k, v in held.most_common()))
        part("regions", towns)
        part("map", lambda: "%d x %d tiles" % (mod.region_map(campaign).width, mod.region_map(campaign).height))
    def count(key, word):
        p = mod.file(key)
        if not p:
            return "none"
        n = sum(1 for l in mod.load(p).texts() if l.split()[:1] == [word])
        own = os.path.normcase(os.path.abspath(p)).startswith(os.path.normcase(os.path.abspath(mod.data)))
        return "%d (%s)" % (n, "its own file" if own else "the game's file")
    part("units", lambda: count("edu", "type"))
    part("buildings", lambda: count("edb", "building"))
    def own_files():
        tops = collections.Counter()
        for dp, dn, fs in os.walk(mod.data):
            dn[:] = [d for d in dn if not d.startswith("CampaignEditor_")]
            rel = os.path.relpath(dp, mod.data).replace("\\", "/")
            tops[rel.split("/")[0] if rel != "." else "(data root)"] += len(fs)
        return "%d: %s" % (sum(tops.values()), ", ".join("%s %d" % kv for kv in tops.most_common(12)))
    part("own files", own_files)
    return "\n".join(out)


def faction_block_problems(s):
    """[message] for a faction offered to play (playable / unlockable list of descr_strat.txt, s a Strat) that has
    no faction block in the file: the start screen offers it and the game crashes as the campaign opens for it."""
    from .strat import playable_without_block
    return ["%s: in the playable (or unlockable) list at the top of descr_strat.txt, but the file has no block for "
            "it - the start screen offers it and the game crashes as the campaign opens for it; give it a block "
            "with a town (Edit faction) or take it out of the list" % n for n in playable_without_block(s)]


def _table_where(mod, name):
    """The string table the game reads for name, in words: the mod's path of the .txt, else the .strings.bin's."""
    p = mod.text_file(name)
    return mod.rel(p) if p else "text/%s(.strings.bin)" % name


PREBATTLE = "export_descr_sounds_prebattle.txt"


def sound_faction_problems(mod, campaign, names):
    """A faction the sound files name that descr_sm_factions.txt does not have (a faction renamed, taken out, or
    the files of another mod), Medieval II. M2EX logs 'Unknown faction 'timurids'' and skips the name
    (descr_sounds_accents, descr_sounds_music_types: the engine's sound_db); at 'Wrong faction type'
    (export_descr_sounds_prebattle's 'relationship <how> <faction>' lines: sample_banks) it reads neither the rest of
    that file nor the sound files descr_sounds.txt includes after it. The campaign's own copy of the music file counts
    as well as base's."""
    from .limits import game_kind
    if game_kind(mod) != "medieval2":
        return []
    known = set(names) | {c for _, c in mod.factions() if c}
    files = [mod.find("descr_sounds_accents.txt"), mod.find("world/maps/base/descr_sounds_music_types.txt"),
             mod.find(PREBATTLE)]
    try:
        own = mod.campaign_file(campaign, "descr_sounds_music_types.txt")
    except Exception:
        own = None
    if own and own not in files:
        files.append(own)
    out = []
    for p in [x for x in files if x]:
        try:
            f = mod.load(p)
        except Exception:
            continue
        gone = []
        for i in range(len(f.raw)):
            w = strip_comment(f.text(i)).replace(",", " ").split()
            if w[:1] == ["factions"]:
                said = w[1:]
            elif w[:1] == ["relationship"] and len(w) >= 3:
                said = w[2:3]
            else:
                continue
            for n in said:
                if n not in known and n != "all" and (i + 1, n) not in gone:
                    gone.append((i + 1, n))
        if gone:
            out.append("%s names %d faction(s) the mod does not have (%s)" % (
                mod.rel(p), len(gone), ", ".join("%s line %d" % (n, ln) for ln, n in gone[:6])))
    return out


def faction_name_key_problems(mod):
    """Medieval II: [message] for the factions of descr_sm_factions.txt whose {FACTION} name line the expanded.txt
    the game reads (.txt, else .strings.bin) lacks - the campaign screen shows that line as the faction symbol's
    tooltip with no check and crashes the moment the pointer is on the symbol. [] in Rome or with no table."""
    from .limits import game_kind
    from .strtables import strings
    if game_kind(mod) != "medieval2":
        return []
    have = strings(mod, "expanded.txt")
    if not have:
        return []
    lacking = [n for n, _ in mod.factions() if n.upper() not in have]
    if not lacking:
        return []
    keys = ["{%s}" % n.upper() for n in lacking]
    return ["%s has no name line for %s (%s) - the game crashes on the campaign screen the moment the pointer is "
            "on that faction's symbol; add a line such as %s My Faction to it"
            % (_table_where(mod, "expanded.txt"), ", ".join(lacking), ", ".join(keys), keys[0])]


BUILDING_KEYS = ("generic_repair", "generic_repair_desc", "generic_dismantle", "generic_dismantle_desc")
BUILDING_KEYS_M2EX = ("generic_convert", "generic_convert_desc", "generic_downgrade", "generic_downgrade_desc",
                      "generic_sidegrade", "generic_sidegrade_desc")


def export_buildings_key_problems(mod, engine):
    """Medieval II: [message] for the fixed keys the game reads from export_buildings.txt (the table it reads: .txt,
    else .strings.bin) that the table lacks - the game closes while it loads ('Expected localised string ...').
    M2EX reads six more (convert, downgrade, sidegrade and their descriptions). [] in Rome or with no table."""
    from .limits import game_kind
    from .strtables import strings
    if game_kind(mod) != "medieval2":
        return []
    have = strings(mod, "export_buildings.txt")
    if not have:
        return []
    m2ex = engine == "M2EX.exe"
    lack = [k for k in BUILDING_KEYS + (BUILDING_KEYS_M2EX if m2ex else ()) if k.upper() not in have]
    if not lack:
        return []
    return ["%s lacks {%s} - the game closes while it loads ('Expected localised string %s'); add %s (the game's "
            "own %s has them)" % (_table_where(mod, "export_buildings.txt"), "}, {".join(lack), lack[0],
                                  "that line" if len(lack) == 1 else "those %d lines" % len(lack),
                                  "M2EX export_buildings.txt" if m2ex else "file")]


def no_ownership_words(no_owner, engine):
    """(fault, words) for the units with no ownership line, or None. Every game logs 'Ownership missing from unit
    type ... using all.'; REX / M2EX then fail the whole unit file and the game does not start (their unit
    readers), so it is a fault there; the original exes' next step is not known - a note."""
    if not no_owner:
        return None
    if engine:
        return True, ("export_descr_unit.txt: %d unit(s) without an ownership line, e.g. %s - %s stops loading the "
                      "units ('Ownership missing from unit type ... using all' and then the game does not start); "
                      "give each an 'ownership' line" % (len(no_owner), ", ".join(no_owner[:3]), engine[:-4]))
    return False, ("    note: %d unit(s) without an ownership line (the game gives them to every faction: 'Ownership "
                   "missing ... using all'; REX / M2EX stop loading there - give each an 'ownership' line), e.g. %s"
                   % (len(no_owner), ", ".join(no_owner[:3])))


def river_square_words(squares, kind):
    """(fault, words) for the 2 x 2 blocks of river tiles [('square', x, y)]: Medieval II stops building the map
    ('WORLD_MAP river crossroads are forbidden' - its river check, world_map.cpp), Rome has that check switched off
    - a note there."""
    if kind == "medieval2":
        return True, ("map_features.tga: %d block(s) of 2 x 2 river tiles (first at %d, %d) - Medieval II stops "
                      "building the map ('WORLD_MAP river crossroads are forbidden'); make the river one tile wide "
                      "there (Terrain editor, Rivers)" % (len(squares), squares[0][1], squares[0][2]))
    return False, ("    note: map_features.tga: %d block(s) of 2 x 2 river tiles (first at %d, %d) - modders' guides "
                   "say the game cannot take them; vanilla has none" % (len(squares), squares[0][1], squares[0][2]))


def river_problems(mod, campaign):
    """(broken pieces [(x, y, n)], shapes [('square' | 'loop' | 'ring', x, y...)]) of the campaign's map_features.tga
    (terrain.river_warnings / river_shapes, the Terrain editor's own), or None without the picture. Vanilla Rome,
    BI and Medieval II: none of either; HLR: 6 loops and it runs."""
    from .tga import read_tga
    from . import terrain as T
    p = mod.campaign_file(campaign, "map_features.tga")
    if not p or not os.path.exists(p):
        return None
    f = read_tga(p)
    feats = {(x, y): f.get(x, y) for y in range(f.height) for x in range(f.width) if f.get(x, y) != (0, 0, 0)}
    return (T.river_warnings(feats, f.width, f.height, lambda x, y: mod.is_sea(campaign, (x, y))),
            T.river_shapes(feats))
