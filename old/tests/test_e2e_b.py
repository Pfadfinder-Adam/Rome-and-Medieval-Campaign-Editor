# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""End-to-end fixes of the faction windows (New faction, From another mod, the faction's own windows), each on a tiny
synthetic mod."""

import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.minimod import make as make_minimod, write   # noqa: E402
from campaign_editor.moddata import ModData                         # noqa: E402
from campaign_editor.plan import Plan                               # noqa: E402

HAVE_PIL = importlib.util.find_spec("PIL") is not None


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

    @unittest.skipUnless(HAVE_PIL, "Pillow is not installed")
    def test_faction_brought_into_a_campaign_gets_its_select_map(self):
        """A faction of the mod brought into a campaign it is not in (New faction with its own internal name) had no
        map_<faction>.tga there: the faction-select screen showed the game's stand-in for it. Its select map is drawn
        from the towns it is given; a map the campaign has for it already stays."""
        from campaign_editor.build import build
        from campaign_editor.strat import Strat
        from campaign_editor.textio import TextFile
        opts = {"start": {"regions": ["B_R"], "leader": {"name": "Boris"}}}
        mod = ModData(self.root)
        build(mod, "test", "alpha", "beta", opts).apply()
        strat = mod.campaign_file("test", "descr_strat.txt")
        f = TextFile.load(strat)
        fb = Strat(f).faction("beta")
        lines = f.texts()
        with open(strat, "w", encoding="latin-1", newline="") as fh:     # beta taken out of the campaign again
            fh.write("".join(l + "\r\n" for l in lines[:fb.start] + lines[fb.end:]))
        mp = mod.in_campaign("test", "map_beta.tga")
        self.assertIsNotNone(mp)
        with open(mp, "rb") as fh:
            kept = fh.read()
        plan = build(ModData(self.root), "test", "alpha", "beta", opts)     # its map there: left as it is
        self.assertNotIn(os.path.normcase(mp), {os.path.normcase(p) for p in plan.binaries})
        os.remove(mp)
        plan = build(ModData(self.root), "test", "alpha", "beta", opts)
        plan.apply()
        mp = ModData(self.root).in_campaign("test", "map_beta.tga")
        self.assertIsNotNone(mp, plan.report())
        with open(mp, "rb") as fh:
            self.assertNotEqual(fh.read(), b"")
        self.assertTrue(kept)

    def test_medieval2_edit_keeps_a_faction_tooltip_string(self):
        """Medieval II's Edit faction greys the short description box (its texts have no {FACTION_DESCR} tooltip) and
        sends it empty: an Apply that changed nothing of it wiped a {FACTION_DESCR} string the mod has (vanilla's
        {NORMANS_DESCR}). An empty greyed box leaves the string as it is; Rome's box still writes what is typed."""
        from campaign_editor.edit import edit, read_faction
        table = ModData(self.root).find("text/expanded_bi.txt")
        self.assertEqual(read_faction(ModData(self.root), "test", "alpha").get("description"), "Alphans ride")
        plan = edit(ModData(self.root), "test", "alpha", {"description": "Typed words"})   # Rome: written
        self.assertIn(table, plan.files)
        write(os.path.join(self.data, "descr_religions.txt"), "religions\n{\n    catholic\n}\n")
        plan = edit(ModData(self.root), "test", "alpha", {"description": ""})
        self.assertNotIn(table, plan.files)
        plan = edit(ModData(self.root), "test", "alpha", {"description": "Typed words"})
        self.assertTrue(any("{ALPHA_DESCR}" in x and "Typed words" in x for x in plan.files[table].texts()))


if __name__ == "__main__":
    unittest.main()
