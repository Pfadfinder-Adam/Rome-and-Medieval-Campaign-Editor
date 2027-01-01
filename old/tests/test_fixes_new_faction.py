# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Fixes of New Faction, Edit Faction and the town window, each on a tiny synthetic mod."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.build import build                     # noqa: E402
from campaign_editor.moddata import ModData                 # noqa: E402
from campaign_editor.plan import Plan                       # noqa: E402
from campaign_editor.strat import Strat                     # noqa: E402
from campaign_editor.textio import TextFile                 # noqa: E402
from campaign_editor.minimod import write, make as make_minimod  # noqa: E402


class NewFactionFixesTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)
        self.d = os.path.join(self.root, "data")

    def tearDown(self):
        shutil.rmtree(self.root)

    def read(self, *p):
        with open(os.path.join(self.d, *p), encoding="latin-1") as fh:
            return fh.read()

    def test_one_town_build_and_remove_at_once(self):
        """A building given and another taken away in one town at the same Apply: the second cut the block by the
        span read before the first made it longer; leftover lines stopped the game reading descr_strat.txt."""
        from campaign_editor import masstown as MT
        from campaign_editor.buildings import settlement_info
        mod = ModData(self.root)
        p = mod.campaign_file("test", "descr_strat.txt")
        plan = Plan(mod, "town", "B_R", {})
        MT.apply(plan, "test", {"build": {"B_R": ("equestrian", "stables")}})
        plan.apply()
        plan = Plan(ModData(self.root), "town", "B_R", {})
        MT.apply(plan, "test", {"build": {"B_R": ("practice_field", "practice_field")},
                                "remove": {"B_R": "equestrian"}})
        plan.apply()
        text = TextFile.load(p).texts()
        st = Strat(TextFile.load(p)).settlement_of("B_R")
        self.assertEqual(settlement_info(text[st.start:st.end])[1], [("practice_field", "practice_field")])
        self.assertEqual(sum(1 for t in text if t.strip() == "{"), sum(1 for t in text if t.strip() == "}"))
        self.assertEqual(sum(1 for t in text if t.split()[:1] == ["type"]), 1, "\n".join(text))

    def set_strat(self, old, new):
        sp = ModData(self.root).campaign_file("test", "descr_strat.txt")
        with open(sp, encoding="latin-1", newline="") as fh:
            text = fh.read()
        self.assertIn(old, text)
        with open(sp, "w", encoding="latin-1", newline="") as fh:
            fh.write(text.replace(old, new, 1))
        return sp

    def head_of(self, f, faction):
        s = Strat(f)
        fb = s.faction(faction)
        out = []
        for l in s.lines[fb.start + 1:fb.end]:
            t = l.split()
            if t and not l.startswith(";"):
                if t[0] in ("settlement", "character", "character_record"):
                    break
                out.append(t[0])
        return out

    def test_new_faction_head_line_after_the_money_stays_after_it(self):
        """A template with a head line the game reads after its money (Medieval II's name_faction, Kingdoms'
        Americas): the new faction had it written before denari, and the game stopped reading the factions there."""
        sp = self.set_strat("faction\talpha, balanced smith\r\ndenari\t1000\r\n",
                            "faction\talpha, balanced smith\r\ndenari\t1000\r\nname_faction\talpha\r\n")
        plan = build(ModData(self.root), "test", "alpha", "beta", {"start": {"regions": ["B_R"],
                                                                             "leader": {"name": "Boris"}}})
        self.assertEqual(self.head_of(plan.files[sp], "beta"), ["denari", "name_faction"])

    def test_win_conditions_copied_from_the_template_s_own_block(self):
        """The template is also a line of another faction's outlive list: the copy went in under that line and cut
        the other block - the game stops reading descr_win_conditions.txt. The template's own block is copied."""
        from campaign_editor import clone
        mod = ModData(self.root)
        path = os.path.join(os.path.dirname(mod.campaign_file("test", "descr_strat.txt")), "descr_win_conditions.txt")
        write(path, "beta\nimperator\nshort_campaign outlive_factions\nalpha\n\nalpha\ntake_rome\n"
                    "short_campaign outlive_factions\nbeta\n")
        plan = Plan(ModData(self.root), "alpha", "gamma", {})
        clone.win_conditions(plan, "test")
        self.assertEqual(plan.files[path].texts(), ["beta", "imperator", "short_campaign outlive_factions", "alpha",
                                                    "", "alpha", "take_rome", "short_campaign outlive_factions",
                                                    "beta", "", "gamma", "take_rome",
                                                    "short_campaign outlive_factions", "beta", ""])

    def test_new_faction_takes_no_undiscovered_line(self):
        """Medieval II: a template marked 'undiscovered' (the Grand Campaign's Aztecs come later by script): the new
        faction copied the line and got no leader nor armies, its towns went to the rebels, dead on turn 1."""
        sp = self.set_strat("faction\talpha, balanced smith\r\ndenari\t1000\r\n",
                            "faction\talpha, balanced smith\r\nundiscovered\r\ndenari\t1000\r\n")
        plan = build(ModData(self.root), "test", "alpha", "beta", {"start": {"regions": ["B_R"],
                                                                             "leader": {"name": "Boris"}}})
        self.assertEqual(self.head_of(plan.files[sp], "beta"), ["denari"])
        self.assertIn("undiscovered", self.head_of(plan.files[sp], "alpha"))
        self.assertIn("'undiscovered' line", plan.report())

    def test_a_town_a_faction_rises_in_by_an_event_is_refused(self):
        """A rebel town a later faction rises in by an event (Barbarian Invasion's Locus_Barbaricum) given to a
        faction: the rising faction is killed as the campaign loads and the game crashes. Preview says it, Apply
        refuses, whichever window gave the town."""
        from campaign_editor.textio import WriteError
        mod = ModData(self.root)
        write(os.path.join(os.path.dirname(mod.campaign_file("test", "descr_strat.txt")), "descr_events.txt"),
              "event\temergent_faction\tgamma\ndate\t10 summer\nregion\tB_R\n")
        plan = build(ModData(self.root), "test", "alpha", "beta", {"start": {"regions": ["B_R"],
                                                                             "leader": {"name": "Boris"}}})
        self.assertTrue(any("gamma rises in B_R" in m for m in plan.crash_problems()), plan.crash_problems())
        with self.assertRaises(WriteError):
            plan.apply()

    def test_clone_gets_a_captain_block_of_its_own(self):
        """descr_character.txt shares one block among factions ('faction alpha, slave'): the new faction was added
        to the shared list, and the factions past the last block showed a pink square for the captain's portrait
        and card (the game gives them by the block's place). The new faction gets a block of its own."""
        from campaign_editor import clone
        write(os.path.join(self.d, "descr_character.txt"),
              "type\t\tnamed character\nfaction\t\talpha, slave\ndictionary\t2\nstrat_model\tgeneral\n\n"
              "type\t\tgeneral\nfaction\t\talpha, slave\ndictionary\t1\nstrat_model\tcaptain\n\n")
        mod = ModData(self.root)
        plan = Plan(mod, "alpha", "gamma", {})
        clone.faction_blocks(plan, "character", heads=("faction", "type"))
        texts = plan.files[mod.file("character")].texts()
        heads = [" ".join(t.split()[1:]) for t in texts if t.split()[:1] == ["faction"]]
        self.assertEqual(heads, ["alpha, slave", "gamma", "alpha, slave", "gamma"])
        self.assertEqual(texts.count("strat_model\tcaptain"), 2)

    def _game(self):
        """A game folder (REX.exe, its own data); a thin mod made over it with create_mod."""
        game = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, game)
        write(os.path.join(game, "REX.exe"), "exe")
        shutil.copytree(self.d, os.path.join(game, "data"))
        return game

    def test_thin_mod_campaign_folder_takes_every_select_picture(self):
        """A mod that holds only its changes: once it has a campaign folder of its own the game looks for
        map_<faction>.tga, leader_pic_<faction>.tga and the mini-map's radar_map pictures only there - every other
        faction showed an empty select map and no leader face, the mini-map was empty. Its first own file there
        brings those pictures of the game's folder, nothing else."""
        from campaign_editor.newmod import create_mod
        game = self._game()
        camp_game = os.path.join(game, "data", "world", "maps", "campaign", "test")
        for name in ("map_alpha.tga", "map_slave.tga", "leader_pic_slave.tga", "radar_map2.tga", "map_nobody.tga"):
            write(os.path.join(camp_game, name), name)
        write(os.path.join(camp_game, "descr_events.txt"), "; no events\n")
        data, _ = create_mod(os.path.join(game, "data"), "Beta")
        plan = Plan(ModData(data), "art", "alpha", {})
        plan.binary(os.path.join(camp_game, "map_alpha.tga"), b"new picture")
        plan.apply()
        camp = os.path.join(data, "world", "maps", "campaign", "test")
        self.assertEqual(sorted(os.listdir(camp)), ["leader_pic_slave.tga", "map_alpha.tga", "map_slave.tga",
                                                    "radar_map2.tga"])
        with open(os.path.join(camp, "map_alpha.tga"), "rb") as fh:
            self.assertEqual(fh.read(), b"new picture")
        self.assertIn("select-screen and mini-map picture(s)", plan.report())
        from campaign_editor.newmod import untouched_copies
        self.assertEqual([p for p in untouched_copies(data) if p.startswith(camp)], [])   # kept by Check too

    def test_unit_cards_of_units_owned_by_the_faction_s_culture(self):
        """Rome reads a culture name in a unit's ownership line as every faction of it: a new Roman faction owns
        the peasants and the town watch ('ownership roman') and got grey cards - their copies were never made."""
        from campaign_editor import clone
        mod = ModData(self.root)
        write(os.path.join(mod.data, "ui", "units", "alpha", "#culture_unit.tga"), "card")
        plan = Plan(mod, "alpha", "beta", {})
        sm = plan.edit(mod.file("sm_factions"))
        sm.raw.extend(sm.make(x) for x in ["", "faction beta", "culture testculture"])
        edu = plan.edit(mod.file("edu"))
        edu.raw.extend(edu.make(x) for x in ["", "type culture unit", "dictionary culture_unit",
                                             "ownership testculture, nobody"])
        clone.unit_cards(plan)
        self.assertIn(os.path.join(mod.data, "ui", "units", "beta", "#culture_unit.tga"), [d for _, d in plan.copies])

    def test_unit_cards_the_game_holds_already_are_used(self):
        """A mod over the game: the game's data under it has the new faction's cards already, so the game shows
        them - New Faction warned 'no picture found anywhere' and copied another folder's card over them."""
        from campaign_editor import clone
        from campaign_editor.newmod import create_mod
        game = self._game()
        gd = os.path.join(game, "data")
        write(os.path.join(gd, "ui", "units", "beta", "#beta_slingers.tga"), "card")
        write(os.path.join(gd, "ui", "unit_info", "beta", "beta_slingers_info.tga"), "info")
        write(os.path.join(gd, "ui", "units", "construction", "#beta_slingers.tga"), "another card")
        data, _ = create_mod(gd, "Beta")
        mod = ModData(data)
        plan = Plan(mod, "alpha", "beta", {})
        edu = plan.edit(mod.file("edu"))
        edu.raw.extend(edu.make(x) for x in ["", "type beta slingers", "dictionary beta_slingers", "ownership beta"])
        clone.unit_cards(plan)
        self.assertFalse([w for _, w in plan.warnings if "beta_slingers" in w], plan.warnings)
        self.assertFalse([c for c in plan.copies if "beta_slingers" in c[1]], plan.copies)

    def test_unit_cards_count_a_card_written_in_this_plan(self):
        """The cards of a brought unit are written by the same plan as new pictures, and New Faction still warned
        'no picture found anywhere under data/ui' for every one of them."""
        from campaign_editor import clone
        mod = ModData(self.root)
        plan = Plan(mod, "alpha", "beta", {})
        edu = plan.edit(mod.file("edu"))
        edu.raw.extend(edu.make(x) for x in ["", "type brought_unit", "dictionary brought_unit", "ownership beta"])
        for rel in (("units", "beta", "#brought_unit.tga"), ("unit_info", "beta", "brought_unit_info.tga")):
            plan.binary(os.path.join(mod.data, "ui", *rel), b"card")
        clone.unit_cards(plan)
        self.assertFalse([w for _, w in plan.warnings if "brought_unit" in w], plan.warnings)

    def test_new_faction_from_zero_takes_no_special_role_of_its_frame(self):
        """New Faction > From zero could be made on the Pope or a horde as its frame and took that faction's own
        role, its own buildings and settings. Its settings are now what most of its culture has, a line only one
        faction has (the pope's role, a horde) left out, a building only the frame (or few) has not given to it, and
        a plain faction is picked as the frame."""
        from campaign_editor import clone, fromzero as Z
        sm = ("faction\t\talpha\nculture\t\teastern\nspecial_faction_type\tpapal_faction\n"
              "primary_colour\t\tred 1, green 2, blue 3\ncan_sap\t\t\tno ; the pope does not\n"
              "triumph_value\t\t5\nhorde_unit\t\talpha general\nhorde_unit\t\talpha general\n\n")
        for f, sap, tri in (("gamma", "yes", "3"), ("delta", "yes", "3"), ("eps", "yes", "3")):
            sm += ("faction\t\t%s\nculture\t\teastern\nprimary_colour\t\tred 9, green 9, blue 9\n"
                   "can_sap\t\t\t%s\ntriumph_value\t\t%s\n\n" % (f, sap, tri))
        sm += "faction\t\tslave\nculture\t\tbarbarian\n"
        write(os.path.join(self.d, "descr_sm_factions.txt"), sm)
        write(os.path.join(self.d, "export_descr_buildings.txt"),
              "\t\trecruit \"a\" 0 requires factions { alpha, }\n"
              "\t\trecruit \"b\" 0 requires factions { alpha, gamma, delta, }\n"
              "\t\trecruit \"c\" 0 requires factions { alpha, gamma, }\n"
              "\t\trecruit \"d\" 0 requires factions { eastern, alpha, }\n")
        with open(os.path.join(self.d, "export_descr_unit.txt"), "a", encoding="latin-1") as fh:
            fh.write("".join("\ntype\t\teast unit %d\ndictionary\teast_%d\nownership\teastern\n" % (i, i)
                             for i in range(6)))
        mod = ModData(self.root)
        plan = Plan(mod, "alpha", "beta", {"from_zero": "eastern"})
        clone.sm_factions(plan)
        clone.edb_factions(plan)
        said = Z.zero_settings(plan, "eastern")
        block = "\n".join(plan.files[mod.file("sm_factions")].texts()).split("faction\t\tbeta")[1].split("faction")[0]
        self.assertNotIn("papal_faction", block)
        self.assertNotIn("horde_unit", block)
        self.assertIn("can_sap\t\t\tyes ; the pope does not", block)
        self.assertIn("triumph_value\t\t3", block)
        self.assertIn("primary_colour\t\tred 1, green 2, blue 3", block)
        self.assertTrue(any("special_faction_type (left out: 1 of 4" in x for x in said))
        edb = [x for x in plan.files[mod.file("edb")].texts() if x.strip()]
        self.assertEqual([("beta" in x) for x in edb], [False, True, False, True])
        self.assertEqual(Z.frame_faction(mod, "no such campaign", "eastern"), "delta")   # plain, not the pope
        for opts in ({}, {"from_zero": "eastern", "common_units": False}):    # a copy, or 'keep its units': all
            plan = Plan(mod, "alpha", "beta", opts)
            clone.edb_factions(plan)
            self.assertTrue(all("beta" in x for x in plan.files[mod.file("edb")].texts() if x.strip()))

    def _app(self):
        try:
            from campaign_editor import gui
            app = gui.App()
        except Exception as e:                        # no tkinter / no display
            self.skipTest("no tkinter window: %s" % e)
        self.addCleanup(app.destroy)
        return app

    def _loaded(self, app):
        from unittest import mock
        errs = []
        app.report_callback_exception = lambda *a: errs.append(a[1])
        for name in ("showinfo", "showwarning", "showerror"):
            p = mock.patch("tkinter.messagebox." + name)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch("tkinter.messagebox.askyesno", return_value=False)
        p.start()
        self.addCleanup(p.stop)
        app.v_path.set(self.d)
        app.load()
        app.update()
        return errs

    def test_brought_faction_kept_over_edit_and_back(self):
        """New Faction > From Another Mod: after a look at Edit Faction and back to New Faction the faction picked
        was forgotten and made as a plain copy of the template."""
        app = self._app()
        errs = self._loaded(app)
        app.v_work.set("new")
        app.work_changed()
        app.bring = {"src": "/other/mod/data", "faction": "antioch", "campaign": "crusades", "for": self.d}
        app.lbl_bring.configure(text="antioch of crusades - from zero: only its own things")
        for w in ("edit", "new"):
            app.v_work.set(w)
            app.work_changed()
            app.update()
        self.assertEqual((app.bring or {}).get("faction"), "antioch")
        self.assertIn("antioch", app.lbl_bring.cget("text"))
        self.assertEqual(errs, [])

    def test_new_faction_with_no_starting_town_said_at_once(self):
        """New Faction with no starting town picked: said only after the whole faction was built (minutes for a
        brought faction). The form says it before anything is made."""
        app = self._app()
        errs = self._loaded(app)
        app.v_work.set("new")
        app.work_changed()
        app.update()
        app.v["template"].set("alpha")
        app.v["name"].set("beta")
        app.v["leader_first"].set("Boris")
        app.chosen = []
        with self.assertRaises(ValueError) as e:
            app.gather()
        self.assertIn("starting settlement", str(e.exception))
        self.assertEqual(errs, [])

    def add_names(self, faction, names, section="characters"):
        """Names put into the faction's men's list of descr_names.txt (and their strings)."""
        from campaign_editor.namelists import add_names
        plan = Plan(ModData(self.root), "names", faction, {})
        add_names(plan, faction, {section: names})
        plan.apply()

    def test_leader_with_a_two_word_first_name_from_the_list(self):
        """A leader whose first name in the list has two words ('Ac Yanto', Kingdoms' Mayans) was refused 'not in
        the name list'; the game splits a descr_strat name at its first space, so it is written 'Ac_Yanto'."""
        from campaign_editor.edit import edit
        self.add_names("alpha", ["Ac Yanto"])
        sp = ModData(self.root).campaign_file("test", "descr_strat.txt")
        plan = build(ModData(self.root), "test", "alpha", "beta", {"start": {"regions": ["B_R"],
                                                                             "leader": {"name": "Ac Yanto Alphid"}}})
        self.assertIn("Ac_Yanto Alphid", [c.name for c in Strat(plan.files[sp]).faction("beta").characters])
        plan = edit(ModData(self.root), "test", "alpha", {"leader": {"name": "Ac Yanto"}})
        self.assertIn("Ac_Yanto", [c.name for c in Strat(plan.files[sp]).faction("alpha").characters])

    def test_leader_named_from_another_name_list(self):
        """The game looks a name up over every list of descr_names.txt (a mod's leaders may wear names of another
        list): a leader / heir named from another faction's list was refused. Only a name in no list is."""
        from campaign_editor.edit import edit
        self.add_names("slave", ["Zork"])
        sp = ModData(self.root).campaign_file("test", "descr_strat.txt")
        plan = build(ModData(self.root), "test", "alpha", "beta", {"start": {"regions": ["B_R"],
                                                                             "leader": {"name": "Zork"}}})
        self.assertIn("Zork", [c.name for c in Strat(plan.files[sp]).faction("beta").characters])
        plan = edit(ModData(self.root), "test", "alpha", {"leader": {"name": "Zork"}})
        self.assertIn("Zork", [c.name for c in Strat(plan.files[sp]).faction("alpha").characters])
        with self.assertRaises(ValueError):
            build(ModData(self.root), "test", "alpha", "beta", {"start": {"regions": ["B_R"],
                                                                          "leader": {"name": "Nobodyknows"}}})

    def test_brought_faction_offers_its_own_names(self):
        """New Faction > From Another Mod: the leader / heir were offered the template's names and the brought
        faction's own refused - they come from its own list in the other mod."""
        other = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, other)
        make_minimod(other)
        from campaign_editor.namelists import add_names
        plan = Plan(ModData(other), "names", "alpha", {})
        add_names(plan, "alpha", {"characters": ["Alfred"]})
        plan.apply()
        app = self._app()
        self._loaded(app)
        app.v_work.set("new")
        app.work_changed()
        app.v["template"].set("alpha")
        app.bring = {"src": os.path.join(other, "data"), "faction": "alpha", "campaign": "test", "for": self.d}
        self.assertIn("Alfred", app.leader_pool().get("characters", []))
        app.bring = None
        self.assertNotIn("Alfred", app.leader_pool().get("characters", []))

    def test_leader_typed_for_a_faction_that_starts_with_none(self):
        """Edit Faction: a leader / heir typed for a faction that starts with none (Medieval II's Mongols) was
        dropped in silence. Its first named character with no role becomes the leader; with none left the editor
        says to place a general first."""
        from campaign_editor.edit import edit
        sp = self.set_strat("character\tAaron Alphid, named character, leader, age 40",
                            "character\tAaron Alphid, named character, male, age 40")
        plan = edit(ModData(self.root), "test", "alpha", {"leader": {"name": "Boris", "age": 33}})
        s = Strat(plan.files[sp])
        boris = [c for c in s.faction("alpha").characters if c.name == "Boris"]
        self.assertEqual([c.role for c in boris], ["leader"])
        self.assertIn("named character, male, leader, age 33", s.lines[boris[0].start])
        with self.assertRaises(ValueError) as e:
            edit(ModData(self.root), "test", "alpha", {"leader": {"name": "Boris"}, "heir": {"name": "Aaron"}})
        self.assertIn("no named character", str(e.exception))

    def test_medieval2_characters_after_the_family_records_are_read(self):
        """Medieval II reads character and character_record lines in one loop (CA's Kingdoms Britannia has spies
        after England's records): every write to such a mod was refused 'internal check failed'. Rome reads the
        records after every character, and after a relative line neither reads a character."""
        from campaign_editor import limits
        from campaign_editor.edit import edit
        from campaign_editor.strat import characters_after_tree
        self.set_strat("unit\t\talpha general\t\texp 1 armour 0 weapon_lvl 0\r\n;#####<",
                       "unit\t\talpha general\t\texp 1 armour 0 weapon_lvl 0\r\n"
                       "character_record\t\tEleanor, \tfemale, age 35, alive, never_a_leader\r\n"
                       "character\tJacob, spy, male, age 21, x 1, y 2\r\n;#####<")
        sp = ModData(self.root).campaign_file("test", "descr_strat.txt")
        s = Strat(TextFile.load(sp))
        self.assertEqual(characters_after_tree(s, mixed=True), [])
        self.assertEqual(characters_after_tree(s), ["alpha"])
        self.addCleanup(setattr, limits, "game_kind", limits.game_kind)
        limits.game_kind = lambda mod: "medieval2"
        edit(ModData(self.root), "test", "alpha", {"denari": 1234})       # no refusal
        limits.game_kind = lambda mod: "rome"
        with self.assertRaises(ValueError):
            edit(ModData(self.root), "test", "alpha", {"denari": 1234})

    def _wall_mod(self, subterfuge):
        self.set_strat("Aaron Alphid, named character, leader, age 40, ,",
                       "Aaron Alphid, named character, leader, age 40, , subterfuge %d," % subterfuge)
        mod = ModData(self.root)
        return mod, mod.campaign_file("test", "descr_strat.txt")

    def _touch(self, mod, strat, lower=None):
        plan = Plan(mod, "w", "w", {})
        g = plan.edit(strat)
        for i in range(len(g.raw)):
            if lower and "subterfuge" in g.text(i):
                g.set(i, g.text(i).replace("subterfuge 0", "subterfuge %d" % lower))
        g.set(len(g.raw) - 1, g.text(len(g.raw) - 1) + " ")
        return plan

    def test_a_wall_the_mod_had_does_not_stop_a_write(self):
        """A faction rename refused - 'Belenus subterfuge attribute(20) is greater than the maximum permitted
        level(10)' - a value the mod had before, not made by the write. The mod's own wall is said in Preview and
        offered to be set to 10, never a refusal; one the write makes is offered too, refused only on Cancel."""
        from campaign_editor import plan as P
        from campaign_editor.strat import lower_character_walls
        from campaign_editor.textio import WriteError
        self.addCleanup(setattr, P, "ASK_LOWER", P.ASK_LOWER)
        mod, strat = self._wall_mod(20)
        plan = self._touch(mod, strat)
        self.assertEqual(plan.crash_problems(), [])
        self.assertTrue(any("already in the mod" in m and "subterfuge attribute(20)" in m for m in plan.wall_notes()))
        asked = []
        P.ASK_LOWER = [lambda p, new, was: asked.append((new, was)) or False]
        plan.apply()                                            # written as it is: the modder's choice
        self.assertEqual(asked[0][0], [])
        self.assertIn("subterfuge 20", self.read("world", "maps", "campaign", "test", "descr_strat.txt"))
        P.ASK_LOWER = [lambda p, new, was: True]
        self._touch(ModData(self.root), strat).apply()
        self.assertIn("subterfuge 10", self.read("world", "maps", "campaign", "test", "descr_strat.txt"))
        # a wall the write makes: refused with no yes, written as 10 with one
        plan = self._touch(ModData(self.root), strat, lower=None)
        f = plan.files[strat]
        for i in range(len(f.raw)):
            if "subterfuge 10" in f.text(i):
                f.set(i, f.text(i).replace("subterfuge 10", "subterfuge 15"))
        self.assertIn("APPLY WILL ASK FIRST", plan.report())
        P.ASK_LOWER = [lambda p, new, was: False]
        with self.assertRaises(WriteError):
            plan.apply()
        P.ASK_LOWER = [lambda p, new, was: True]
        plan.apply()
        self.assertIn("subterfuge 10", self.read("world", "maps", "campaign", "test", "descr_strat.txt"))
        self.assertTrue(any("set to the most" in m for _, m in plan.notes))
        f = TextFile.from_bytes("descr_strat.txt", b"character\tA, named character, command 11, age 130, x 1, y 2\r\n")
        self.assertEqual(lower_character_walls(f, "rome"), 2)
        self.assertEqual(f.text(0), "character\tA, named character, command 10, age 120, x 1, y 2")

    def test_a_thin_mods_first_copy_keeps_its_old_walls(self):
        """A file read from the game's data and written as the mod's own for the first time: its walls were judged
        against no file at all and every old one looked new - judged now on what the plan read."""
        mod, strat = self._wall_mod(20)
        plan = Plan(mod, "w", "w", {})
        f = TextFile.load(strat)
        mine = os.path.join(os.path.dirname(strat), "own", "descr_strat.txt")     # not on disk yet
        f.path = mine
        plan.originals[mine] = f.dump()
        f.set(len(f.raw) - 1, f.text(len(f.raw) - 1) + " ")
        plan.files[mine] = f
        self.assertEqual(plan.crash_problems(), [])
        self.assertTrue(plan.wall_notes())

    def test_short_name_the_game_keeps_none_for_is_said(self):
        """Edit Faction (Rome): the short name of a faction of the mod is empty - the game keeps one ({ST_...}) only
        for Rome's own factions - and a short name typed there went with 'nothing to change', not a word why."""
        from campaign_editor.edit import edit, read_faction
        mod = ModData(self.root)
        self.assertFalse(read_faction(mod, "test", "alpha").get("short_name"))
        plan = edit(mod, "test", "alpha", {"short_name": "Alphia"})
        self.assertTrue(any("short name 'Alphia' is not written" in w for _, w in plan.warnings), plan.report())

    def test_template_missing_from_the_json_is_no_warning(self):
        """A mod's descr_sm_factions.json may list fewer factions than descr_sm_factions.txt (HLR: 24 of 31) - the
        game reads the .txt. New Faction warned 'descr_sm_factions.json: template not found'."""
        write(os.path.join(self.d, "descr_sm_factions.json"),
              '{\n  "factions": {\n    "slave": {\n      "culture": "barbarian"\n    }\n  }\n}\n')
        plan = build(ModData(self.root), "test", "alpha", "beta", {"start": {"regions": ["B_R"],
                                                                             "leader": {"name": "Boris"}}})
        self.assertFalse([w for _, w in plan.warnings if "JSON" in w or "json" in w], plan.warnings)
        self.assertIn("no entry in the JSON file", plan.report())


if __name__ == "__main__":
    unittest.main()
