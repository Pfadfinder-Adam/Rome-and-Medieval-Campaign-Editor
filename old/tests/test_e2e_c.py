# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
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


class OwnMapOfAnotherCampaign(unittest.TestCase):
    """A second campaign reading the same descr_regions.txt (world/maps/base's) but with its own map_regions.tga -
    vanilla Medieval II's norman_prologue beside its imperial_campaign."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="e2ec_")
        self.data = make_minimod(self.root)
        maps = os.path.join(self.data, "world", "maps")
        self.camp = os.path.join(maps, "campaign", "test")
        self.other = os.path.join(maps, "campaign", "other")
        self.base = os.path.join(maps, "base")
        os.makedirs(self.other)
        os.makedirs(self.base)
        shutil.move(os.path.join(self.camp, "descr_regions.txt"), os.path.join(self.base, "descr_regions.txt"))
        for n in ("descr_strat.txt", "map_regions.tga"):
            shutil.copy(os.path.join(self.camp, n), os.path.join(self.other, n))
        write(os.path.join(self.base, "descr_terrain.txt"), "dimensions\n{\n\twidth 4\n\theight 4\n}\n")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_a_deleted_region_leaves_the_other_campaigns_own_map_too(self):
        """Delete a town with its region: its land on the other campaign's own map goes to the neighbour there too -
        a colour no region has any more is land of no region, which stops the game."""
        from campaign_editor import regiondelete as RD
        from campaign_editor.tga import read_tga
        mod = ModData(self.data)
        plan = Plan(mod, "delete", "B_R", {})
        RD.delete(plan, "test", "B_R")
        plan.apply()
        img = read_tga(os.path.join(self.other, "map_regions.tga"))
        colours = {img.get(x, y) for x in range(img.width) for y in range(img.height)}
        self.assertNotIn((0, 0, 255), colours)                 # B_R's colour gone from that map
        self.assertEqual(len(list(img.find((0, 0, 0)))), 1)    # only A_R's town is left
        from campaign_editor import check as CK
        self.assertEqual(CK.unknown_colours(ModData(self.data), "other"), [])

    def test_a_map_size_change_leaves_the_other_campaigns_map_files_as_they_were(self):
        """Change size... of one campaign's map: a base file the other campaign (with its own map) reads, such as
        descr_terrain.txt, goes into that campaign's folder as it was - its own map keeps the size it says."""
        from campaign_editor import mapresize as MR
        mod = ModData(self.data)
        plan = Plan(mod, "map", "map_size", {})
        MR.plan_resize(plan, "test", top=-1, clear=True)
        plan.apply()
        with open(os.path.join(self.base, "descr_terrain.txt")) as fh:
            self.assertIn("height 3", fh.read())
        mine = os.path.join(self.other, "descr_terrain.txt")
        self.assertTrue(os.path.isfile(mine))
        with open(mine) as fh:
            self.assertIn("height 4", fh.read())

    def test_a_new_region_is_named_in_the_other_campaigns_names_text(self):
        """New region...: the other campaign reads the same descr_regions.txt, so the game looks the new region's
        and town's names up in its names text too ('Couldn't find region name ... in stringtable')."""
        from campaign_editor import regionedit as RE
        names = os.path.join(self.data, "text", "other_regions_and_settlement_names.txt")
        write(names, "\u00ac\n{A_R}\t\tAlpha region\n", utf16=True)
        mod = ModData(self.data)
        plan = Plan(mod, "regions", "test", {})
        RE.apply_regions(plan, "test", {(3, 3): "N_R", (3, 2): "N_R"}, [
            {"name": "N_R", "settlement": "Ntown", "city": (3, 3), "port": None, "owner": "alpha", "creator": "",
             "rebels": "", "label": "New Land"}])
        plan.apply()
        with open(names, "rb") as fh:
            text = fh.read().decode("utf-16")
        self.assertIn("{N_R}", text)
        self.assertIn("New Land", text)
        self.assertIn("{Ntown}", text)


if __name__ == "__main__":
    unittest.main()
