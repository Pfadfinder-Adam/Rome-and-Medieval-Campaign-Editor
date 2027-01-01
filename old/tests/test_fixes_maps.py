# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Fixes of the maps, terrain, climate, new mod folder and game start (tiny mod files in a temp folder)."""

import os
import shutil
import sys
import tempfile
import unittest
import importlib.util

HAVE_PIL = importlib.util.find_spec("PIL") is not None

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def put(path, data=b""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data if isinstance(data, bytes) else data.encode("latin-1"))


def _bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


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
    @unittest.skipUnless(HAVE_PIL, "Pillow is not installed")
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
        from unittest import mock
        with mock.patch("campaign_editor.limits.engine_of", lambda m: "M2EX.exe"):     # its default water
            C.write_copy(plan, "dry", "hot", (1, 2, 3), "Hot land", "medieval2")
        plan.apply()
        mod = ModData(self.root)
        got = C.water_records(mod.load(mod.find("descr_water.txt")).texts())
        self.assertEqual(len(got), 80)
        self.assertIn(("sea hot summer", "sea default", False), got)


def v3_pack(files):
    """A '.pack' of version 3 holding {name: bytes} (each file one stored chunk)."""
    import struct
    names = list(files)
    table, places, sizes, data = b"", [], [], b""
    head = 20 + 4 * len(names) + 4 * len(names)
    recs = []
    for i, n in enumerate(names):
        recs.append((n, len(data), i, len(files[n])))
        sizes.append(len(files[n]))
        data += files[n]
    size = sum(16 + len(n) + 1 for n in names)
    for n, at, first, ln in recs:
        places.append(len(table))
        table += struct.pack("<4I", head + size + at, first, ln, ln) + n.encode("latin-1") + b"\0"
    return (b"PACK" + struct.pack("<4I", 0x00030000, len(names), len(table), len(sizes)) +
            struct.pack("<%dI" % len(places), *places) + struct.pack("<%dI" % len(sizes), *sizes) + table + data)


class NewModFromPackedMod(Base):
    def test_packs_of_the_copied_mod_are_named_after_the_new_folder(self):
        """New mod folder from a Medieval II mod kept in packs (a Kingdoms campaign): the packed files are named
        under the new mod's folder, their bytes the same; the old mod's pack is left as it was."""
        from campaign_editor import gamepacks as G
        from campaign_editor.newmod import create_mod
        game = os.path.join(self.root, "m2")
        put(os.path.join(game, "medieval2.exe"), b"MZ")
        base = os.path.join(game, "mods", "americas")
        put(os.path.join(base, "data", "descr_sm_factions.txt"), "x")
        files = {"mods/americas/data/units/a.txt": b"hello", "mods/americas/data/b.txt": b"world!",
                 "data/shared.txt": b"plain"}
        put(os.path.join(base, "packs", "fix.pack"), v3_pack(files))
        data, st = create_mod(os.path.join(base, "data"), "my_amer")
        new = os.path.join(game, "mods", "my_amer", "packs", "fix.pack")
        ix = G.read_index(new)
        self.assertEqual(sorted(k for k in ix if not k.startswith("data/")),
                         ["mods/my_amer/data/b.txt", "mods/my_amer/data/units/a.txt"])
        self.assertEqual(G.read_file(new, ix["mods/my_amer/data/units/a.txt"]), b"hello")
        self.assertEqual(G.read_file(new, ix["mods/my_amer/data/b.txt"]), b"world!")
        self.assertEqual(G.read_file(new, ix["data/shared.txt"]), b"plain")
        old = os.path.join(base, "packs", "fix.pack")
        self.assertIn("mods/americas/data/b.txt", G.read_index(old))
        self.assertFalse(os.path.samefile(old, new))


class BiggerMapSplit(Mini):
    """A map split between the campaign's folder (map_regions.tga) and world/maps/base (the heights, REX / M2EX's
    16-bit heights, descr_terrain.txt, a custom battle map tiles file the game does not read there)."""

    def setUp(self):
        super().setUp()
        import struct
        from campaign_editor.minimod import write, write_tga
        d = os.path.join(self.root, "data", "world", "maps")
        self.camp, self.base = os.path.join(d, "campaign", "test"), os.path.join(d, "base")
        hp = [[(0, 0, 253) if x < 2 else (51, 51, 51) for x in range(9)] for y in range(9)]
        write(os.path.join(self.base, "descr_terrain.txt"),
              "width 4\nheight 4\nmax_land_height 2000\nmin_sea_height -100\n")
        write_tga(os.path.join(self.base, "map_heights.tga"), 9, 9, hp)
        put(os.path.join(self.base, "map_heights_ex.png"), b"\x89PNG old")
        write(os.path.join(self.base, "custom_tiles_db.txt"), ";name x y map\nford 1 2 ford.wfc\n")
        self.struct = struct
        self.before = {n: _bytes(os.path.join(self.base, n)) for n in os.listdir(self.base)}

    def png_size(self, path):
        with open(path, "rb") as fh:
            head = fh.read(33)
        self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n")
        return self.struct.unpack(">2I", head[16:24]) + (head[24],)

    def check_written(self):
        from campaign_editor.tga import read_tga
        self.assertEqual({n: _bytes(os.path.join(self.base, n)) for n in os.listdir(self.base)},
                         self.before)                                       # base as it was
        h = read_tga(os.path.join(self.camp, "map_heights.tga"))
        self.assertEqual((h.width, h.height), (25, 25))
        with open(os.path.join(self.camp, "descr_terrain.txt"), encoding="latin-1") as fh:
            self.assertIn("width 12", fh.read())
        self.assertEqual(self.png_size(os.path.join(self.camp, "map_heights_ex.png")), (25, 25, 16))
        # the game reads custom_tiles_db.txt only from the campaign's folder: the one in base stays unread, no copy
        self.assertFalse(os.path.exists(os.path.join(self.camp, "custom_tiles_db.txt")))

    def test_whole_x3_writes_every_map_file_at_the_new_size(self):
        from campaign_editor import upscale
        from campaign_editor.moddata import ModData
        from campaign_editor.plan import Plan
        files = upscale.map_files(ModData(self.root), "test")
        self.assertEqual(files["map_heights.tga"],
                         (os.path.join(self.base, "map_heights.tga"), os.path.join(self.camp, "map_heights.tga")))
        plan = Plan(ModData(self.root), "map", "map_x3", {})
        upscale.plan_upscale(plan, "test")
        plan.apply()
        self.check_written()

    def test_x3_step_by_step_writes_every_map_file_at_the_new_size(self):
        from campaign_editor import upsteps as US
        from campaign_editor.moddata import ModData
        st = {}
        for k in range(len(US.STEPS)):
            plan, _ = US.plan_step(ModData(self.root), "test", k, st)
            bdir = plan.apply()
            US.check_step(ModData(self.root), "test", k, st)
            if k == 0:
                st["bdir"] = bdir
                # the old heights for the later steps: base's, the one the game read before step 1
                self.assertEqual(US.old(ModData(self.root), st, os.path.join(self.camp, "map_heights.tga"), "test"),
                                 os.path.join(self.base, "map_heights.tga"))
        self.check_written()


class BiggerMapCustomTiles(Mini):
    def test_custom_battle_map_tiles_move_with_the_map(self):
        """custom_tiles_db.txt in the campaign's folder: each tile to its block's middle, like the towns."""
        from campaign_editor import upscale
        from campaign_editor.minimod import write
        from campaign_editor.moddata import ModData
        from campaign_editor.plan import Plan
        camp = os.path.dirname(self.strat())
        write(os.path.join(camp, "custom_tiles_db.txt"), "tarquinii\t0\t3\tmap.wfc\n;old 1 1 x\n")
        plan = Plan(ModData(self.root), "map", "map_x3", {})
        upscale.plan_upscale(plan, "test")
        plan.apply()
        with open(os.path.join(camp, "custom_tiles_db.txt"), encoding="latin-1") as fh:
            self.assertEqual(fh.read().splitlines(), ["tarquinii\t1\t10\tmap.wfc", ";old 1 1 x"])


RING = [(1, 1), (2, 1), (3, 1), (3, 2), (3, 3), (2, 3), (1, 3), (1, 2)]


class RiverRings(Mini):
    def features(self, source=None):
        from campaign_editor.minimod import write_tga
        px = [[(0, 0, 0)] * 5 for _ in range(5)]
        for x, y in RING:
            px[y][x] = (0, 0, 255)
        if source:
            px[source[1]][source[0]] = (255, 255, 255)
        path = os.path.join(os.path.dirname(self.strat()), "map_features.tga")
        write_tga(path, 5, 5, px)
        return path

    def test_a_ring_with_no_source_is_a_crash_and_x3_opens_it(self):
        """A river closing into a ring with no river source on it: the game walks it for ever and dies building the
        map. Terrain names it a ring (a ring through a source stays a loop), Check calls it a problem, and the
        bigger map's ring opening takes one plain river pixel out so none is left."""
        from campaign_editor import terrain as T, upscale as U
        from campaign_editor.check import check_mod
        from campaign_editor.moddata import ModData
        feats = {t: (0, 0, 255) for t in RING}
        self.assertEqual([s[0] for s in T.river_shapes(feats)], ["ring"])
        self.assertEqual(T.river_rings(feats), set(RING))
        with_source = dict(feats)
        with_source[(1, 2)] = (255, 255, 255)
        self.assertEqual([s[0] for s in T.river_shapes(with_source)], ["loop"])
        self.assertEqual(T.river_rings(with_source), set())
        path = self.features()
        found = []
        check_mod(ModData(self.root), "test", found=found)
        self.assertTrue(any("ring with no river source" in m for m in found), found)
        with open(path, "rb") as fh:
            data, cuts = U.open_river_rings(fh.read())
        self.assertEqual(len(cuts), 1)
        from campaign_editor.tga import read_tga_bytes
        f = read_tga_bytes(data)
        left = {(x, y): f.get(x, y) for y in range(5) for x in range(5) if f.get(x, y) != (0, 0, 0)}
        self.assertEqual(len(left), 7)
        self.assertEqual(T.river_rings(left), set())
        self.features(source=(1, 2))
        found = []
        check_mod(ModData(self.root), "test", found=found)
        self.assertFalse(any("ring with no river source" in m for m in found))


class TerrainMinimapSpeed(unittest.TestCase):
    @unittest.skipUnless(HAVE_PIL, "Pillow is not installed")
    def test_minimap_repaint_of_a_big_painted_area_takes_seconds(self):
        """Terrain Preview / Apply after painting a big area: the minimap repaint looked for the nearest source tile
        anew for every painted tile, ring after ring over the painted land (minutes on a big map). It looks once per
        8 x 8 cell now; every painted tile still takes the pixels of the nearest tile of its own ground."""
        import io
        import time
        from PIL import Image
        from campaign_editor import terrain as T
        W, H = 200, 120
        pic = Image.new("RGB", (W * 2, H * 2))
        pic.putdata([((x * 7) % 256, (y * 3) % 256, 90) for y in range(H * 2) for x in range(W * 2)])
        buf = io.BytesIO()
        pic.save(buf, format="TGA")
        sea, land = next(iter(T.SEA)), (0, 128, 0)
        changed = {(x, y) for x in range(10, 150) for y in range(10, 110)}

        def kind_of(x, y):                       # the painted land's ground stands only far away, in one corner
            return land if (x, y) in changed or (x > 190 and y > 110) else sea
        t = time.time()
        out = T.radar_painted(buf.getvalue(), W, H, kind_of, changed)
        self.assertLess(time.time() - t, 3.0)
        got = Image.open(io.BytesIO(out)).convert("RGB")
        # a painted tile far from the corner took a corner tile's pixels (the only land of its ground)
        corner = {pic.getpixel((px, py)) for px in range(2 * 190, 2 * W) for py in range(0, 2 * (H - 110))}
        self.assertIn(got.getpixel((2 * 20, 2 * (H - 1 - 20))), corner)
        self.assertNotEqual(got.getpixel((2 * 20, 2 * (H - 1 - 20))), pic.getpixel((2 * 20, 2 * (H - 1 - 20))))


if __name__ == "__main__":
    unittest.main()
