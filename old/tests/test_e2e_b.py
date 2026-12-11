# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""End-to-end fixes of the faction windows (New faction, From another mod, the faction's own windows), each on a tiny
synthetic mod."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.minimod import make as make_minimod, write   # noqa: E402
from campaign_editor.moddata import ModData                         # noqa: E402
from campaign_editor.plan import Plan                               # noqa: E402


class FactionE2EFixesTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)
        self.data = os.path.join(self.root, "data")
        self.src = tempfile.mkdtemp()
        shutil.rmtree(self.src)
        shutil.copytree(self.root, self.src)
        self.sdata = os.path.join(self.src, "data")

    def tearDown(self):
        shutil.rmtree(self.root)
        shutil.rmtree(self.src)

    def test_brought_faction_gets_the_culture_pictures_this_mod_lacks(self):
        """A culture this mod has but never plays (Medieval II's mesoamerican: no event pictures, no fort icon) left
        a brought faction of it with pictures the game could not find. The other mod's ui/<culture>/ pictures this
        mod lacks come along; the ones this mod has stay its own; building cards only of levels this mod has."""
        from campaign_editor import factionbring as FB
        mod = ModData(self.root)
        culture = mod.culture("alpha")
        mine = os.path.join(self.data, "ui", culture, "eventpics")
        os.makedirs(mine)
        write(os.path.join(mine, "famine.tga"), "mine")
        theirs = os.path.join(self.sdata, "ui", culture)
        for rel, text in (("eventpics/famine.tga", "theirs"), ("eventpics/plague.tga", "theirs"),
                          ("#fort.tga", "fort"), ("buildings/#%s_nowhere_level.tga" % culture, "card")):
            write(os.path.join(theirs, *rel.split("/")), text)
        plan = Plan(mod, "alpha", "beta", {})
        self.assertEqual(FB.bring_culture_pictures(plan, ModData(self.src), "alpha"), 2)
        got = sorted(os.path.relpath(d, self.data).replace("\\", "/") for _, d in plan.copies)
        self.assertEqual(got, ["ui/%s/#fort.tga" % culture, "ui/%s/eventpics/plague.tga" % culture])
        plan = Plan(mod, "alpha", "beta", {})                # a culture this mod lacks: nothing (the frame's is kept)
        write(os.path.join(self.sdata, "descr_sm_factions.txt"), "faction\tzz\nculture\tnowhere_culture\n")
        self.assertEqual(FB.bring_culture_pictures(plan, ModData(self.src), "zz"), 0)
        self.assertEqual(plan.copies, [])


if __name__ == "__main__":
    unittest.main()
