# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""Fixes of faction pictures, colours, the 3D viewer, voices and settings windows (on the tiny synthetic mod)."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.minimod import SM, write, make as make_minimod  # noqa: E402
from campaign_editor.moddata import ModData                          # noqa: E402

# Barbarian Invasion's Goths: the second comma left out of the primary colour line
SM_NO_COMMA = SM.replace("primary_colour\t\tred 1, green 2, blue 3", "primary_colour\t\tred 247, green 73 blue 2") \
    .replace("secondary_colour\t\tred 4, green 5, blue 6", "secondary_colour\t\tred 9 green 8, blue 7")


class ArtUiTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)

    def tearDown(self):
        shutil.rmtree(self.root)

    def _no_comma(self):
        write(os.path.join(self.root, "data", "descr_sm_factions.txt"), SM_NO_COMMA)
        return ModData(self.root)

    def test_colour_without_a_comma_is_read_everywhere(self):
        """A colour line with a comma left out ('red 247, green 73 blue 2', Barbarian Invasion's Goths) is the
        game's colour too: every reader takes it, none falls back to a stand-in colour."""
        from campaign_editor import edit, mapdata, mapnet, recolour, traces
        mod = self._no_comma()
        self.assertEqual(recolour.faction_colours(mod)["alpha"], ((247, 73, 2), (9, 8, 7)))
        self.assertEqual(mapnet.faction_colours(mod)["alpha"], ((247, 73, 2), (9, 8, 7)))
        self.assertEqual(mapdata.faction_colours(mod)["alpha"], (247, 73, 2))
        self.assertEqual(traces.sm_blocks(mod)["alpha"]["primary_colour"], (247, 73, 2))
        now = edit.read_faction(mod, "test", "alpha")
        self.assertEqual((now["primary_colour"], now["secondary_colour"]), ((247, 73, 2), (9, 8, 7)))

    def test_colour_without_a_comma_is_changed_by_an_edit(self):
        """Edit faction with a new colour: the line without its comma is rewritten, not left as it was."""
        from campaign_editor.edit import set_faction_colours
        from campaign_editor.plan import Plan
        mod = self._no_comma()
        plan = Plan(mod, "edit", "alpha", {})
        set_faction_colours(plan, "alpha", (10, 20, 30), (40, 50, 60))
        text = "\n".join(plan.files[mod.file("sm_factions")].texts())
        self.assertIn("red 10, green 20, blue 30", text)
        self.assertIn("red 40, green 50, blue 60", text)
        self.assertNotIn("247", text)


if __name__ == "__main__":
    unittest.main()
