# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Bring a faction from another mod: the fixes of what the game read wrongly after it (tiny mods in a temp folder)."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.minimod import NAMES, SM, make as make_minimod, write   # noqa: E402
from campaign_editor.moddata import ModData                         # noqa: E402
from campaign_editor.plan import Plan                               # noqa: E402


class BringFactionFixesTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)
        self.data = os.path.join(self.root, "data")
        self.src = tempfile.mkdtemp()
        self.sdata = os.path.join(self.src, "data")
        os.makedirs(self.sdata)

    def tearDown(self):
        shutil.rmtree(self.root)
        shutil.rmtree(self.src)

    def test_battle_model_lines_go_among_their_own_kind(self):
        """Rome: the brought faction's model_sprite line was put among the texture lines of descr_model_battle.txt
        (all its lines in the place of the frame's first copy) - the game closed before its menu. Each line goes
        after the block's last line of its own kind."""
        from campaign_editor import factionbring as FB
        block = ("type\t\tpike\nskeleton\tfs_spear\n%s"
                 "model_flexi_m\tdata/models_unit/pike.cas, max\n%smodel_tri\t400, 0.5f, 0.5f, 0.5f\n\n")
        mine_tex = "texture\talpha, data/models_unit/textures/pike_alpha.tga\n"
        mine_spr = "model_sprite\talpha, 60.0, data/sprites/alpha_pike_sprite.spr\n"
        for copies in (True, False):                    # the frame's copies for the new faction there, or none
            tex = mine_tex + ("texture\tbeta, data/models_unit/textures/pike_alpha.tga\n" if copies else "")
            spr = mine_spr + ("model_sprite\tbeta, 60.0, data/sprites/alpha_pike_sprite.spr\n" if copies else "")
            write(os.path.join(self.data, "descr_model_battle.txt"), block % (tex, spr))
            write(os.path.join(self.sdata, "descr_sm_factions.txt"), "faction\tzz\nculture\teastern\n")
            write(os.path.join(self.sdata, "descr_model_battle.txt"), block % (
                "texture\tzz, data/models_unit/textures/pike_zz.tga\n",
                "model_sprite\tzz, 60.0, data/sprites/zz_pike_sprite.spr\n"))
            mod = ModData(self.root)
            plan = Plan(mod, "alpha", "beta", {})
            self.assertEqual(FB.bring_battle_textures(plan, ModData(self.src), "zz", "beta"), 1)
            got = [x for x in plan.edit(mod.file("model_battle")).texts() if x.strip()]
            self.assertEqual(got, [
                "type\t\tpike", "skeleton\tfs_spear",
                "texture\talpha, data/models_unit/textures/pike_alpha.tga",
                "texture\tbeta, data/models_unit/textures/pike_zz.tga",
                "model_flexi_m\tdata/models_unit/pike.cas, max",
                "model_sprite\talpha, 60.0, data/sprites/alpha_pike_sprite.spr",
                "model_sprite\tbeta, 60.0, data/sprites/zz_pike_sprite.spr",
                "model_tri\t400, 0.5f, 0.5f, 0.5f"])

    def test_brought_symbol_brings_the_texture_it_names(self):
        """A brought faction's 3D campaign-map symbol (.cas) came without the texture named inside it - the game
        stopped as the campaign loaded ('Failed to find texture'). The texture comes along from the other mod."""
        from campaign_editor import factionbring as FB
        write(os.path.join(self.data, "descr_sm_factions.txt"), SM.replace(
            "culture\t\teastern\n", "culture\t\teastern\nsymbol\t\tmodels_strat/symbol_gaul.CAS\n", 1))
        write(os.path.join(self.sdata, "descr_sm_factions.txt"), SM.replace(
            "faction\t\talpha\nculture\t\teastern\n", "faction\t\tceltsx\nculture\t\teastern\n"
            "symbol\t\tmodels_strat/symbol_celts.CAS\n", 1))
        os.makedirs(os.path.join(self.sdata, "models_strat", "textures"))
        with open(os.path.join(self.sdata, "models_strat", "symbol_celts.CAS"), "wb") as fh:
            fh.write(b"\x00\x01\x1btextures\\symbol_celts.tga\x00\x02\x00")
        write(os.path.join(self.sdata, "models_strat", "textures", "symbol_celts.tga.dds"), "dds")
        mod = ModData(self.root)
        plan = Plan(mod, "alpha", "alpha", {})
        FB.bring_sm_files(plan, ModData(self.src), "celtsx", "alpha")
        self.assertEqual(sorted(os.path.relpath(b, self.data).replace("\\", "/") for _, b in plan.copies),
                         ["models_strat/symbol_celts.CAS", "models_strat/textures/symbol_celts.tga.dds"])

    def test_brought_family_keeps_only_traits_this_mod_defines(self):
        """Barbarian Invasion's Goths brought into Rome: the leader's traits line kept Christian / Pagan, which
        Rome's traits file lacks - the game stopped at loading ('Could not find Christian in traits database'). A
        trait this mod does not define is left out of the brought family's lines, said in the warnings."""
        from campaign_editor import factionbring as FB
        shutil.rmtree(self.src)
        shutil.copytree(self.root, self.src)
        sp = ModData(self.src).campaign_file("test", "descr_strat.txt")
        with open(sp, encoding="latin-1") as fh:
            text = fh.read()
        write(sp, text.replace("x 1, y 1\narmy\n", "x 1, y 1\ntraits GoodCommander 2 , Christian 1 , Pagan 1\n"
                               "ancillaries priest\narmy\n", 1))
        write(os.path.join(self.data, "export_descr_character_traits.txt"),
              "Trait GoodCommander\n    Characters family\n\nTrait BadCommander\n    Characters family\n")
        mod = ModData(self.root)
        plan = Plan(mod, "alpha", "beta", {})
        got = FB.start_of(plan, ModData(self.src), "test", "alpha", "beta", {})
        rest = got["family"]["men"][0]["rest"]
        self.assertEqual(rest, ["traits GoodCommander 2", "ancillaries priest"])
        self.assertTrue(any("Christian, Pagan" in m for _, m in plan.warnings))
        self.assertEqual(FB.keep_known_traits("traits Pagan 1", {"goodcommander"}), (None, ["Pagan"]))
        os.remove(os.path.join(self.data, "export_descr_character_traits.txt"))   # no file to check against: kept
        plan = Plan(ModData(self.root), "alpha", "beta", {})
        got = FB.start_of(plan, ModData(self.src), "test", "alpha", "beta", {})
        self.assertIn("traits GoodCommander 2 , Christian 1 , Pagan 1", got["family"]["men"][0]["rest"])

    def test_captain_named_like_a_child_on_the_tree_is_the_one_renamed(self):
        """A brought faction: a captain joining with a town had the name of a child on its family tree - the child
        (its record after every character) was renamed and lost its place on the tree. The one off the tree is
        renamed."""
        from campaign_editor.strat import Strat, fix_names
        write(os.path.join(self.data, "descr_names.txt"), NAMES.replace("\t\tBoris\n", "\t\tBoris\n\t\tCyrus\n", 1))
        mod = ModData(self.root)
        sp = mod.campaign_file("test", "descr_strat.txt")
        plan = Plan(mod, "alpha", "alpha", {})
        f = plan.edit(sp)
        before = Strat(f)
        at = next(i for i in range(len(f)) if f.text(i).startswith("unit\t\talpha general")) + 1
        f.insert(at, ["", "character\tBoris, general, age 30, , x 2, y 2", "army",
                      "unit\t\talpha general\t\texp 1 armour 0 weapon_lvl 0", "",
                      "character_record\tBoris, male, age 10, alive, never_a_leader",
                      "relative\tAaron Alphid, Anna, Boris, end"])
        fix_names(plan, sp, before)
        got = f.texts()
        self.assertIn("character_record\tBoris, male, age 10, alive, never_a_leader", got)
        self.assertIn("relative\tAaron Alphid, Anna, Boris, end", got)
        self.assertNotIn("character\tBoris, general, age 30, , x 2, y 2", got)
        self.assertIn("character\tCyrus, general, age 30, , x 2, y 2", got)

    def _src_like_this(self, sm):
        shutil.rmtree(self.src)
        shutil.copytree(self.root, self.src)
        write(os.path.join(self.sdata, "descr_sm_factions.txt"), sm)
        return ModData(self.src)

    def test_brought_chains_bring_the_chains_they_require(self):
        """A brought faction's own building chain came without the chains its levels require (building_present) -
        this mod lacks them, so it could never be built. The required chains come along (and what they need)."""
        from campaign_editor import factionbring as FB
        chain = ("building %s\n{\n    levels %s\n    {\n        %s city requires %s\n        {\n"
                 "            construction  1\n        }\n    }\n}\n")
        write(os.path.join(self.data, "export_descr_buildings.txt"),
              chain % ("barracks", "muster", "muster", "factions { alpha, }"))
        src = self._src_like_this("faction\t\tzz\nculture\t\teastern\n;;;;\n\nfaction\t\tslave\n"
                                  "culture\t\tbarbarian\n;;;;\n")
        write(os.path.join(self.sdata, "export_descr_buildings.txt"),
              chain % ("barracks", "muster", "muster", "factions { zz, }") +
              chain % ("zz_court", "llys", "llys", "factions { zz, } and building_present_min_level hall_x hall") +
              chain % ("hall_x", "hall", "hall", "factions { slave, } and building_present well") +
              chain % ("well", "well", "well", "factions { slave, }") +
              chain % ("unused", "unused", "unused", "factions { slave, }"))
        mod = ModData(self.root)
        plan = Plan(mod, "alpha", "beta", {})
        plan.edit(mod.file("sm_factions")).insert(0, ["faction\t\tbeta", "culture\t\teastern", ";;;;", ""])
        _, brought = FB.bring_buildings(plan, src, "zz", "beta", {})
        self.assertEqual(brought, ["zz_court", "hall_x", "well"])
        got = "\n".join(plan.edit(mod.file("edb")).texts())
        for c in ("building zz_court", "building hall_x", "building well"):
            self.assertIn(c, got)
        self.assertNotIn("building unused", got)

    def test_brought_agents_and_generals_wear_their_own_cards(self):
        """A brought faction's general's / diplomat's / admiral's cards on the campaign map and its agents' recruit
        pictures were its frame's: they are its own from the other mod now (its frame's where it has none)."""
        from campaign_editor import factionbring as FB
        from campaign_editor import stratmodels as SM
        cultures = ("culture\t\teastern\n{\nvillage\n{\n\tcard\tdata/ui/x.tga\n}\n}\n"
                    "spy\t\tspy.tga\t\tspy_info.tga\t\t%s\t350\t1\t1\n"
                    "diplomat\tdiplomat.tga\tdiplomat_info.tga\tdiplomat.tga\t250\t1\t1\n")
        write(os.path.join(self.data, "descr_cultures.txt"), cultures % "spy.tga")
        write(os.path.join(self.data, "ui", "units", "alpha", "diplomat.tga"), "ALPHA DIPLOMAT")
        write(os.path.join(self.data, "ui", "units", "alpha", "spy.tga"), "ALPHA SPY")
        src = self._src_like_this("faction\t\tzz\nculture\t\teastern\n;;;;\n")
        write(os.path.join(self.sdata, "descr_cultures.txt"), cultures % "spy_card.tga")
        write(os.path.join(self.sdata, "ui", "units", "zz", "spy_card.tga"), "ZZ SPY")
        write(os.path.join(self.sdata, "ui", "units", "zz", "catholic_spy_card.tga"), "ZZ CATHOLIC SPY")
        write(os.path.join(self.sdata, "ui", "unit_info", "zz", "spy_info.tga"), "ZZ SPY INFO")
        mod = ModData(self.root)
        plan = Plan(mod, "alpha", "beta", {})
        plan.edit(mod.file("sm_factions")).insert(0, ["faction\t\tbeta", "culture\t\teastern", ";;;;", ""])
        self.assertEqual(FB.bring_agent_cards(plan, src, "zz", "beta"), 4)
        got = {os.path.relpath(b, self.data).replace("\\", "/"): os.path.relpath(a, self.src).replace("\\", "/")
               for a, b in plan.copies}
        self.assertEqual(got, {"ui/units/beta/spy.tga": "data/ui/units/zz/spy_card.tga",
                               "ui/units/beta/catholic_spy.tga": "data/ui/units/zz/catholic_spy_card.tga",
                               "ui/unit_info/beta/spy_info.tga": "data/ui/unit_info/zz/spy_info.tga",
                               "ui/units/beta/diplomat.tga": os.path.relpath(
                                   os.path.join(self.data, "ui", "units", "alpha", "diplomat.tga"),
                                   self.src).replace("\\", "/")})     # '/' as 'got' has it (Windows: '\\')
        # the general's card on the campaign map: the brought faction's own, its entry split from the frame's
        write(os.path.join(self.data, "descr_character.txt"),
              "type\t\tgeneral\nwage_base\t0\n\nfaction\t\talpha, beta\ndictionary\t15\n"
              "strat_card\t\tdata/ui/alpha_card.tga\nstrat_model\tgeneral\n")
        write(os.path.join(self.sdata, "descr_character.txt"),
              "type\t\tgeneral\nwage_base\t0\n\nfaction\t\tzz\ndictionary\t15\n"
              "strat_card\t\tbi/data/ui/zz_card.tga\nstrat_model\tgeneral\n")
        write(os.path.join(self.sdata, "ui", "zz_card.tga"), "ZZ CARD")
        mod = ModData(self.root)
        plan = Plan(mod, "alpha", "beta", {})
        sf = src.load(src.file("character"))
        e = SM._entries(sf)[0]
        self.assertEqual(FB._bring_strat_card(plan, src, sf, e, "general", "beta"), 1)
        got = [x for x in plan.edit(mod.file("character")).texts() if x.strip()]
        self.assertEqual(got[got.index("faction\t\talpha"):], [
            "faction\t\talpha", "dictionary\t15", "strat_card\t\tdata/ui/alpha_card.tga", "strat_model\tgeneral",
            "faction\t\tbeta", "dictionary\t15", "strat_card\t\tdata/ui/zz_card.tga", "strat_model\tgeneral"])
        self.assertEqual([os.path.relpath(b, self.data).replace("\\", "/") for _, b in plan.copies], ["ui/zz_card.tga"])

    def test_brought_rome_faction_brings_its_townsfolk(self):
        """Rome: a brought faction's towns were walked in battle by its frame's townsfolk (descr_lbc_db.txt - the
        Goths had Romans). Its own come in place of the frame's copy, a battle model this mod lacks brought with its
        files, one neither mod has left out (said)."""
        from campaign_editor import factionbring as FB
        lbc = "faction alpha\nmodel roman_peasant\t\t\t 40\nmodel roman_female_peasant   60\n\n%s"
        write(os.path.join(self.data, "descr_lbc_db.txt"),
              lbc % "faction beta\nmodel roman_peasant\t\t\t 40\nmodel roman_female_peasant   60\n\n")
        dmb = ("type\t\t%s\nskeleton\tfs_peasant\nindiv_range\t40\n"
               "texture\t\tdata/models_unit/textures/%s.tga\nmodel_flexi_m\tdata/models_unit/%s.cas, max\n"
               "model_tri\t\t400, 0.5f, 0.5f, 0.5f\n\n")
        write(os.path.join(self.data, "descr_model_battle.txt"),
              "".join(dmb % (m, m, m) for m in ("roman_peasant", "roman_female_peasant")))
        self._src_like_this("faction\t\tzz\nculture\t\tbarbarian\n;;;;\n")
        write(os.path.join(self.sdata, "descr_lbc_db.txt"),
              "faction zz\nmodel barb_peasant\t 30\nmodel roman_female_peasant 60\nmodel ghost_peasant 10\n")
        write(os.path.join(self.sdata, "descr_model_battle.txt"),
              "".join(dmb % (m, m, m) for m in ("roman_peasant", "roman_female_peasant", "barb_peasant")))
        write(os.path.join(self.sdata, "models_unit", "barb_peasant.cas"), "cas")
        write(os.path.join(self.sdata, "models_unit", "textures", "barb_peasant.tga.dds"), "dds")
        mod = ModData(self.root)
        plan = Plan(mod, "alpha", "beta", {})
        got = FB.bring_townsfolk(plan, ModData(self.src), "zz", "beta")
        self.assertEqual(got, ["model barb_peasant\t 30", "model roman_female_peasant 60"])
        lines = plan.edit(mod.file("lbc_db")).texts()
        self.assertEqual(lines[lines.index("faction beta"):lines.index("faction beta") + 4],
                         ["faction beta", "model barb_peasant\t 30", "model roman_female_peasant 60", ""])
        self.assertIn("model roman_peasant\t\t\t 40", lines)                     # the frame's own stay
        self.assertIn("type\t\tbarb_peasant", plan.edit(mod.file("model_battle")).texts())
        self.assertIn("models_unit/barb_peasant.cas",
                      [os.path.relpath(b, self.data).replace("\\", "/") for b in plan.binaries])
        self.assertTrue(any("ghost_peasant" in m for _, m in plan.warnings))

    def test_brought_faction_select_map_lit_on_its_towns(self):
        """A brought faction's faction-select map showed no land even when it was given towns (a stand-in of the
        map with nothing lit took the place of the drawing). Its own land is lit now; a picture of its own wins."""
        try:
            from PIL import Image, ImageChops
        except ImportError:
            self.skipTest("no Pillow")
        from campaign_editor import factionart as FA
        from campaign_editor import factionbring as FB
        from campaign_editor.build import build
        shutil.rmtree(self.src)
        shutil.copytree(self.root, self.src)
        mod = ModData(self.root)
        bring = {"src": self.sdata, "faction": "alpha", "campaign": "test"}
        plan = build(mod, "test", "alpha", "beta", {"bring": bring, "start": {"regions": ["B_R"],
                                                                                "leader": {"name": "Boris"}}})
        target = os.path.join(mod.campaign_dir("test"), "map_beta.tga")
        self.assertIn(target, plan.binaries)
        self.assertNotIn(target, [b for _, b in plan.copies])
        self.assertTrue(any("select map drawn" in m and "1 region(s)" in m for _, m in plan.notes))
        self.assertFalse(any("no land lit" in m for _, m in plan.notes))
        # without the Art copy it is drawn on the spot, its towns lit; a picture of its own given wins
        plan = Plan(mod, "alpha", "beta", {"copy_art": False, "start": {"regions": ["B_R"]}})
        path = FB.own_select_map(plan, "test", "beta")
        bare = FA.map_drawing(mod, "test", [], (128, 128, 128))
        with Image.open(path) as im:
            self.assertIsNotNone(ImageChops.difference(im.convert("RGB"), bare.convert("RGB")).getbbox())
        mine = os.path.relpath(target, mod.data).replace(os.sep, "/")
        plan = Plan(mod, "alpha", "beta", {"copy_art": False, "art": {mine: "/x/own.png"}})
        self.assertIsNone(FB.own_select_map(plan, "test", "beta"))
        self.assertEqual(plan.opts["art"][mine], "/x/own.png")

    def test_bring_apply_says_the_step_it_is_on(self):
        """Bring a faction: Apply ran for minutes with nothing shown. Each step of the bring is said (the window puts
        it on its status line); the costly stand-in drawing of the select map is gone (see the select-map test)."""
        from types import SimpleNamespace
        from unittest import mock
        from campaign_editor import factionbring as FB
        mod = SimpleNamespace(factions=lambda: [("alpha", "c")], file=lambda k: None)
        plan = SimpleNamespace(new="beta", template="alpha", mod=mod, opts={"copy_art": False, "names": {"x": 1}},
                               note=lambda f, m: None, warn=lambda f, m: None, edit=lambda p: None)
        names = ("own_culture", "bring_units", "recruit_owned", "bring_battle_textures", "bring_buildings",
                 "bring_texts", "bring_cards", "bring_agent_cards", "start_of", "bring_sm_files", "bring_sm_ways",
                 "bring_horde", "own_select_map", "bring_names", "bring_characters", "bring_figures", "bring_townsfolk")
        stubs = {n: (lambda *a: ([], [], {})) if n == "bring_units" else (lambda *a: None) for n in names}
        said = []
        with mock.patch.multiple(FB, **stubs), mock.patch("campaign_editor.moddata.ModData", lambda p: mod), \
                mock.patch("campaign_editor.packs.game_kind", lambda m: "rome"), \
                mock.patch.object(FB, "progress", said.append):
            FB.overlay(plan, "test", {"src": "/x/data", "faction": "zz"})
        self.assertIn("its units, with their models and cards", said)
        self.assertIn("its buildings", said)
        self.assertEqual(said[-1], "its townsfolk")
        self.assertIsNone(FB.progress)                                     # nothing said when nobody listens
        FB._step("quiet")


if __name__ == "__main__":
    unittest.main()
