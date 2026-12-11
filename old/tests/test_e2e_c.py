# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""End-to-end checks of the map's functions: regions, towns, map size, terrain (tiny mods in a temp folder)."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.minimod import write, make as make_minimod  # noqa: E402
from campaign_editor.moddata import ModData                          # noqa: E402
from campaign_editor.plan import Plan                                # noqa: E402


class StaleMapCache(unittest.TestCase):
    """Any write that changes a file the game builds map.rwm from removes the map.rwm built from it - the original
    exes use a map.rwm they find and skip every map file (a region's resources, its rebels... never seen)."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="e2ec_")
        self.data = make_minimod(self.root)
        self.base = os.path.join(self.data, "world", "maps", "base")
        self.camp = os.path.join(self.data, "world", "maps", "campaign", "test")
        self.other = os.path.join(self.data, "world", "maps", "campaign", "other")
        write(os.path.join(self.base, "descr_terrain.txt"), "dimensions\n{\n\twidth 9\n\theight 9\n}\n")
        write(os.path.join(self.base, "map_climates.tga"), "x")
        for d in (self.base, self.camp, self.other):
            write(os.path.join(d, "map.rwm"), "built")
        write(os.path.join(self.other, "map_climates.tga"), "own")      # a campaign with its own climates

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _rwm(self, d):
        return os.path.exists(os.path.join(d, "map.rwm"))

    def test_region_resources_changed_remove_the_campaigns_map_rwm(self):
        from campaign_editor.resources import set_region_tags
        mod = ModData(self.data)
        plan = Plan(mod, "map", "map", {})
        set_region_tags(plan, "test", {"A_R": "wine, iron"})
        plan.apply()
        self.assertFalse(self._rwm(self.camp))       # its descr_regions lies there
        self.assertTrue(self._rwm(self.base))        # built from the base folder's own files: still good
        self.assertTrue(self._rwm(self.other))

    def test_a_base_layer_changed_removes_the_maps_built_from_it(self):
        mod = ModData(self.data)
        plan = Plan(mod, "map", "map", {})
        plan.binary(os.path.join(self.base, "map_climates.tga"), b"changed")
        plan.apply()
        self.assertFalse(self._rwm(self.base))
        self.assertFalse(self._rwm(self.camp))       # reads the base climates
        self.assertTrue(self._rwm(self.other))       # has climates of its own

    def test_a_text_that_is_no_map_file_keeps_map_rwm(self):
        mod = ModData(self.data)
        plan = Plan(mod, "map", "map", {})
        f = plan.edit(os.path.join(self.camp, "descr_win_conditions.txt"))
        f.raw.append(f.make("take_regions 12"))
        plan.apply()
        self.assertTrue(self._rwm(self.camp))
        self.assertTrue(self._rwm(self.base))


class TerrainBrushBox(unittest.TestCase):
    def test_an_empty_brush_box_keeps_the_last_size(self):
        """The Terrain tab's brush / strength box emptied (or a letter typed) while painting: the stroke goes on
        with the last good size, no 'expected integer' fault."""
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        try:
            from campaign_editor.gui_terrain import KeptInt
            v = KeptInt(root, value=3)
            self.assertEqual(v.get(), 3)
            v.set(7)
            self.assertEqual(v.get(), 7)
            root.setvar(str(v), "")
            self.assertEqual(v.get(), 7)
            root.setvar(str(v), "a")
            self.assertEqual(v.get(), 7)
            root.setvar(str(v), "5")
            self.assertEqual(v.get(), 5)
        finally:
            root.destroy()


class TerrainLevelBox(unittest.TestCase):
    def test_an_empty_level_box_keeps_the_last_height(self):
        """The Heights brush's 'Level' box emptied (or a letter typed) while painting: the stroke goes on with the
        last good height, no 'expected integer' fault."""
        import tkinter as tk
        from types import SimpleNamespace
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        try:
            from campaign_editor.gui_terrain import TerrainEditor
            app = SimpleNamespace(mod=None, status=tk.StringVar(root), v_campaign=tk.StringVar(root))
            te = TerrainEditor(root, app)
            te.v_level.set(60)
            self.assertEqual(te.v_level.get(), 60)
            root.setvar(str(te.v_level), "")
            self.assertEqual(te.v_level.get(), 60)
            root.setvar(str(te.v_level), "x")
            self.assertEqual(te.v_level.get(), 60)
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
