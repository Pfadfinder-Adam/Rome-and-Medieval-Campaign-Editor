# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""Fixes of New Faction, Edit Faction and the town window, each on a tiny synthetic mod."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.moddata import ModData                 # noqa: E402
from campaign_editor.plan import Plan                       # noqa: E402
from campaign_editor.strat import Strat                     # noqa: E402
from campaign_editor.textio import TextFile                 # noqa: E402
from campaign_editor.minimod import make as make_minimod  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
