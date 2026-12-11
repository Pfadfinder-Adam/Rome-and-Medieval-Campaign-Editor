# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""Fixes of the maps, terrain, climate, new mod folder and game start (tiny mod files in a temp folder)."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def put(path, data=b""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data if isinstance(data, bytes) else data.encode("latin-1"))


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="fixmaps_")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)


class StartTheGame(Base):
    def test_m2_mod_cfg_not_named_after_its_folder_goes_in(self):
        """A Medieval II mod whose start .cfg has another name (TATW.cfg) is started with it: M2EX gets @<the cfg>
        beside --features.mod, medieval2.exe gets @<the cfg> rather than a refusal."""
        from campaign_editor import launch
        m2 = os.path.join(self.root, "m2")
        put(os.path.join(m2, "medieval2.exe"), b"MZ")
        put(os.path.join(m2, "mods", "dac", "data", "descr_sm_factions.txt"))
        put(os.path.join(m2, "mods", "dac", "other.cfg"), "[features]\nmod = mods/elsewhere\n")
        put(os.path.join(m2, "mods", "dac", "TATW.cfg"), "[features]\nmod = mods\\dac\n[video]\n")
        data = os.path.join(m2, "mods", "dac", "data")
        how = launch.start_line(data)
        self.assertEqual(how["args"], ["@mods\\dac\\TATW.cfg"])
        self.assertEqual(launch.problems(how, data), [])
        put(os.path.join(m2, "M2EX.exe"), b"MZ")
        how = launch.start_line(data)
        self.assertEqual(how["args"], ["@mods\\dac\\TATW.cfg", "--features.mod=mods/dac"])
        self.assertEqual(launch.problems(how, data), [])
        # no .cfg naming the folder: M2EX still starts with --features.mod alone
        os.remove(os.path.join(m2, "mods", "dac", "TATW.cfg"))
        self.assertEqual(launch.start_line(data)["args"], ["--features.mod=mods/dac"])


class ParsedOnce(Base):
    def test_a_table_loaded_again_is_not_read_again(self):
        """A file loaded again (a new object, same text) is parsed once, also after many other files; a changed
        text is parsed anew."""
        from campaign_editor.textio import TextFile, parsed_once
        calls = []

        def keys(f):
            calls.append(f.path)
            return len(f.raw)
        paths = []
        for i in range(40):
            paths.append(os.path.join(self.root, "t%d.txt" % i))
            put(paths[-1], "{K%d}\tx\n" % i)
        for _ in range(3):
            for p in paths:
                parsed_once(keys, TextFile.load(p))
        self.assertEqual(len(calls), 40)
        put(paths[0], "{K0}\tchanged\n{K1}\ty\n")
        self.assertEqual(parsed_once(keys, TextFile.load(paths[0])), 3)
        self.assertEqual(len(calls), 41)


class Mini(Base):
    def setUp(self):
        super().setUp()
        from campaign_editor.minimod import make
        make(self.root)

    def strat(self):
        return os.path.join(self.root, "data", "world", "maps", "campaign", "test", "descr_strat.txt")


class ArmyInAFort(Mini):
    def test_a_new_army_may_start_in_a_fort_an_agent_alone_not(self):
        """The game puts an army that starts on a fort's or watchtower's tile inside it: not refused; an agent alone
        on that tile still is, and so is a second army there."""
        from campaign_editor.minimod import write
        from campaign_editor.moddata import ModData
        with open(self.strat(), encoding="latin-1") as fh:
            text = fh.read()
        text = text.replace("unit\t\talpha general\t\texp 1 armour 0 weapon_lvl 0\n",
                            "unit\t\talpha general\t\texp 1 armour 0 weapon_lvl 0\n"
                            "fort 3 1 cerin_fort culture eastern\n", 1)
        write(self.strat(), text)
        mod = ModData(self.root)
        self.assertEqual([f.xy for f in mod.forts("test")], [(3, 1)])
        self.assertIsNone(mod.tile_problem("test", (3, 1), "named character", True))
        self.assertIn("fort stands there", mod.tile_problem("test", (3, 1), "spy", False) or "")
        self.assertIn("another army", mod.tile_problem("test", (3, 1), "general", True, {(3, 1)}) or "")


class HeightsPictureOnTheCard(unittest.TestCase):
    def test_the_card_takes_the_heights_picture_again_after_a_brush_stroke(self):
        """Coast & Heights on the graphics card: the heights brush paints the same picture in place; the card lays
        it on again when the picture's version moved, not only when it is another picture."""
        from PIL import Image
        from campaign_editor.glflat import FlatGL

        class Tex:
            def __init__(self, size):
                self.size, self.writes = size, 0

            def write(self, data):
                self.writes += 1

        class Ctx:
            NEAREST = 0

            def program(self, **kw):
                return object()

            def texture(self, size, comps, data):
                return Tex(size)
        flat = FlatGL(Ctx())
        pic = Image.new("RGB", (8, 4))
        flat.set_picture(pic, 1)
        flat.set_picture(pic, 1)
        self.assertEqual(flat.tex.writes, 0)                 # the same picture, not painted on: not sent again
        pic.putpixel((2, 2), (200, 200, 200))
        flat.set_picture(pic, 2)
        self.assertEqual(flat.tex.writes, 1)


class FiguresFollowTheMap(Mini):
    def test_3d_figures_stand_where_the_map_shows_them(self):
        """Maps > 3D on descr_strat as it is in the file: a character the Map moved (an army dragged out of its town
        before the town was dragged) stands where the Map shows him, not on his old tile; an army and an agent on one
        tile show the army."""
        from campaign_editor.minimod import write
        from campaign_editor.moddata import ModData
        from campaign_editor.mapobjects3d import objects
        from campaign_editor.strat import Strat
        with open(self.strat(), encoding="latin-1") as fh:
            text = fh.read()
        text = text.replace("unit\t\talpha general\t\texp 1 armour 0 weapon_lvl 0\n",
                            "unit\t\talpha general\t\texp 1 armour 0 weapon_lvl 0\n"
                            "character\tSpyros, spy, age 30, , x 2, y 2\n", 1)
        write(self.strat(), text)
        mod = ModData(self.root)
        strat = Strat(mod.load(self.strat()))
        moved = {("city", "A_R"): (0, 2), ("char", "alpha", "Aaron Alphid", (1, 1)): (0, 0)}
        got = {o["xy"]: o["faction"] for o in objects(mod, "test", strat, moved) if o["kind"] == "character"}
        self.assertEqual(got, {(0, 0): "alpha", (2, 2): "slave"})


class NewClimateWater(Mini):
    def test_new_climate_keeps_descr_water_inside_80_records(self):
        """New Climate from this... on a water file with 78 records: the copy's records that only take the default
        water are left out, so the file stays at 80 (past 80 every battle crashes); records with water of their own
        are still copied."""
        from campaign_editor import climatecopy as C
        from campaign_editor.minimod import write
        from campaign_editor.moddata import ModData
        from campaign_editor.plan import Plan
        d = os.path.join(self.root, "data")
        write(os.path.join(d, "descr_climates.txt"),
              "climates\n{\n\tmediterranean\n\tdry\n}\n\nclimate mediterranean\n{\n\tcolour 236 0 140\n}\n"
              "\nclimate dry\n{\n\tcolour 102 45 145\n}\n")
        recs = ["sea default\n{\n\tcolour 1 2 3\n}\n"]
        for i in range(71):
            recs.append("river other%d summer\n{\n\tparent river default\n}\n" % i)
        for kind in ("sea", "river", "package"):
            for season in ("summer", "winter"):
                body = "\tparent %s default\n" % kind
                if kind == "sea" and season == "summer":
                    body += "\tcolour 9 9 9\n"            # water of its own: always copied
                recs.append("%s dry %s\n{\n%s}\n" % (kind, season, body))
        write(os.path.join(d, "descr_water.txt"), "\n".join(recs))
        self.assertEqual(len(C.water_records("\n".join(recs).split("\n"))), 78)
        mod = ModData(self.root)
        plan = Plan(mod, "climate", "hot")
        C.write_copy(plan, "dry", "hot", (1, 2, 3), "Hot land", "medieval2")
        plan.apply()
        mod = ModData(self.root)
        got = C.water_records(mod.load(mod.find("descr_water.txt")).texts())
        self.assertEqual(len(got), 80)
        self.assertIn(("sea hot summer", "sea default", False), got)


if __name__ == "__main__":
    unittest.main()
