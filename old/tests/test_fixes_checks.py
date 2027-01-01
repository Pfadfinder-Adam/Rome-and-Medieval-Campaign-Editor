# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Fixes of Check the mod, the unit readers, Found on Load, the log reader, the family tree, the license window, the
Game Interface's own pictures, the tiny mod and the garrison editor - each on a tiny mod in a temp folder."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.minimod import EDU, make as make_minimod, write   # noqa: E402
from campaign_editor.moddata import ModData                          # noqa: E402


class FixesTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)

    def tearDown(self):
        shutil.rmtree(self.root)

    def _game(self, exe="REX.exe", medieval2=False):
        """A game folder with the engine's exe and its own data, and self.root's copy as the mod HLR."""
        game = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, game)
        write(os.path.join(game, exe), "exe")
        if medieval2:
            write(os.path.join(game, "medieval2.exe"), "exe")
            write(os.path.join(self.root, "data", "descr_religions.txt"), "religions\n{\n    catholic\n}\n")
        shutil.copytree(os.path.join(self.root, "data"), os.path.join(game, "data"))
        hlr = os.path.join(game, "HLR")
        shutil.copytree(self.root, hlr)
        return game, hlr

    def _edu(self, root, text):
        write(os.path.join(root, "data", "export_descr_unit.txt"), text)

    # ---- C1: REX keeps 9 officers ----
    def test_rex_keeps_nine_officers(self):
        from campaign_editor.check import check_mod
        from campaign_editor.limits import officers_kept
        game, hlr = self._game()
        five = "type\t\tmany\ndictionary\tmany\n" + "officer\tx\n" * 5 + "ownership\talpha\n\n"
        self._edu(hlr, EDU + "\n" + five)
        mod = ModData(hlr)
        self.assertEqual(officers_kept(mod), 9)
        self.assertNotIn("officer lines", check_mod(mod, "test"))
        self._edu(hlr, EDU + "\n" + five.replace("officer\tx\n" * 5, "officer\tx\n" * 10))
        report = check_mod(ModData(hlr), "test")
        self.assertIn("more than 9 officer lines - REX keeps the first 9", report)
        self.assertIn("Kept: 9 officers per unit", report)
        self.assertEqual(officers_kept(ModData(self.root)), 3)          # no engine: the game's own 3


    # ---- C2 / C3: the engines' own unit readers ----
    PIKES = ["type pikes", "dictionary pikes", "category infantry", "class spearmen", "soldier a, 40, 0, 1",
             "formation 1, 1, 2, 2, 4, square", "stat_pri 5, 3, no, 0, 0, melee, simple, piercing, spear, 25, 1",
             "stat_pri_attr long_pike", "ownership alpha"]

    def test_pikes_without_phalanx_pass_under_m2ex(self):
        from campaign_editor.units import edu_problems
        pikes = lambda engine: [p for p in edu_problems(self.PIKES, [("alpha", "eastern")], "medieval2", engine)  # noqa: E731
                                if "to use pikes" in p]
        self.assertEqual(pikes("M2EX.exe"), [])
        self.assertTrue(pikes(None))                                     # the original exe stops on it

    def test_ammo_and_range_0_pass_under_the_engines(self):
        from campaign_editor.units import edu_problems
        edu = ["type a", "dictionary a", "category infantry", "class missile", "soldier a, 20, 0, 1",
               "stat_pri 5, 3, arrow, 0, 0, missile, archery, piercing, none, 25, 1", "ownership alpha"]
        missile = lambda kind, engine: [p for p in edu_problems(edu, [("alpha", "eastern")], kind, engine)  # noqa: E731
                                        if "Missile" in p]
        self.assertEqual(missile("rome", "REX.exe"), [])                 # clamped to 1 first
        self.assertEqual(missile("medieval2", "M2EX.exe"), [])
        self.assertEqual(len(missile("rome", None)), 2)                  # the original exe: ammo 2, range 20 m

    # ---- C4: no ownership line under REX / M2EX ----
    def test_unit_without_ownership_stops_the_engines(self):
        from campaign_editor.check import check_mod
        game, hlr = self._game()
        self._edu(hlr, EDU.replace("ownership\talpha\n", "", 1))
        found = []
        text = check_mod(ModData(hlr), "test", found=found)
        self.assertTrue([p for p in found if "without an ownership line" in p and "REX stops loading" in p], text)
        found = []                                                       # the original exe: a note
        self._edu(self.root, EDU.replace("ownership\talpha\n", "", 1))
        check_mod(ModData(self.root), "test", found=found)
        self.assertFalse([p for p in found if "ownership line" in p])

    # ---- C5: 'not building_present X' with X absent stops the game at loading, as the plain one does ----
    def test_not_building_present_of_a_missing_building_is_a_load_stop(self):
        from campaign_editor.check import building_tree_problems
        edb = ("building y\n{\n    levels a\n    {\n        a city requires factions { all, } and not "
               "building_present nowhere and not building_present_min_level gone level_x\n        {\n        }\n"
               "    }\n}\n")
        write(os.path.join(self.root, "data", "export_descr_buildings.txt"), edb)
        got = building_tree_problems(ModData(self.root))
        self.assertEqual(len(got), 2)
        self.assertIn("the building 'nowhere'", got[0])
        self.assertIn("stops at loading", got[0])
        write(os.path.join(self.root, "data", "export_descr_buildings.txt"), edb.replace("and not building_present "
                                                                                          "nowhere", "and building_present nowhere"))
        got = building_tree_problems(ModData(self.root))
        self.assertEqual(len(got), 2)
        from campaign_editor.editors import check_text                  # the line editor says the same
        mod = ModData(self.root)
        self.assertTrue(check_text(mod, "building", "a city requires factions { all, } and not building_present "
                                                    "nowhere"))
        self.assertTrue(check_text(mod, "building", "a city requires factions { all, } and building_present nowhere"))

    # ---- C6: a 2 x 2 river block stops Medieval II ----
    def test_river_block_is_a_problem_in_medieval2(self):
        from campaign_editor.check import check_mod
        from campaign_editor.minimod import write_tga
        mod = ModData(self.root)
        camp = os.path.dirname(mod.in_campaign("test", "descr_strat.txt"))
        k, river = (0, 0, 0), (0, 0, 255)
        write_tga(os.path.join(camp, "map_features.tga"), 4, 4, [[river, river, k, k], [river, river, k, k],
                                                                  [k, k, k, k], [k, k, k, k]])
        found = []
        report = check_mod(ModData(self.root), "test", found=found)         # Rome: its check is off - a note
        self.assertIn("note: map_features.tga: 1 block(s) of 2 x 2 river tiles", report)
        self.assertFalse([p for p in found if "2 x 2" in p])
        write(os.path.join(self.root, "data", "descr_religions.txt"), "religions\n{\n    catholic\n}\n")
        found = []
        check_mod(ModData(self.root), "test", found=found)
        self.assertTrue([p for p in found if "2 x 2 river tiles" in p and "crossroads are forbidden" in p], found)

    def _strat(self, old, new):
        p = ModData(self.root).campaign_file("test", "descr_strat.txt")
        with open(p, encoding="latin-1") as fh:
            text = fh.read()
        self.assertIn(old, text)
        write(p, text.replace(old, new, 1))

    # ---- C7: Medieval II, a faction with no {FACTION} line in expanded.txt ----
    def test_faction_without_its_name_line_in_medieval2(self):
        from campaign_editor.check import check_mod, faction_name_key_problems
        write(os.path.join(self.root, "data", "descr_religions.txt"), "religions\n{\n    catholic\n}\n")
        write(os.path.join(self.root, "data", "text", "expanded.txt"), "\u00ac\n{ALPHA}\t\tAlphans\n", utf16=True)
        got = faction_name_key_problems(ModData(self.root))
        self.assertEqual(len(got), 1)
        self.assertIn("no name line for slave ({SLAVE})", got[0])
        found = []
        check_mod(ModData(self.root), "test", found=found)
        self.assertIn(got[0], found)
        write(os.path.join(self.root, "data", "text", "expanded.txt"), "\u00ac\n{ALPHA}\t\tAlphans\n{SLAVE}\tRebels\n",
              utf16=True)
        self.assertEqual(faction_name_key_problems(ModData(self.root)), [])
        os.remove(os.path.join(self.root, "data", "descr_religions.txt"))  # Rome reads no such tooltip line
        write(os.path.join(self.root, "data", "text", "expanded.txt"), "\u00ac\n{ALPHA}\t\tAlphans\n", utf16=True)
        self.assertEqual(faction_name_key_problems(ModData(self.root)), [])

    # ---- C8: a playable faction with no descr_strat block ----
    def test_playable_faction_without_a_block(self):
        from campaign_editor.check import check_mod
        self._strat("playable\n\talpha\nend", "playable\n\talpha\n\tgamma\nend")
        found = []
        check_mod(ModData(self.root), "test", found=found)
        self.assertTrue([p for p in found if p.startswith("gamma: in the playable (or unlockable) list")], found)

    # ---- C9: M2EX's export_buildings.txt needs {generic_sidegrade_desc} too ----
    def test_m2ex_needs_every_generic_building_text(self):
        from campaign_editor.check import BUILDING_KEYS, BUILDING_KEYS_M2EX, check_mod, export_buildings_key_problems
        game, hlr = self._game("M2EX.exe", medieval2=True)
        table = os.path.join(hlr, "data", "text", "export_buildings.txt")
        keys = [k for k in BUILDING_KEYS + BUILDING_KEYS_M2EX if k != "generic_sidegrade_desc"]
        write(table, "\u00ac\n" + "".join("{%s}\tx\n" % k for k in keys), utf16=True)
        mod = ModData(hlr)
        got = export_buildings_key_problems(mod, "M2EX.exe")
        self.assertEqual(len(got), 1)
        self.assertIn("lacks {generic_sidegrade_desc}", got[0])
        found = []
        check_mod(mod, "test", found=found)
        self.assertIn(got[0], found)
        self.assertEqual(export_buildings_key_problems(mod, None), [])       # the original exe reads only four
        write(table, "\u00ac\n{generic_repair}\tx\n", utf16=True)
        self.assertIn("lacks {generic_repair_desc}, {generic_dismantle}", export_buildings_key_problems(
            ModData(hlr), None)[0])

    # ---- C10: M2EX's text vegetation follows descr_vegetation.txt's distribution_maps ----
    def test_text_vegetation_with_the_maps_descr_vegetation_names(self):
        from campaign_editor import gamefix
        game, hlr = self._game("M2EX.exe", medieval2=True)
        write(os.path.join(hlr, "data", "descr_caps_ex.txt"), "vegetation_source  text\n")
        write(os.path.join(game, "data", "descr_vegetation.txt"),
              "\t\t\tdistribution_maps\t\tvegetation/distribution_maps/area_a\t\t; 8x8 TGA\n"
              ";\t\t\tdistribution_maps\t\tnew_vegetation/raw_distribution_maps/area_cde\n")
        write(os.path.join(game, "data", "vegetation", "distribution_maps", "area_a", "a.tga"), "x")
        ids = lambda: [p["id"] for p in gamefix.problems(ModData(hlr))]        # noqa: E731
        self.assertNotIn("vegetation_source", ids())                   # CA's Kingdoms campaigns: they work
        shutil.rmtree(os.path.join(game, "data", "vegetation"))
        self.assertIn("vegetation_source", ids())                      # the folder it names is not there
        write(os.path.join(game, "export", "vegetation", "distribution_maps", "area_a", "a.tga"), "x")
        self.assertNotIn("vegetation_source", ids())                   # the game's export folder counts too

    # ---- C11: REX / M2EX's 'faction_unlock all' makes the unlockable list playable ----
    def test_unlockable_factions_are_playable_under_the_engines(self):
        from campaign_editor import gamefix
        self._strat("playable\n\talpha\nend\nunlockable\nend", "playable\nend\nunlockable\n\talpha\nend")
        self.assertEqual(gamefix.locked_factions(ModData(self.root), "test"), ["alpha"])   # the original exe
        game, hlr = self._game()
        mod = ModData(hlr)
        self.assertEqual(gamefix.locked_factions(mod, "test"), [])        # REX's default: faction_unlock all
        self.assertFalse([p for p in gamefix.problems(mod) if p["id"].startswith("locked_factions")])
        write(os.path.join(hlr, "data", "descr_caps_ex.txt"), "; faction_unlock  all\nfaction_unlock  locked\n")
        self.assertEqual(gamefix.locked_factions(ModData(hlr), "test"), ["alpha"])
        # a word the engine does not know ('earned') leaves its default, all
        write(os.path.join(hlr, "data", "descr_caps_ex.txt"), "faction_unlock  earned\n")
        self.assertEqual(gamefix.locked_factions(ModData(hlr), "test"), [])
        write(os.path.join(hlr, "data", "descr_caps_ex.txt"), "faction_unlock  all\n")
        self.assertEqual(gamefix.locked_factions(ModData(hlr), "test"), [])

    # ---- C13: the family tree's age gap is the mod's parent_to_child_min_age_diff, the father's only ----
    def test_age_gap_follows_the_mods_setting(self):
        from campaign_editor.family import age_warnings
        from campaign_editor.limits import family_age
        people = [{"name": "Odo", "age": 30}, {"name": "Ada", "age": 20}, {"name": "Kid", "age": 17}]
        tree = [["Odo", "Ada", ["Kid"]]]
        self.assertEqual(age_warnings(tree, people), [])                 # 13 years: past 12, the mother not checked
        got = age_warnings(tree, people, 14)
        self.assertEqual(len(got), 1)
        self.assertIn("Odo (30) is only 13 years older than his child Kid (17)", got[0])
        self.assertEqual(family_age(ModData(self.root), "parent_to_child_min_age_diff"), 12)
        write(os.path.join(self.root, "data", "descr_religions.txt"), "religions\n{\n    catholic\n}\n")
        write(os.path.join(self.root, "data", "descr_campaign_db.xml"),
              "<campaign_db>\n  <family_tree>\n    <parent_to_child_min_age_diff uint=\"15\"/>\n  </family_tree>\n"
              "</campaign_db>\n")
        self.assertEqual(family_age(ModData(self.root), "parent_to_child_min_age_diff"), 15)

    # ---- C14: the game's log reader ----
    def test_log_reader_stop_and_close_game(self):
        from campaign_editor.gamelog import explain, verdict
        info = "".join("00:00:01.%03d [system.rpt] [info] closing %d\n" % (100 + i, i) for i in range(200))
        log = ("00:00:00.500 [data.invalid] [fatal] ERROR: src\\game\\thing.cpp(12): bad thing\n"
               "Unable to load data/ui/x.texture\n" + info +
               "00:00:01.400 [system.log] [info] close_game\n00:00:01.500 [system.rpt] [info] sprites_close()...\n")
        v = verdict(log)
        self.assertTrue(v["headline"].startswith("The game stopped"), v["headline"])     # not 'closed in the usual way'
        self.assertIn("x.texture", v["headline"])
        late = log.replace("00:00:01.400 [system.log] [info] close_game", "00:05:00.000 [system.log] [info] close_game")
        self.assertIn("closed in the usual way", verdict(late)["headline"])           # the game ran on, then closed
        # the same ASSERT again and again (REX: year_founded, once per town) - the game went on, no stop
        rex = "".join("00:00:0%d.000 [core.assert] [fatal] ASSERT FAILED: src\\game\\world.cpp(99): year_founded\n"
                      "   at Core::RetailAssertLog\n" % i for i in range(3))
        rex += "00:00:05.000 [system.rpt] [info] sprites_close()...\n"
        self.assertFalse(verdict(rex)["headline"].startswith("The game stopped"), verdict(rex)["headline"])
        self.assertIn("Rome with REX goes on after it", explain("year_founded"))
        # a region left with no town: the game crashes - not only Medieval II
        said = explain("land region 'X' (id 3) has no owning faction")
        self.assertIn("the game crashes", said)
        self.assertNotIn("Medieval II", said)

    # ---- U8: the unit editor's battle models of a soldiers list and of a mount's models list ----
    def test_soldiers_list_and_mount_models_list_are_shown(self):
        from campaign_editor import models as MO
        lines = ["type\t\tbarb warband", "dictionary\tbarb_warband", "category\tcavalry", "mount\theavy horse",
                 "soldiers        50, 0, 1.8, 0.4, 1.7", "{", "\tskeleton\tceltic_heavy_infantry", "\tdefault", "\t{",
                 "\t\tceltic_heavy_infantry", "\t\tceltic_light", "\t}", "\tarmour 1", "\t{",
                 "\t\tceltic_heavy_infantry", "\t}", "}", "officer\t\tcaptain", "ownership\talpha"]
        self.assertEqual(MO.unit_slots(lines), [("officer", 0, "captain")])          # no soldier line
        self.assertEqual(MO.men_slots(lines), [("soldiers", 0, "celtic_heavy_infantry"), ("soldiers", 1, "celtic_light"),
                                               ("officer", 0, "captain")])
        plain = ["type a", "soldier\tmen, 40, 0, 1", "officer\tcaptain"]
        self.assertEqual(MO.men_slots(plain), MO.unit_slots(plain))
        write(os.path.join(self.root, "data", "descr_mount.txt"),
              "type             heavy horse\nclass            horse\nmodels\n{\n    skeleton     mount_heavy_horse\n"
              "    mount_heavy_horse_grey  mount_heavy_horse\n}\nradius 1\n\ntype pony\nclass horse\nmodel pony_m\n")
        mod = ModData(self.root)
        self.assertEqual(MO.unit_mount(mod, lines), ("heavy horse", "mount_heavy_horse_grey"))
        self.assertEqual(MO.unit_mount(mod, ["mount pony"]), ("pony", "pony_m"))

    # ---- U9: the first-start license window has its text even with no LICENSE beside the program ----
    def test_license_text_is_built_in(self):
        from unittest import mock
        from campaign_editor import eula
        from campaign_editor.licensetext import LICENSE
        on_disk = ""
        for name in ("NOTICE", "LICENSE"):
            with open(eula.path(name), encoding="utf-8") as fh:
                on_disk += ("\n" if on_disk else "") + fh.read()
        self.assertEqual(eula.fingerprint(LICENSE), eula.fingerprint(on_disk))     # the built-in copy is the file
        with mock.patch.object(eula, "path", lambda name="LICENSE": os.path.join(self.root, "gone", name)):
            self.assertEqual(eula.read(), LICENSE)                       # asked, not skipped
            with self.assertRaises(OSError):
                eula.read("THIRD-PARTY-NOTICES")

    # ---- D22: an own copy of a long UI object keeps its '_own' ----
    LNT = ("<version>1.01</version>\r\n<texture>textures\\FE_texture1.tga\r\n  <path>textures</path>\r\n"
           "  <region>logo\r\n    <left>0</left>\r\n    <top>36</top>\r\n    <right>489</right>\r\n"
           "    <bottom>204</bottom>\r\n  </region>\r\n</texture>\r\n<layout>\r\n  <layout_width>1024</layout_width>\r\n"
           "  <layout_height>768</layout_height>\r\n  <lpage>main_menu\r\n    <UI piece>main_single\r\n"
           "      <identifier>UIP_MENU_BUTTON</identifier>\r\n      <Parameters>\r\n        <x>255</x>\r\n"
           "        <y>256</y>\r\n        <width>513</width>\r\n        <height>38</height>\r\n"
           "        <menu_id>new_game</menu_id>\r\n      </Parameters>\r\n"
           "      <object_id>empty_push_button</object_id>\r\n    </UI piece>\r\n  </lpage>\r\n</layout>\r\n")

    def test_own_copy_of_a_long_object_name_keeps_own(self):
        from campaign_editor.lnt import Lnt
        raw = self.LNT.encode("latin-1")
        lnt = Lnt(raw)
        x = lnt.piece("main_menu", "main_single")
        stem = lnt.own_stem("main_menu", x["index"])
        self.assertEqual(stem, "empty_push_button_own")                  # not cut back to the game object's name
        obj, _ = lnt.own_picture("main_menu", x["index"], {"art": ("textures\\FE_texture1.tga", "logo")}, stem=stem)
        self.assertEqual(obj, "empty_push_button_own")
        self.assertEqual(lnt.piece("main_menu", "main_single")["object"], "empty_push_button_own")
        lnt.back_to_game("main_menu", x["index"])                       # Back to the Game's Picture finds it
        self.assertEqual(lnt.piece("main_menu", "main_single")["object"], "empty_push_button")
        self.assertEqual(lnt.dump(), raw)

    # ---- D23: the tiny mod's text tables start with the comment line REX / M2EX need ----
    def test_tiny_mods_text_tables_start_with_a_comment_line(self):
        from campaign_editor import strtables
        mod = ModData(self.root)
        for name in ("expanded_bi.txt", "test_regions_and_settlement_names.txt"):
            with open(mod.text_file(name), "rb") as fh:
                text = fh.read().decode("utf-16")
            self.assertTrue(text.startswith("\u00ac"), name)
        self.assertEqual(strtables.strings(mod, "expanded_bi.txt")["ALPHA"], "Alphan Kingdom")

    # ---- D26: the garrison editor's armour: 0-3 for every Rome unit ----
    def test_rome_units_take_armour_up_to_3(self):
        from campaign_editor import models as MO
        from campaign_editor.gui_garrison import GarrisonEditor
        rome = ["type hun horde peasants", "soldier peasant, 40, 0, 1"]
        mod = ModData(self.root)
        self.assertEqual(MO.armour_tiers(rome, mod), 4)                  # armour 0-3
        ed = GarrisonEditor.__new__(GarrisonEditor)                      # its _armour_top, with no window
        ed.mod = mod
        self.assertEqual(ed._armour_top("alpha general"), 3)
        write(os.path.join(self.root, "data", "descr_religions.txt"), "religions\n{\n    catholic\n}\n")
        m2 = ModData(self.root)
        self.assertEqual(MO.armour_tiers(rome, m2), 1)                   # Medieval II: armour 0 only without the line
        self.assertEqual(MO.armour_tiers(rome + ["armour_ug_levels 0, 1, 2, 3, 4"], m2), 4)    # never past 3
        game, hlr = self._game("M2EX.exe", medieval2=True)
        write(os.path.join(hlr, "data", "descr_caps_ex.txt"), "armour_upgrade_gating  universal\n")
        self.assertEqual(MO.armour_tiers(rome + ["armour_ug_levels 1"], ModData(hlr)), 4)


if __name__ == "__main__":
    unittest.main()
