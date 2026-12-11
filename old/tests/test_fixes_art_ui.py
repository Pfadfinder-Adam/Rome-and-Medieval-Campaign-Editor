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

    def test_recolour_keeps_the_ground_under_the_men(self):
        """A green faction's unit picture: the grass the men stand on is green too. The other factions' copies are
        other renders (the grass differs a little at every pixel) but keep the grass's hue, while the faction's
        cloak changes hue with the faction: only the cloak is recoloured, the grass stays."""
        from PIL import Image
        from campaign_editor.recolour import masks
        green, red, blue = (40, 160, 40), (160, 40, 40), (40, 40, 160)
        w, h = 40, 20

        def picture(cloak, shift):
            im = Image.new("RGB", (w, h))
            for y in range(h):
                for x in range(w):
                    if x < w // 2:          # grass: stripes of light and dark green, moved a pixel in each render
                        im.putpixel((x, y), (50, 150, 40) if (x + shift) % 2 else (30, 100, 25))
                    else:
                        im.putpixel((x, y), cloak)
            return im
        im = picture(green, 0)
        others = [(picture(red, 1), (red, None)), (picture(blue, 1), (blue, None))]
        m = masks(im, (green, None), others)[0]
        self.assertEqual(m.getpixel((w - 5, h // 2)), 255)        # the cloak: the faction's colour
        grass = [m.getpixel((x, y)) for y in range(2, h - 2) for x in range(2, w // 2 - 3)]
        self.assertEqual(max(grass), 0)                          # the grass: kept

    def test_select_map_drawn_from_the_map_has_the_secondary_colour_line(self):
        """Draw from the map: the line round the faction's land is the faction's secondary colour, as the game draws
        it - not black or white."""
        from PIL import Image
        import io
        from campaign_editor import factionart as FA
        from campaign_editor.plan import Plan
        write(os.path.join(self.root, "data", "descr_sm_factions.txt"),
              SM.replace("red 4, green 5, blue 6", "red 10, green 220, blue 10"))
        mod = ModData(self.root)
        plan = Plan(mod, "edit", "alpha", {})
        self.assertTrue(FA.write_select_map(plan, "test", "alpha", ["A_R"], (200, 30, 30), from_map=True))
        target = FA.map_name(mod.campaign_dir("test"), "alpha")
        im = Image.open(io.BytesIO(plan.binaries[target])).convert("RGB")
        line = [c for c in im.getdata() if c[1] > 200 and c[0] < 40 and c[2] < 40]
        self.assertGreater(len(line), 50)

    def test_select_map_keeps_the_faction_land_inside_the_frame(self):
        """A mod whose select pictures show another part of the world: the drawn map is moved (and shrunk when it
        must be) so the faction's land lies inside the frame with room round it, not on its edge or under it."""
        from campaign_editor.factionart import select_view
        frame, inner, size = (2.0, 2.0, 10.0, 10.0), (10, 10, 110, 90), (100, 60)
        land = (80, 20, 95, 40)                   # tiles: far to the east, where the frame's window does not look
        sx, sy, dx, dy = select_view(frame, inner, land, size)
        left, right = land[0] * sx + dx, land[2] * sx + dx
        top, bottom = land[1] * sy + dy, land[3] * sy + dy
        self.assertGreaterEqual(left, inner[0] + 5)
        self.assertLessEqual(right, inner[2] - 5)
        self.assertGreaterEqual(top, inner[1])
        self.assertLessEqual(bottom, inner[3])
        # the map still fills the frame's window: no empty band beside it
        self.assertLessEqual(dx, inner[0])
        self.assertGreaterEqual(dx + size[0] * sx, inner[2])


if __name__ == "__main__":
    unittest.main()
