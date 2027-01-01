# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Fixes of the reports of December 2026 (0.35.6), each on a tiny synthetic mod."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.moddata import ModData                         # noqa: E402
from campaign_editor.plan import Plan                               # noqa: E402
from campaign_editor.minimod import NAMES, SM, make as make_minimod, write  # noqa: E402

MODEL_STRAT = ("type\t\t%s\nskeleton\tstrat_named_with_army\nscale\t\t0.8\nindiv_range\t40\n"
               "texture\t\t%s, data/models_strat/textures/x.tga\nmodel_flexi\tdata/models_strat/x.cas, max\n\n")


class Reports202612Test(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)
        self.data = os.path.join(self.root, "data")
        self.src = tempfile.mkdtemp()
        self.sdata = os.path.join(self.src, "data")

    def tearDown(self):
        shutil.rmtree(self.root)
        shutil.rmtree(self.src, ignore_errors=True)

    def _src(self, sm):
        shutil.rmtree(self.src)
        shutil.copytree(self.root, self.src)
        write(os.path.join(self.sdata, "descr_sm_factions.txt"), sm)
        return ModData(self.src)

    def test_brought_figure_named_twice_comes_once(self):
        """R-20261214 / R-20261216: a brought faction's character type named one strat model on two lines
        (spanish_general): its block went into descr_model_strat.txt twice - the game stops, 'non-unique'."""
        from campaign_editor import factionbring as FB
        write(os.path.join(self.data, "descr_model_strat.txt"), MODEL_STRAT % ("general", "alpha"))
        src = self._src("faction\t\tzz\nculture\t\teastern\n;;;;\n")
        write(os.path.join(self.sdata, "descr_model_strat.txt"), MODEL_STRAT % ("zz_general", "zz"))
        write(os.path.join(self.sdata, "descr_character.txt"),
              "type\t\tnamed character\nwage_base\t0\n\nfaction\t\tzz\ndictionary\t2\n"
              "strat_model\tzz_general\nstrat_model\tzz_general\n")
        mod = ModData(self.root)
        plan = Plan(mod, "alpha", "beta", {})
        plan.edit(mod.file("sm_factions")).insert(0, ["faction\t\tbeta", "culture\t\teastern", ";;;;", ""])
        FB.bring_characters(plan, src, "zz", "beta")
        got = [t for t in plan.edit(mod.file("model_strat")).texts() if t.split()[:1] == ["type"]]
        self.assertEqual(got, ["type\t\tgeneral", "type\t\tzz_general"])

    def test_new_faction_from_a_template_that_plays_nowhere(self):
        """R-20261218: New faction from zero picked a frame (poland) no block of the campaign has: Apply stopped,
        'does not play in the campaign'. The new faction gets a plain header and its frame's bodyguard."""
        from campaign_editor.build import build
        write(os.path.join(self.data, "descr_sm_factions.txt"),
              SM + "\nfaction\t\tgamma\nculture\t\teastern\n;;;;;;;;\n")
        write(os.path.join(self.data, "descr_names.txt"), NAMES + "\n" + NAMES.split("\n\n")[0].replace("alpha", "gamma"))
        mod = ModData(self.root)
        sp = mod.campaign_file("test", "descr_strat.txt")
        plan = build(ModData(self.root), "test", "gamma", "beta", {"start": {"regions": ["B_R"],
                                                                             "leader": {"name": "Boris"}}})
        texts = plan.files[sp].texts()
        self.assertIn("faction\tbeta, balanced smith", texts)
        self.assertIn("plays in no campaign", plan.report())

    def test_the_units_list_with_no_mod_read(self):
        """R-20261218: a click in the Units editor after a load that failed ended in "'NoneType' object has no
        attribute 'load'" / 'factions'. With no mod read there is nothing to show."""
        from types import SimpleNamespace
        try:
            from campaign_editor.gui_editors import RecordEditor
        except ImportError as e:
            self.skipTest("no tkinter: %s" % e)
        ed = SimpleNamespace(mod=None, shown=[("unit", 0, 1)], lb=SimpleNamespace(curselection=lambda: (0,)))
        self.assertIsNone(RecordEditor.show(ed))
        self.assertEqual(RecordEditor._factions_of(ed), [])

    def test_sound_files_naming_a_faction_the_mod_lacks(self):
        """R-20261212 / R-20261216 / R-20261219: descr_sounds_accents.txt, export_descr_sounds_prebattle.txt or a
        campaign's own descr_sounds_music_types.txt naming a faction the mod lacks (timurids, spain): 'Unknown
        faction', 'Wrong faction type' in the game's log. The check says it, line by line: with M2EX a note where the
        name is skipped, a problem for the speech file, which is read no further. Rome has no such files."""
        from campaign_editor.check import check_mod, sound_faction_problems
        write(os.path.join(self.data, "descr_sounds_accents.txt"),
              "accent Alpha\n\tfactions alpha, timurids\n\tfactions slave eastern\n")
        write(os.path.join(self.data, "export_descr_sounds_prebattle.txt"),
              "event\n\trelationship enemy spain\n\trelationship ally alpha\nend\n")
        mod = ModData(self.root)
        camp = os.path.dirname(mod.campaign_file("test", "descr_strat.txt"))
        write(os.path.join(camp, "descr_sounds_music_types.txt"), "music_type x\nfactions all\nfactions norway\n")
        self.assertEqual(sound_faction_problems(ModData(self.root), "test", ["alpha", "slave"]), [])
        write(os.path.join(self.data, "descr_religions.txt"), "religions\n{\n\tcatholic\n}\n")
        got = sound_faction_problems(ModData(self.root), "test", ["alpha", "slave"])
        self.assertEqual(len(got), 3)
        self.assertIn("timurids line 2", got[0])
        self.assertIn("spain line 2", got[1])
        self.assertIn("norway line 3", got[2])
        said = "faction(s) the mod does not have"
        for engine, faults in ((None, 3), ("M2EX.exe", 1)):
            if engine:
                write(os.path.join(self.root, engine), "")
            found = []
            text = check_mod(ModData(self.root), "test", found=found)
            bad = [m for m in found if said in m]
            self.assertEqual(len(bad), faults, bad)
            self.assertEqual(len([m for m in bad if "only up to the first such line" in m]), 1)
            self.assertEqual(sum(1 for x in str(text).splitlines() if "note:" in x and said in x), 3 - faults)

    def test_new_region_goes_into_the_campaign_s_own_music_file(self):
        """R-20261219: a campaign with its own descr_sounds_music_types.txt: a new region went only into base's
        copy - the campaign's stayed short ('wrong number of regions' in the game's log)."""
        from campaign_editor.regionedit import music_join
        mod = ModData(self.root)
        camp = os.path.dirname(mod.campaign_file("test", "descr_strat.txt"))
        own = os.path.join(camp, "descr_sounds_music_types.txt")
        base = os.path.join(self.data, "world", "maps", "base", "descr_sounds_music_types.txt")
        write(own, "music_type x\nregions A_R B_R\n")
        write(base, "music_type x\nregions Other_R\n")
        mod = ModData(self.root)
        plan = Plan(mod, "alpha", "alpha", {})
        music_join(plan, "C_R", "A_R", campaign="test")
        self.assertEqual(plan.edit(own).texts()[1], "regions A_R B_R C_R")
        self.assertNotIn(base, plan.files)

    def test_brought_building_lists_only_factions_the_mod_has(self):
        """R-20261216: a brought building's capability line named a faction of the other mod ('requires factions
        { teutonic_order, }' on a bonus): the game stopped reading export_descr_buildings.txt - 'Expected faction
        or culture type'. Names this mod lacks go out of every list; an empty list gets the brought faction."""
        from campaign_editor import packs
        src = self._src(SM + "\nfaction\t\tteutonic_order\nculture\t\teastern\n;;;;;;;;\n")
        write(os.path.join(self.sdata, "export_descr_buildings.txt"),
              "building hall\n{\n    levels hall_one\n    {\n        hall_one requires factions { alpha, }\n"
              "        {\n            capability\n            {\n"
              "                law_bonus bonus 1 requires factions { alpha, teutonic_order, }\n"
              "                trade_base_income_bonus bonus 1 requires factions { teutonic_order, }\n"
              "            }\n        }\n    }\n}\n")
        man, files = packs.collect_buildings(src, ["hall"])
        plan = Plan(ModData(self.root), "pack", "pack", {})
        packs.import_buildings(plan, man, files, ["alpha"])
        edb = "\n".join(plan.edit(ModData(self.root).find("export_descr_buildings.txt")).texts())
        self.assertNotIn("teutonic_order", edb)
        self.assertIn("law_bonus bonus 1 requires factions { alpha, }", edb)
        self.assertIn("trade_base_income_bonus bonus 1 requires factions { alpha, }", edb)

    def test_second_guild_building_is_not_built(self):
        """R-20261213-158BCF: buildings given to many towns at once put a second guild building into a town that had
        one - Medieval II stops at the campaign start: 'there is already a guild building here!'."""
        from campaign_editor import masstown as MT
        from campaign_editor.buildings import settlement_info
        from campaign_editor.strat import Strat
        from campaign_editor.textio import TextFile
        write(os.path.join(self.data, "export_descr_guilds.txt"),
              "Guild horse_guild\n    building equestrian\nGuild drill_guild\n    building practice_field\n")
        p = ModData(self.root).campaign_file("test", "descr_strat.txt")
        plan = Plan(ModData(self.root), "town", "B_R", {})
        MT.apply(plan, "test", {"build": {"B_R": ("equestrian", "stables")}})
        plan.apply()

        def built():
            text = TextFile.load(p).texts()
            st = Strat(TextFile.load(p)).settlement_of("B_R")
            return [c for c, _ in settlement_info(text[st.start:st.end])[1]]
        plan = Plan(ModData(self.root), "town", "B_R", {})
        MT.apply(plan, "test", {"build": {"B_R": ("practice_field", "practice_field")}})
        self.assertTrue(any("guild building" in w for _, w in plan.warnings), plan.warnings)
        plan.apply()
        self.assertEqual(built(), ["equestrian"])
        # taken out in the same Apply: the new guild building goes in
        plan = Plan(ModData(self.root), "town", "B_R", {})
        MT.apply(plan, "test", {"build": {"B_R": ("practice_field", "practice_field")},
                                "remove": {"B_R": "equestrian"}})
        plan.apply()
        self.assertEqual(built(), ["practice_field"])

    def test_czech_game_reads_its_language_folder(self):
        """R-20261212: Medieval II on Steam in Czech reads a mod's tables from data/text/czech and data/text, never
        from data/text/english: a brought faction's name written there was never read, and the faction select
        screen crashed on its tooltip. The editor reads (and so writes) the folders the game reads."""
        from campaign_editor import moddata
        steam = tempfile.mkdtemp()
        try:
            game = os.path.join(steam, "common", "Medieval II Total War")
            write(os.path.join(game, "medieval2.exe"), "x")
            write(os.path.join(steam, "appmanifest_4700.acf"), '"AppState"\n{\n\t"language"\t\t"czech"\n}\n')
            d = os.path.join(game, "data")
            write(os.path.join(d, "descr_sm_factions.txt"), SM)
            for sub in ("czech", "english"):
                write(os.path.join(d, "text", sub, "expanded.txt"), "x", utf16=True)
            moddata._LANGS.clear()
            self.assertEqual(moddata.game_language(d), "czech")
            write(os.path.join(steam, "appmanifest_4700.acf"), '"AppState"\n{\n\t"language"\t\t"english"\n}\n')
            moddata._LANGS.clear()
            self.assertIsNone(moddata.game_language(d))
        finally:
            moddata._LANGS.clear()
            shutil.rmtree(steam)


if __name__ == "__main__":
    unittest.main()
