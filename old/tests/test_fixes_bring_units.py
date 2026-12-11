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
        write(edu_p, open(edu_p, encoding="latin-1").read().rstrip("\n") + "\n\n" + "\n".join(block) + "\n")
        edb = open(edb_p, encoding="latin-1").read().rstrip("\n")
        edb += '\n                unit_limit "doomed unit" 2 requires factions { alpha, }'
        edb += "\n                unit_limit Doomed_Unit_Other 2\n                unit_limit doomed_spearmen 2\n"
        write(edb_p, edb)
        plan = Plan(ModData(self.root), "z", "units", {})
        E.delete_unit(plan, "doomed unit")
        plan.apply()
        text = open(edb_p, encoding="latin-1").read()
        self.assertNotIn('"doomed unit"', text)
        self.assertIn("unit_limit doomed_spearmen 2", text)
        self.assertEqual(E.unit_limit_of('unit_limit "a b" 3 ; x'), "a b")
        self.assertEqual(E.unit_limit_of("  unit_limit ab 3"), "ab")
        self.assertIsNone(E.unit_limit_of("recruit_pool x 1 1 1 0"))


if __name__ == "__main__":
    unittest.main()
