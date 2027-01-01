# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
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


def _make_anim_set(folder, skels):
    """A minimal animation set (pack.idx / .dat, skeletons.idx / .dat) with skeletons skels and no animations."""
    import struct as _st
    os.makedirs(folder, exist_ok=True)
    head = lambda magic, stamp, ver, n: magic + stamp + _st.pack("<II", ver, n)  # noqa: E731
    pidx, pdat = head(b"ANIM.PACK", b"\0\0\0", 4, 0), head(b"ANIM.PACK", b"\0\0\0", 4, 0)
    sidx = bytearray(head(b"SKEL.PACK", b"\x80\x79\x08", 3, len(skels)))
    sdat = bytearray(head(b"SKEL.PACK", b"\x80\x79\x08", 3, len(skels)))
    for name in skels:
        rec = b"\x01\x02"
        sidx += _st.pack("<III", len(name) + 1, len(sdat), len(rec)) + name.encode() + b"\0"
        sdat += rec
    for name, data in (("pack.idx", pidx), ("pack.dat", pdat), ("skeletons.idx", sidx), ("skeletons.dat", sdat)):
        with open(os.path.join(folder, name), "wb") as fh:
            fh.write(bytes(data))


def _write_pack(path, files):
    """A Medieval II .pack (version 4, stored, no compression) holding files {name: bytes}."""
    import struct as _st
    names = list(files)
    table, places = b"", []
    head = 4 + 16 + 4 * len(names)
    entries = [len(n) + 18 for n in names]
    data_at = head + sum(entries)
    for n in names:
        places.append(len(table))
        table += _st.pack("<QIIB", data_at, len(files[n]), len(files[n]), 0) + n.encode() + b"\0"
        data_at += len(files[n])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(b"PACK" + _st.pack("<4I", 0x00040000, len(names), len(table), 0))
        fh.write(_st.pack("<%dI" % len(names), *places) + table + b"".join(files[n] for n in names))


def read(path):
    with open(path, encoding="latin-1") as fh:
        return fh.read()


class BringUnitsTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_brought_unit_eras_name_only_factions_of_this_mod(self):
        """A unit brought as new kept the other mod's 'era N' lines naming a faction this mod lacks - Medieval II
        stopped at loading ('Invalid ownership type'), and Check did not see it (it looked at ownership only)."""
        from campaign_editor import factionbring as FB
        from campaign_editor.units import edu_problems
        mod = ModData(self.root)
        edu = mod.file("edu")
        with open(edu, encoding="latin-1") as fh:
            text = fh.read()
        with tempfile.TemporaryDirectory() as src:
            shutil.copytree(self.root, src, dirs_exist_ok=True)
            write(os.path.join(src, "data", "export_descr_unit.txt"), text +
                  "\ntype\t\tknights\ndictionary\tknights\ncategory cavalry\nownership\tzz\n"
                  "era 0\tzz, barons, slave, ; the rebels too\nera 1\tbarons\n")
            self.assertTrue(any("barons" in p for p in edu_problems(
                ModData(src).load(ModData(src).file("edu")).texts(), [("zz", "eastern"), ("slave", "")])))
            plan = Plan(mod, "alpha", "beta", {})
            shared, brought, names = FB.bring_units(plan, ModData(src), "zz", "beta")
            self.assertEqual(shared, [])
            got = plan.edit(edu).texts()
            self.assertIn("era 0\tslave, beta, ; the rebels too", got)
            self.assertIn("era 1\tbeta", got)
            self.assertFalse([w for w in got if "barons" in w or w.startswith("era") and "zz" in w])

    def test_brought_unit_firing_a_projectile_nobody_has_is_refused(self):
        """A brought bombard fired grape_shot, which neither mod's projectile file had; the unit was still written
        (only a warning) and the game stopped at loading ('refers to non-existant projectile type')."""
        from campaign_editor import factionbring as FB
        mod = ModData(self.root)
        text = read(mod.file("edu"))
        write(os.path.join(mod.data, "descr_projectile_new.txt"), "projectile\tarrow\n")
        with tempfile.TemporaryDirectory() as src:
            shutil.copytree(self.root, src, dirs_exist_ok=True)
            unit = "\ntype\t\tbombard\ndictionary\tbombard\ncategory siege\nownership\tzz\n" \
                   "stat_pri\t 7, 0, %s, 120, 20, missile, artillery, piercing, none, 25, 1\n"
            write(os.path.join(src, "data", "export_descr_unit.txt"), text + unit % "grape_shot")
            plan = Plan(mod, "alpha", "beta", {})
            with self.assertRaises(ValueError) as e:
                FB.bring_units(plan, ModData(src), "zz", "beta")
            self.assertIn("bombard fires grape_shot", str(e.exception))
            write(os.path.join(src, "data", "export_descr_unit.txt"), text + unit % "Arrow")   # any case: known
            FB.bring_units(Plan(mod, "alpha", "beta", {}), ModData(src), "zz", "beta")

    def test_brought_model_skeleton_only_in_descr_skeleton_is_unknown_while_a_set_loads(self):
        """The game reads one route: the animation set when one loads (then descr_skeleton.txt is not read), else
        descr_skeleton.txt. A brought model's skeleton named only in the vanilla descr_skeleton.txt counted as known
        while the mod loads its own set; the model kept it and the battle crashed ('does not exist in animDB')."""
        from campaign_editor import packs
        from campaign_editor.minimod import EDU
        d = os.path.join(self.root, "data")
        write(os.path.join(d, "export_descr_unit.txt"), EDU.replace(
            "ownership\talpha", "soldier\t\talpha_model, 20, 0, 1\nownership\talpha"))
        write(os.path.join(d, "descr_model_battle.txt"),
              "type\t\talpha_model\nskeleton\t\tfs_hc_swordsman\n"
              "texture\t\talpha, data/models_unit/textures/a.tga\nmodel_flexi\t\tdata/models_unit/a.cas, max\n")
        write(os.path.join(d, "models_unit", "a.cas"), "A-model")
        pack = os.path.join(self.root, "alpha.zip")
        packs.export_pack(ModData(self.root), ["alpha general"], pack)
        target = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, target)
        troot = os.path.join(target, "mod")
        shutil.copytree(self.root, troot)
        td = os.path.join(troot, "data")
        write(os.path.join(td, "descr_model_battle.txt"), "type\t\tother\nskeleton\t\tfs_swordsman\n")
        write(os.path.join(td, "descr_skeleton.txt"), "type\t\tfs_hc_swordsman\nanim\t\tstand\tx.cas\n\n")
        _make_anim_set(os.path.join(td, "animations"), ["fs_swordsman"])
        tmod = ModData(troot)
        self.assertEqual(packs.known_skeletons(tmod), {"fs_swordsman"})
        write(os.path.join(td, "descr_skeleton_ex.txt"), "type\t\tfs_extra\n")
        self.assertEqual(packs.known_skeletons(ModData(troot)), {"fs_swordsman", "fs_extra"})
        manifest, files = packs.read_pack(pack)
        plan = Plan(ModData(troot), "pack", "pack", {})
        packs.import_pack(plan, manifest, files, ["alpha"])
        plan.apply()
        dmb = read(os.path.join(td, "descr_model_battle.txt"))
        self.assertIn("skeleton\t\tfs_swordsman\n", dmb.split("alpha_model", 1)[1])
        self.assertNotIn("fs_hc_swordsman", dmb)
        # no set loads: descr_skeleton.txt is the route
        for n in ("pack.idx", "pack.dat", "skeletons.idx", "skeletons.dat"):
            os.remove(os.path.join(td, "animations", n))
        self.assertIn("fs_hc_swordsman", packs.known_skeletons(ModData(troot)))

    def test_a_file_a_brought_engine_names_is_taken_out_of_the_source_s_packs(self):
        """A Kingdoms campaign keeps the mangonel's siege_engines files in its packs: they were 'not in the source
        mod', not brought, and the game stopped ('Unable to open reference points file'). A file the source keeps in
        its packs is taken out of them now."""
        from types import SimpleNamespace
        from campaign_editor import packs
        mod_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, mod_dir)
        data = os.path.join(mod_dir, "data")
        os.makedirs(data)
        _write_pack(os.path.join(mod_dir, "packs", "data_0.pack"),
                    {"data/siege_engines/mangonel.modelreferencepoints": b"POINTS"})
        got = packs._on_disk(SimpleNamespace(data=data, roots=lambda: [data]),
                             "siege_engines/mangonel.modelReferencePoints")
        self.assertIsNotNone(got)
        self.assertEqual(got[0], "siege_engines/mangonel.modelReferencePoints")
        with open(got[1], "rb") as fh:
            self.assertEqual(fh.read(), b"POINTS")
        self.assertIsNone(packs._on_disk(SimpleNamespace(data=data, roots=lambda: [data]), "siege_engines/ram.mesh"))
        # the gatherer of Bring units takes it along
        g = packs._Gather(SimpleNamespace(data=data, roots=lambda: [data], find=lambda n: None, load=None))
        g.add_ref("siege_engines/mangonel.modelReferencePoints")
        self.assertEqual(g.files, {"siege_engines/mangonel.modelReferencePoints": b"POINTS"})

    def test_brought_unit_s_accent_this_mod_lacks_speaks_its_owner_s(self):
        """Medieval II: a brought unit's own 'accent Native' named an accent this mod lacks - the unit was silent in
        battle. It speaks its owner's accent now, said."""
        from unittest import mock
        from campaign_editor import packs
        mod = ModData(self.root)
        write(os.path.join(mod.data, "descr_sounds_accents.txt"),
              "accent English\n{\n\tfactions alpha\n}\naccent Arabic ; the east\n{\n\tfactions slave\n}\n")
        text = read(mod.file("edu"))
        with tempfile.TemporaryDirectory() as src:
            shutil.copytree(self.root, src, dirs_exist_ok=True)
            write(os.path.join(src, "data", "export_descr_unit.txt"), text +
                  "\ntype\t\tdragoons\ndictionary\tdragoons\ncategory cavalry\nownership\talpha\n"
                  "accent         Native ; its own\n\ntype\t\tknights\ndictionary\tknights\ncategory cavalry\n"
                  "ownership\talpha\naccent Arabic\n")
            with mock.patch("campaign_editor.packs.game_kind", lambda m: "medieval2"):
                manifest, files = packs.collect(ModData(src), ["dragoons", "knights"])
                plan = Plan(mod, "pack", "pack", {})
                packs.import_pack(plan, manifest, files, ["alpha"])
            got = plan.edit(mod.file("edu")).texts()
            self.assertIn("accent         English ; its own", got)
            self.assertIn("accent Arabic", got)
            self.assertNotIn("Native", "\n".join(got))
            self.assertTrue(any("Native" in w and "English" in w for _, w in plan.warnings))
            # Rome has no accents: nothing changes
            plan = Plan(mod, "pack", "pack", {})
            self.assertEqual(packs._fit_accent(plan, ["accent Native"], ["alpha"], None), (["accent Native"], None))

    def test_brought_models_bring_only_the_wearers_textures_and_no_copy_of_the_games(self):
        """'Heaps of files': a battle model added for the brought units kept the texture entries of every faction of
        the other mod and brought all their files, and files the game already has came along as copies. Now only the
        wearers' entries (owners, the look they copy, merc, slave) and their files come; a file the game already has
        with the same bytes (in its data or its packs) is not copied into the mod."""
        from campaign_editor import modeldb as MDB, packs
        mod = ModData(self.root)
        m = MDB.Model()
        m.name, m.lods = "knight", [["unit_models/knight_lod0.mesh", "121"]]
        m.textures = [[f, "unit_models/t/knight_%s.texture" % f, "unit_models/t/knight_norm.texture", "spr.spr"]
                      for f in ("england", "barons", "zz", "merc")]
        manifest = {"modeldb": {"knight": MDB.to_dict(m)}, "blocks": {}, "look": "zz",
                    "units": [{"lines": ["ownership zz"]}]}
        files = {"unit_models/t/knight_%s.texture" % f: f.encode() for f in ("england", "barons", "zz", "merc")}
        files["unit_models/t/knight_norm.texture"] = b"n"
        plan = Plan(mod, "alpha", "beta", {})
        got = packs._trim_models(plan, manifest, files, ["beta"])
        self.assertEqual(sorted(got), ["unit_models/t/knight_merc.texture", "unit_models/t/knight_norm.texture",
                                       "unit_models/t/knight_zz.texture"])
        self.assertEqual([r[0] for r in manifest["modeldb"]["knight"]["textures"]], ["zz", "merc"])
        # the same bytes as the game's own file in its packs: no copy; other bytes: copied
        game_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, game_dir)
        gdata = os.path.join(game_dir, "data")
        os.makedirs(gdata)
        _write_pack(os.path.join(game_dir, "packs", "data_0.pack"), {"data/unit_models/t/same.texture": b"S",
                                                                     "data/unit_models/t/other.texture": b"X"})
        mod.roots = lambda: [mod.data, gdata]
        game = Plan(mod, "alpha", "beta", {})
        packs._put(game, "unit_models/t/same.texture", b"S")
        packs._put(game, "unit_models/t/other.texture", b"O")
        self.assertEqual([os.path.basename(p) for p in game.binaries], ["other.texture"])


class BringBuildingsTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)

    def tearDown(self):
        shutil.rmtree(self.root)

    def bring(self, src_edb, target_edb, chains):
        from campaign_editor import packs
        write(os.path.join(self.root, "data", "export_descr_buildings.txt"), src_edb)
        target = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, target)
        shutil.copytree(self.root, os.path.join(target, "mod"))
        write(os.path.join(target, "mod", "data", "export_descr_buildings.txt"), target_edb)
        tmod = ModData(os.path.join(target, "mod"))
        bman, bfiles = packs.collect_buildings(ModData(self.root), chains)
        plan = Plan(tmod, "pack", "pack", {})
        cn, ln = packs.building_names(tmod, bman)
        packs.import_buildings(plan, bman, bfiles, ["alpha"], cn, ln)
        return plan, "\n".join(plan.files[tmod.file("edb")].texts())

    def test_a_brought_building_needing_a_level_this_mod_s_chain_lacks_needs_its_first_level(self):
        """The brought observatory needs temple_pagan's pyramid, this mod's temple_pagan has high_temple only - the
        game stops at an unknown level as it loads ('unrecognised building level'). It needs the chain's first level
        here now, said."""
        plan, text = self.bring(
            "building temple_pagan\n{\n    levels pyramid high_temple\n    {\n        pyramid requires factions { alpha, }\n"
            "        {\n        }\n        high_temple requires factions { alpha, }\n        {\n        }\n    }\n}\n"
            "building observatory\n{\n    levels observatory\n    {\n        observatory requires factions { alpha, } "
            " and building_present_min_level temple_pagan pyramid\n        {\n        }\n    }\n}\n",
            "building temple_pagan\n{\n    levels high_temple\n    {\n        high_temple requires factions { alpha, }\n"
            "        {\n        }\n    }\n}\n", ["observatory"])
        self.assertIn("building_present_min_level temple_pagan high_temple", text)
        self.assertNotIn("pyramid", text)
        self.assertTrue(any("'pyramid' of temple_pagan" in w for _, w in plan.warnings))

    def test_a_building_whose_levels_have_a_plus_in_their_names_is_brought(self):
        """Level names may hold '+' (a granary's grain+1 .. grain+2; the game reads them). Bringing such a chain was
        refused ('letters, digits and _ only'), and when this mod had the level already its free name grain+1_2 was
        refused as well, and the levels were not renamed in the chain's lines."""
        chain = ("building granary\n{\n    levels grain+1 grain+2\n    {\n"
                 "        grain+1 requires factions { alpha, }\n        {\n"
                 "            settlement_min town\n            upgrades\n            {\n                grain+2\n"
                 "            }\n        }\n        grain+2 requires factions { alpha, }\n        {\n"
                 "            settlement_min city\n            upgrades\n            {\n            }\n        }\n"
                 "    }\n}\n")
        plan, text = self.bring(chain, "", ["granary"])
        self.assertIn("levels grain+1 grain+2", text)
        self.assertIn("        grain+1 requires factions { alpha, }", text)
        other = chain.replace("granary", "storehouse")
        plan, text = self.bring(chain, other, ["granary"])
        got = text.split("building granary", 1)[1]
        self.assertIn("levels grain+1_2 grain+2_2", got)
        self.assertIn("grain+1_2 requires factions", got)
        self.assertIn("                grain+2_2\n", got)
        self.assertNotIn("grain+1 ", got)
        from campaign_editor.editors import renamed_chain_lines
        self.assertEqual(renamed_chain_lines(["    levels grain+1 grain", "    grain requires x"], "c", "d",
                                             {"grain": "corn"}),
                         ["    levels grain+1 corn", "    corn requires x"])


def _mdb_model(name, skel, first=False):
    from campaign_editor import modeldb as MDB
    m = MDB.from_dict({"name": name, "scale": "1", "lods": [["unit_models/x/%s.mesh" % name, "121"]],
                       "textures": [["alpha", "unit_models/x/t.texture", "unit_models/x/n.texture", ""]],
                       "attach": [], "mounts": [{"type": "none", "primary": skel, "secondary": "",
                                                 "weapons": [], "weapons2": []}],
                       "torch": ["-1", "0", "0", "0", "0", "0", "0"]})
    if first:
        m.ci = {k: ["0", "0"] for k in ("lodvec", "lod", "texvec", "tex", "mountvec", "mount", "weapons", "torch")}
    return m


class ModeldbSkeletonTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_brought_modeldb_mount_takes_the_nearest_skeleton(self):
        """Medieval II: the bring said the units take the nearest skeleton, but the battle model's mount in
        battle_models.modeldb kept MTW2_Mangonel - 'Model ne_mangonel_crew references skeleton MTW2_Mangonel which
        does not exist in animDB'. The modeldb mounts move by the same nearest skeleton, spelled as the mod has it."""
        from campaign_editor import modeldb as MDB
        from campaign_editor import packs
        d = os.path.join(self.root, "data")
        write(os.path.join(d, MDB.REL), "22 serialization::archive 3 0 0 0 0 1 0 0 " +
              " ".join(MDB.ModelDB.dump_models([_mdb_model("knights", "MTW2_Sword", True)])))
        plan = Plan(ModData(self.root), "pack", "pack", {})
        crew = MDB.to_dict(_mdb_model("ne_mangonel_crew", "MTW2_Mangonel"))
        packs._modeldb(plan, {"modeldb": {"ne_mangonel_crew": crew}, "units": []}, {"model": {}}, ["alpha"],
                       {"MTW2_Mangonel": "MTW2_Ballista"})
        db = MDB.ModelDB(next(iter(plan.binaries.values())).decode("latin-1"))
        self.assertEqual(db.model("ne_mangonel_crew").mounts[0]["primary"], "MTW2_Ballista")
        # a model only in the modeldb (no text block to swap): its mount is fitted against the known skeletons
        plan = Plan(ModData(self.root), "pack", "pack", {})
        sw, left = {}, set()
        crew = MDB.to_dict(_mdb_model("hc_crew", "fs_hc_swordsman"))
        lost = MDB.to_dict(_mdb_model("kraken", "fs_kraken"))
        packs._modeldb(plan, {"modeldb": {"hc_crew": crew, "kraken": lost}, "units": []}, {"model": {}}, ["alpha"],
                       sw, {"fs_swordsman", "mtw2_sword"}, {"fs_swordsman": "FS_Swordsman"}, left)
        db = MDB.ModelDB(next(iter(plan.binaries.values())).decode("latin-1"))
        self.assertEqual(db.model("hc_crew").mounts[0]["primary"], "FS_Swordsman")
        self.assertEqual(sw, {"fs_hc_swordsman": "FS_Swordsman"})
        self.assertEqual(left, {"fs_kraken"})
        # the nearest is written as the mod spells it: the engine finds a skeleton by its exact name
        lines, got, _ = packs._fit_skeletons(["skeleton\tfs_s1_gladius"], {"fs_swordsman"},
                                             {"fs_swordsman": "FS_Swordsman"})
        self.assertEqual((lines, got), (["skeleton\tFS_Swordsman"], [("fs_s1_gladius", "FS_Swordsman")]))


class ModeldbLayoutTest(unittest.TestCase):
    def test_modeldb_keeps_its_layout(self):
        """After a save by the editor battle_models.modeldb stood on one line, a file laid out by hand (a model per
        line, a texture row per line) unreadable. The game parts the values by any spacing, so the layout is the
        modder's: a file left as it was is written byte for byte, an unchanged model too, a new texture row gets the
        line of its kind, a removed one takes its line with it."""
        from campaign_editor import modeldb as MDB

        def rows(facs):
            return "".join("\r\n\t\t%d %s 31 unit_models/x/%s.texture 0  0 " % (len(f), f, f.ljust(9, "_"))
                           for f in facs)
        text = ("22 serialization::archive 3 0 0 0 0 2 0 0\r\n"
                "7 knights 1 0 0 1 0 0 18 unit_models/x.mesh 121\r\n\t0 0 %d 0 0%s\r\n\t0\r\n\t0 0 0\r\n"
                "\t-1 0 0 0 0 0 0 0 0\r\n"
                "6 spears 1 1 18 unit_models/y.mesh 121\r\n\t2%s\r\n\t0\r\n\t0\r\n\t-1 0 0 0 0 0 0\r\n"
                % (2, rows(["alpha", "slave"]), rows(["slave", "alpha"])))
        db = MDB.ModelDB(text)
        self.assertEqual(db.model("knights").factions(), ["alpha", "slave"])
        self.assertEqual(db.model("spears").textures[1][1], "unit_models/x/alpha____.texture")
        self.assertEqual(db.model("spears").textures[1][3], "")
        self.assertEqual(db.dump(), text)                                     # read and written: byte for byte
        db.add_faction("alpha", "gamma")
        got = db.dump()
        self.assertEqual(MDB.ModelDB(got).model("knights").factions(), ["alpha", "slave", "gamma"])
        self.assertEqual(MDB.ModelDB(got).model("spears").factions(), ["slave", "alpha", "gamma"])
        new = "\r\n\t\t5 gamma 31 unit_models/x/alpha____.texture 0  0 "
        self.assertEqual(got, text.replace("\t0 0 2 0 0", "\t0 0 3 0 0").replace("\t2\r", "\t3\r").replace(
            rows(["alpha", "slave"]), rows(["alpha", "slave"]) + new).replace(
            rows(["slave", "alpha"]), rows(["slave", "alpha"]) + new))   # only the new rows' lines
        db = MDB.ModelDB(got)
        db.remove_faction("gamma")
        self.assertEqual(db.dump(), text)                                     # the opposite: back as it was
        db = MDB.ModelDB(text)
        db.models.pop()                                                       # a model taken out: its lines go
        self.assertEqual(db.dump(), text[:text.index("6 spears")].replace(" 2 0 0\r\n", " 1 0 0\r\n", 1))
        # two numbers glued ('0-1': 0, then -1) stay glued; when the first one's neighbour changes, a space parts them
        one = "22 serialization::archive 3 0 0 0 0 1 0 0 " + " ".join(MDB.ModelDB.dump_models([_mdb_model("k", "S", True)]))
        self.assertIn(" 0 -1 ", one)
        glued = MDB.ModelDB(one.replace(" 0 -1 ", " 0-1 ", 1))
        self.assertEqual(glued.dump(), one.replace(" 0 -1 ", " 0-1 ", 1))
        glued.models[0].mounts[0]["weapons2"] = ["w2"]
        again = MDB.ModelDB(glued.dump()).models[0]
        self.assertEqual((again.mounts[0]["weapons2"], again.torch[0]), (["w2"], "-1"))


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
        write(edu_p, read(edu_p).rstrip("\n") + "\n\n" + "\n".join(block) + "\n")
        edb = read(edb_p).rstrip("\n")
        edb += '\n                unit_limit "doomed unit" 2 requires factions { alpha, }'
        edb += "\n                unit_limit Doomed_Unit_Other 2\n                unit_limit doomed_spearmen 2\n"
        write(edb_p, edb)
        plan = Plan(ModData(self.root), "z", "units", {})
        E.delete_unit(plan, "doomed unit")
        plan.apply()
        text = read(edb_p)
        self.assertNotIn('"doomed unit"', text)
        self.assertIn("unit_limit doomed_spearmen 2", text)
        self.assertEqual(E.unit_limit_of('unit_limit "a b" 3 ; x'), "a b")
        self.assertEqual(E.unit_limit_of("  unit_limit ab 3"), "ab")
        self.assertIsNone(E.unit_limit_of("recruit_pool x 1 1 1 0"))


if __name__ == "__main__":
    unittest.main()
