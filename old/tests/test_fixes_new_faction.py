# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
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


if __name__ == "__main__":
    unittest.main()
