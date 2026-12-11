# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""Fixes of 0.35.6: bringing units / buildings from another mod, battle_models.modeldb, deleting a unit."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.moddata import ModData                 # noqa: E402
from campaign_editor.plan import Plan                       # noqa: E402
from campaign_editor.minimod import write, make as make_minimod  # noqa: E402


def read(path):
    with open(path, encoding="latin-1") as fh:
        return fh.read()


class BringUnitsTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_brought_unit_eras_name_only_factions_of_this_mod(self):
        """A unit brought as new kept the other mod's 'era N' lines naming a faction this mod lacks - Medieval II
        stopped at loading ('Invalid ownership type'), and Check did not see it (it looked at ownership only)."""
        from campaign_editor import factionbring as FB
        from campaign_editor.units import edu_problems
        mod = ModData(self.root)
        edu = mod.file("edu")
        with open(edu, encoding="latin-1") as fh:
            text = fh.read()
        with tempfile.TemporaryDirectory() as src:
            shutil.copytree(self.root, src, dirs_exist_ok=True)
            write(os.path.join(src, "data", "export_descr_unit.txt"), text +
                  "\ntype\t\tknights\ndictionary\tknights\ncategory cavalry\nownership\tzz\n"
                  "era 0\tzz, barons, slave, ; the rebels too\nera 1\tbarons\n")
            self.assertTrue(any("barons" in p for p in edu_problems(
                ModData(src).load(ModData(src).file("edu")).texts(), [("zz", "eastern"), ("slave", "")])))
            plan = Plan(mod, "alpha", "beta", {})
            shared, brought, names = FB.bring_units(plan, ModData(src), "zz", "beta")
            self.assertEqual(shared, [])
            got = plan.edit(edu).texts()
            self.assertIn("era 0\tslave, beta, ; the rebels too", got)
            self.assertIn("era 1\tbeta", got)
            self.assertFalse([w for w in got if "barons" in w or w.startswith("era") and "zz" in w])

    def test_brought_unit_firing_a_projectile_nobody_has_is_refused(self):
        """A brought bombard fired grape_shot, which neither mod's projectile file had; the unit was still written
        (only a warning) and the game stopped at loading ('refers to non-existant projectile type')."""
        from campaign_editor import factionbring as FB
        mod = ModData(self.root)
        text = read(mod.file("edu"))
        write(os.path.join(mod.data, "descr_projectile_new.txt"), "projectile\tarrow\n")
        with tempfile.TemporaryDirectory() as src:
            shutil.copytree(self.root, src, dirs_exist_ok=True)
            unit = "\ntype\t\tbombard\ndictionary\tbombard\ncategory siege\nownership\tzz\n" \
                   "stat_pri\t 7, 0, %s, 120, 20, missile, artillery, piercing, none, 25, 1\n"
            write(os.path.join(src, "data", "export_descr_unit.txt"), text + unit % "grape_shot")
            plan = Plan(mod, "alpha", "beta", {})
            with self.assertRaises(ValueError) as e:
                FB.bring_units(plan, ModData(src), "zz", "beta")
            self.assertIn("bombard fires grape_shot", str(e.exception))
            write(os.path.join(src, "data", "export_descr_unit.txt"), text + unit % "Arrow")   # any case: known
            FB.bring_units(Plan(mod, "alpha", "beta", {}), ModData(src), "zz", "beta")


class DeleteUnitTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_delete_a_unit_takes_out_its_unit_limit_lines(self):
        """REX / M2EX's `unit_limit <unit> N` in export_descr_buildings.txt names the unit: deleting the unit takes
        the line out too (quoted or not), another unit's cap stays."""
        from campaign_editor import editors as E
        mod = ModData(self.root)
        edu_p, edb_p = mod.file("edu"), mod.file("edb")
        edu = mod.load(edu_p)
        first = E.unit_blocks(edu)[0]
        block = [edu.text(k) for k in range(first[1], first[2])]
        block = ["type             doomed unit" if E.tokens(l)[:1] == ["type"] else
                 "dictionary       doomed_unit" if E.tokens(l)[:1] == ["dictionary"] else l for l in block]
        write(edu_p, read(edu_p).rstrip("\n") + "\n\n" + "\n".join(block) + "\n")
        edb = read(edb_p).rstrip("\n")
        edb += '\n                unit_limit "doomed unit" 2 requires factions { alpha, }'
        edb += "\n                unit_limit Doomed_Unit_Other 2\n                unit_limit doomed_spearmen 2\n"
        write(edb_p, edb)
        plan = Plan(ModData(self.root), "z", "units", {})
        E.delete_unit(plan, "doomed unit")
        plan.apply()
        text = read(edb_p)
        self.assertNotIn('"doomed unit"', text)
        self.assertIn("unit_limit doomed_spearmen 2", text)
        self.assertEqual(E.unit_limit_of('unit_limit "a b" 3 ; x'), "a b")
        self.assertEqual(E.unit_limit_of("  unit_limit ab 3"), "ab")
        self.assertIsNone(E.unit_limit_of("recruit_pool x 1 1 1 0"))


if __name__ == "__main__":
    unittest.main()
