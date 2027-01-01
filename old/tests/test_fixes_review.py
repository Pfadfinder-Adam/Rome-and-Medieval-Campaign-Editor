# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Fixes of 0.35.6 found on review: each test fails without its fix."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.moddata import ModData                 # noqa: E402
from campaign_editor.plan import Plan                       # noqa: E402
from campaign_editor.minimod import write, make as make_minimod  # noqa: E402


def read(path):
    with open(path, encoding="latin-1") as fh:
        return fh.read()


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_brought_model_keeps_the_rows_of_a_culture_owner_s_factions(self):
        """Units brought to a culture (or to 'all') lost every texture row but the first: the game finds a model's
        texture by the faction's own name, and a culture names no row - the factions of that culture got no
        texture."""
        from campaign_editor import modeldb as MDB, packs
        mod = ModData(self.root)

        def manifest():
            m = MDB.Model()
            m.name, m.lods = "knight", [["unit_models/knight_lod0.mesh", "121"]]
            m.textures = [[f, "unit_models/t/knight_%s.texture" % f, "unit_models/t/n.texture", "s.spr"]
                          for f in ("zz", "alpha", "default")]
            return {"modeldb": {"knight": MDB.to_dict(m)}, "blocks": {}, "units": [{"lines": ["ownership zz"]}]}
        files = {"unit_models/t/knight_%s.texture" % f: b"x" for f in ("zz", "alpha", "default")}
        for owners in (["eastern"], ["all"]):
            got = manifest()
            packs._trim_models(Plan(mod, "a", "b", {}), got, dict(files), owners)
            self.assertEqual([r[0] for r in got["modeldb"]["knight"]["textures"]], ["zz", "alpha", "default"])
        self.assertEqual(packs._owner_factions(Plan(mod, "a", "b", {}), ["eastern"]), ["alpha"])
        self.assertEqual(packs._owner_factions(Plan(mod, "a", "b", {}), ["all"]), ["alpha", "slave"])

    def test_brought_text_model_gives_a_culture_owner_s_factions_a_texture_line(self):
        """descr_model_battle.txt: a model brought for units given to a culture got no texture line for that
        culture's factions (the culture name was dropped as 'no faction')."""
        from campaign_editor import packs
        from campaign_editor.minimod import EDU
        d = os.path.join(self.root, "data")
        write(os.path.join(d, "export_descr_unit.txt"), EDU.replace(
            "ownership\talpha", "soldier\t\tzz_model, 20, 0, 1\nownership\talpha"))
        write(os.path.join(d, "descr_model_battle.txt"),
              "type\t\tzz_model\nskeleton\t\tfs_swordsman\n"
              "texture\t\tzz, data/models_unit/textures/a.tga\nmodel_flexi\t\tdata/models_unit/a.cas, max\n")
        write(os.path.join(d, "models_unit", "a.cas"), "A-model")
        pack = os.path.join(self.root, "zz.zip")
        packs.export_pack(ModData(self.root), ["alpha general"], pack)
        target = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, target)
        troot = os.path.join(target, "mod")
        shutil.copytree(self.root, troot)
        write(os.path.join(troot, "data", "descr_model_battle.txt"), "type\t\tother\nskeleton\t\tfs_swordsman\n")
        manifest, files = packs.read_pack(pack)
        manifest["units"][0]["lines"] = [x for x in manifest["units"][0]["lines"] if not x.startswith("type")] + [
            "type\t\tzz unit"]
        plan = Plan(ModData(troot), "pack", "pack", {})
        packs.import_pack(plan, manifest, files, ["eastern"], names={"alpha general": ("zz unit", "zz_unit")})
        plan.apply()
        self.assertIn("texture\t\talpha, ", read(os.path.join(troot, "data", "descr_model_battle.txt")))

    def test_check_names_a_skeleton_only_descr_skeleton_has_while_an_animation_set_loads(self):
        """Check read descr_skeleton.txt AND the loaded animation set together: a model naming a skeleton only
        descr_skeleton.txt has was 'fine', but while a set loads the game never reads that file - the battle
        stopped ('does not exist in animDB') and Check said nothing."""
        from campaign_editor.check import skeleton_problems
        from tests.test_fixes_bring_units import _make_anim_set
        d = os.path.join(self.root, "data")
        write(os.path.join(d, "descr_model_battle.txt"),
              "type\t\tm1\nskeleton\t\tfs_hc_swordsman\n\ntype\t\tm2\nskeleton\t\tfs_swordsman\n")
        write(os.path.join(d, "descr_skeleton.txt"), "type\t\tfs_hc_swordsman\nanim\t\tstand\tx.cas\n\n")
        self.assertEqual(skeleton_problems(ModData(self.root)), [("m2", ["fs_swordsman"])])
        _make_anim_set(os.path.join(d, "animations"), ["fs_swordsman"])
        self.assertEqual(skeleton_problems(ModData(self.root)), [("m1", ["fs_hc_swordsman"])])
        write(os.path.join(d, "descr_skeleton_ex.txt"), "type\t\tfs_hc_swordsman\nanim\t\tstand\tx.cas\n\n")
        self.assertEqual(skeleton_problems(ModData(self.root)), [])

    def test_a_brought_faction_with_other_work_waiting_is_built_off_the_window(self):
        """A New faction brought from another mod waiting together with other work: Preview built it on the window's
        thread (minutes on a big mod, 'not responding'), and the write built it there again. Both now build it in
        the background; the write builds it again (on the files the pieces before it wrote) and goes on."""
        import threading
        import time
        from unittest import mock
        try:
            from campaign_editor import gui
            app = gui.App()
        except Exception as e:                        # no tkinter / no display
            self.skipTest("no tkinter window: %s" % e)
        self.addCleanup(app.destroy)
        written = []

        class FakePlan:
            warnings = []
            copies = []

            def __init__(self, name):
                self.name = name

            def report(self):
                return self.name

            def changed_files(self):
                return []

            def apply(self):
                written.append(self.name)
                return tempfile.mkdtemp(dir=self_root)
        self_root = self.root
        with mock.patch("tkinter.messagebox.showinfo"), mock.patch("tkinter.messagebox.showwarning"), \
                mock.patch("tkinter.messagebox.showerror"), mock.patch("tkinter.messagebox.askyesno",
                                                                      return_value=False):
            app.v_path.set(os.path.join(self.root, "data"))
            app.load()
            app.update()
            built, shown = [], []

            def build(mod, campaign, template, name, opts):
                built.append(threading.current_thread() is threading.main_thread())
                time.sleep(0.2)
                return FakePlan("the brought faction")
            opts = {"bring": {"src": "/elsewhere/data", "faction": "britons"}}
            parts = [("rules", "Campaign rules"), ("faction", "New faction")]

            def wait(cond):
                for _ in range(100):
                    app.update()
                    if cond():
                        return
                    time.sleep(0.05)
            with mock.patch.object(gui, "build", build), \
                    mock.patch.object(app, "pending_parts", return_value=parts), \
                    mock.patch.object(app, "gather", return_value=("alpha", "beta", opts)), \
                    mock.patch.object(app, "map_only", return_value=False), \
                    mock.patch.object(app, "editing", return_value=False), \
                    mock.patch.object(app, "load"), \
                    mock.patch.object(app, "_part_plan", side_effect=lambda k: FakePlan(k) if k != "faction"
                                      else app._faction_plan_own()), \
                    mock.patch.object(app, "show_text", lambda title, text, **k: shown.append(text)):
                app.preview()
                self.assertEqual(shown, [])                      # the window goes on meanwhile
                wait(lambda: shown)
                self.assertEqual(built, [False])
                self.assertIn("the brought faction", shown[0])
                app._write([("rules", "Campaign rules", None), ("faction", "New faction", None)])
                self.assertEqual(written, ["rules"])             # the faction is being built again meanwhile
                wait(lambda: len(written) == 2)
        self.assertEqual(built, [False, False])
        self.assertEqual(written, ["rules", "the brought faction"])

    def test_the_parse_cache_is_safe_from_two_threads(self):
        """The set-up check reads files beside the window, both through one parse cache: dropping its oldest entry
        from two threads at once raised KeyError / RuntimeError (the load or the check stopped)."""
        import threading
        from unittest import mock
        from campaign_editor import textio
        files = [textio.TextFile("/x/f%d.txt" % i, ["line %d" % i], "latin-1", False) for i in range(400)]
        errors = []

        def parse(f):
            return len(f.raw)

        def hammer(n):
            try:
                for k in range(30):
                    for f in files[n::4]:
                        textio.parsed_once(parse, f)
            except Exception as e:
                errors.append(e)
        was = sys.getswitchinterval()
        sys.setswitchinterval(1e-6)
        try:
            with mock.patch.object(textio, "_PARSED", {}), mock.patch.object(textio, "_PARSED_MAX", 8):
                threads = [threading.Thread(target=hammer, args=(n,)) for n in range(4)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
        finally:
            sys.setswitchinterval(was)
        self.assertEqual(errors, [])

    def test_raze_plugin_never_squeezes_the_capture_scroll_s_buttons_twice(self):
        """Plugin Raze Settlement: the game's three capture-scroll buttons were made lower each time the plugin lost
        sight of the Exterminate button for one frame (its 'made room' mark was dropped, and the next frame laid the
        already lower buttons out again from where they stood). The layout it gave is now remembered; buttons
        found there are left alone, and only the game's own layout is made room in."""
        import re
        from campaign_editor import addons as A
        text = A.by_key("raze_settlement").template()
        code = re.sub(r'"(?:[^"\\\n]|\\.)*"', '""', re.sub(r"//[^\n]*", "", text))
        self.assertEqual(code.count("{"), code.count("}"))
        self.assertEqual(code.count("("), code.count(")"))
        fit = code[code.index("function raze_fit_buttons"):]
        fit = fit[:fit.index("\nfunction ")]
        self.assertIn("raze_fit_is_ours(els)", fit)
        self.assertLess(fit.index("raze_fit_is_ours(els)"), fit.index("el.height = h2"))
        self.assertIn("raze_fit_given = given", fit)
        ours = code[code.index("function raze_fit_is_ours"):]
        self.assertIn("raze_fit_given[i][1]", ours[:ours.index("\nfunction ")])

    def test_a_failed_pack_write_leaves_no_part_file_in_the_new_mod(self):
        """New mod folder from a packed mod: a pack whose renamed copy could not be written (disk full) left a
        '<name>.part' file in the new mod."""
        from unittest import mock
        from campaign_editor import gamepacks
        from tests.test_fixes_bring_units import _write_pack
        src = os.path.join(self.root, "packs", "a.pack")
        _write_pack(src, {"mods/old/data/x.txt": b"hello"})
        out = os.path.join(self.root, "new")
        os.makedirs(out)
        dst = os.path.join(out, "a.pack")

        def full(*a, **k):
            raise OSError("no room on the disk")
        with mock.patch.object(gamepacks.shutil, "copyfileobj", full):
            with self.assertRaises(OSError):
                gamepacks.rescope_pack(src, dst, "mods/old", "mods/new")
        self.assertEqual(os.listdir(out), [])
        self.assertEqual(gamepacks.rescope_pack(src, dst, "mods/old", "mods/new"), 1)
        self.assertEqual(os.listdir(out), ["a.pack"])

    def test_a_brought_faction_s_own_select_map_has_the_secondary_colour_line(self):
        """A faction brought from another mod with no Art copy: its faction-select map was drawn without the line
        round its land in its secondary colour (the New faction's own Art path had it)."""
        from unittest import mock
        from campaign_editor import factionart, factionbring
        mod = ModData(self.root)
        plan = Plan(mod, "alpha", "beta", {"copy_art": False, "start": {"regions": ["A_R"]},
                                           "primary_colour": (200, 10, 10), "secondary_colour": (1, 2, 3)})
        got = []

        def drawing(mod, campaign, regions, colour, size=None, outline=None):
            got.append(outline)
            return None
        with mock.patch.object(factionart, "map_drawing", drawing):
            factionbring.own_select_map(plan, "test", "beta")
        self.assertEqual(got, [(1, 2, 3)])

    def test_select_map_shrunk_inside_the_frame_keeps_the_frame_s_background_round_it(self):
        """Medieval II select map: when the drawn map was shrunk so the land fits inside the frame, the part of the
        frame's inside it did not cover came out a flat dark colour, not the pictures' own background."""
        from unittest import mock
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("no Pillow")
        from campaign_editor import factionart as FA
        mod = ModData(self.root)
        bg = Image.new("RGB", (100, 80), (200, 150, 100))
        with mock.patch.object(FA, "select_background", lambda mod, campaign: (bg, None)), \
                mock.patch.object(FA, "select_frame", lambda mod, campaign, size=None: (1.0, 1.0, 0, 0)), \
                mock.patch.object(FA, "select_inner", lambda im: (10, 10, 90, 70)), \
                mock.patch.object(FA, "select_view", lambda view, inner, box, wh: (2.0, 2.0, 40, 30)):
            im = FA.map_drawing(mod, "test", ["A_R"], (255, 0, 0))
        self.assertEqual(im.size, (100, 80))
        self.assertEqual(im.getpixel((12, 12))[:3], (200, 150, 100))

    def test_own_picture_regions_of_a_long_ui_object_fit_the_engine_s_32_letters(self):
        """Game Interface: pictures of one's own for Medieval II's empty_push_button were named after the copy
        (empty_push_button_own_highlighted = 33 letters); the engine keeps 32 (char[33]) - the name the game read
        was cut and named no region. The copy keeps its name; its new regions take a shorter free one."""
        from campaign_editor.lnt import Lnt, NAME_MAX
        from tests.test_fixes_checks import FixesTest
        lnt = Lnt(FixesTest.LNT.encode("latin-1"))
        x = lnt.piece("main_menu", "main_single")
        states = ["active", "highlighted", "selected"]
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("no Pillow")
        from campaign_editor.gui_interface_own import make_own
        sources = {}
        for st in states:
            p = os.path.join(self.root, "%s.png" % st)
            Image.new("RGBA", (10, 10), (255, 0, 0, 255)).save(p)
            sources[st] = ("file", p)

        class Panel:
            doc, page, own_files, _tex = lnt, "main_menu", {}, {}

            def own_path(self, rel):
                return rel
        obj = make_own(Panel(), x, sources, (10, 10))
        tex = [t for t in lnt.textures() if "ce_ui" in t.lower()]
        boxes = lnt.textures()[tex[0]]["regions"]
        self.assertEqual(obj, "empty_push_button_own")
        names = {n.upper() for n in boxes} | {obj.upper()}
        self.assertTrue(all(len(n) <= NAME_MAX for n in lnt.names_taken()), lnt.names_taken())
        self.assertTrue(names <= lnt.names_taken())
        self.assertEqual(lnt.missing_regions(), [])
        self.assertEqual(lnt.region_stem("short_own", states), "short_own")
        self.assertEqual(lnt.piece("main_menu", "main_single")["object"], "empty_push_button_own")

    def test_unit_preview_offers_3d_for_a_soldiers_list_unit(self):
        """A unit whose men are a REX / M2EX 'soldiers' list (no soldier line) showed no 3D button for its men in
        the unit preview (the unit editor's own page already showed them)."""
        import tkinter as tk
        from tkinter import ttk
        try:
            from campaign_editor import gui_preview
            root = tk.Tk()
        except Exception as e:                        # no tkinter / no display
            self.skipTest("no tkinter window: %s" % e)
        self.addCleanup(root.destroy)
        pv = gui_preview.UnitPreview(root, ModData(self.root))
        lines = ["type x", "soldiers 20, 0, 1", "{", "  skeleton fs_swordsman", "  default", "  {", "    men_a",
                 "  }", "  armour 1", "  {", "    men_b", "  }", "}", "officer captain_model"]
        pv._models_3d(lines, "alpha")
        texts = [w.cget("text") for w in pv.bar.winfo_children() if isinstance(w, ttk.Button)]
        self.assertEqual(texts, ["men 1", "men 2", "officer 1"])

    def test_a_thin_mod_s_first_strat_copy_judges_the_crash_checks_on_the_file_it_read(self):
        """Apply's crash checks compared the new descr_strat.txt with the file on the mod's own path: a thin mod's
        first own copy has none there yet, so what the game's file already had (an army with no unit, a town the
        game gives to a faction where a later faction rises) counted as made by this write and was refused."""
        from campaign_editor.minimod import STRAT
        from campaign_editor.textio import TextFile
        mod = ModData(self.root)
        text = STRAT.replace("character\tAaron Alphid, named character, leader, age 40, , x 1, y 1\narmy\n",
                             "character\tAaron Alphid, named character, leader, age 40, , x 1, y 1\narmy\n"
                             "character\tBob Alphid, named character, age 20, , x 3, y 3\narmy\n")
        theirs = os.path.join(self.root, "elsewhere", "descr_strat.txt")
        write(theirs, text)
        mine = os.path.join(self.root, "mine", "descr_strat.txt")
        plan = Plan(mod, "alpha", "alpha", {})
        f = TextFile.load(theirs)
        f.path = mine
        plan.files[mine] = f
        plan.originals[mine] = TextFile.load(theirs).dump()
        f.raw[f.raw.index("denari\t1000\r")] = "denari\t2000\r"
        self.assertIn(mine, plan.changed_files())
        self.assertEqual([p for p in plan.crash_problems() if "army needs" in p], [])

    def test_rome_faction_head_lines_put_superfaction_after_the_dead_lines(self):
        """Rome reads a faction block's head lines dead_until_resurrected, re_emergent, superfaction,
        ai_do_not_attack_faction, denari - each once at its place. The editor put superfaction first: a Roman house
        written to start dead came out 'superfaction' before 'dead_until_resurrected', which the game then does not
        read, and the block stops there."""
        from campaign_editor.strat import headers_out_of_order, ordered_header
        from campaign_editor.textio import TextFile
        got = ordered_header(["denari\t5000", "superfaction romans_senate", "ai_do_not_attack_faction slave",
                              "re_emergent", "dead_until_resurrected"])
        self.assertEqual(got, ["dead_until_resurrected", "re_emergent", "superfaction romans_senate",
                               "ai_do_not_attack_faction slave", "denari\t5000"])
        self.assertEqual(ordered_header(["denari 1", "dead_until_resurrected", "ai_label default"]),
                         ["ai_label default", "dead_until_resurrected", "denari 1"])        # Medieval II as before
        p = os.path.join(self.root, "s.txt")
        write(p, "faction\tromans_julii, comfortable caesar\nsuperfaction romans_senate\ndead_until_resurrected\n"
                 "denari\t5000\n\nfaction\tslave, balanced smith\ndead_until_resurrected\nre_emergent\n"
                 "superfaction romans_senate\ndenari\t5000\n")
        self.assertEqual([n for n, _ in headers_out_of_order(TextFile.load(p))], ["romans_julii"])

    def test_new_climate_past_80_water_records_is_refused_without_the_extenders(self):
        """New Climate from this...: past descr_water.txt's 80 records, the copied records that only take the
        default water were left out - but a climate with no record falls back to the default water only with
        REX / M2EX (the original exes never did). Without them the copy is refused in words."""
        from unittest import mock
        from campaign_editor import climatecopy as C
        d = os.path.join(self.root, "data")
        write(os.path.join(d, "descr_climates.txt"),
              "climates\n{\n\tdry\n}\n\nclimate dry\n{\n\tcolour 102 45 145\n}\n")
        recs = ["sea default\n{\n\tcolour 1 2 3\n}\n"]
        recs += ["river other%d summer\n{\n\tparent river default\n}\n" % i for i in range(76)]
        recs += ["%s dry summer\n{\n\tparent %s default\n}\n" % (k, k) for k in ("sea", "river")]
        write(os.path.join(d, "descr_water.txt"), "\n".join(recs))
        with mock.patch("campaign_editor.limits.engine_of", lambda m: None):
            with self.assertRaises(ValueError) as e:
                C.write_copy(Plan(ModData(self.root), "climate", "hot"), "dry", "hot", (1, 2, 3), "Hot", "medieval2")
        self.assertIn("REX / M2EX", str(e.exception))
        with mock.patch("campaign_editor.limits.engine_of", lambda m: "M2EX.exe"):
            plan = Plan(ModData(self.root), "climate", "hot")
            C.write_copy(plan, "dry", "hot", (1, 2, 3), "Hot", "medieval2")
        self.assertTrue(any("not copied" in n for _, n in plan.notes))

    def test_x3_leaves_a_custom_tiles_file_in_base_alone(self):
        """The game reads custom_tiles_db.txt only from the campaign's own folder, never from world/maps/base. x3
        wrote a moved copy of a base-only file into the campaign's folder - switching those battle maps on for the
        first time - and edited a base shared with other campaigns. A base-only file is now left alone; the
        campaign's own is moved in place."""
        from campaign_editor import upscale
        maps = os.path.join(self.root, "data", "world", "maps")
        base = os.path.join(maps, "base", "custom_tiles_db.txt")
        write(base, "ford 1 2 ford.wfc\n")
        plan = Plan(ModData(self.root), "map", "map_x3", {})
        self.assertEqual(upscale.custom_tiles_moved(plan, "test", {}), 0)
        self.assertEqual(plan.changed_files(), [])
        self.assertEqual(plan.binaries, {})
        self.assertTrue(any("never reads it" in n for _, n in plan.notes))
        own = os.path.join(maps, "campaign", "test", "custom_tiles_db.txt")
        write(own, "ford 1 2 ford.wfc\n")
        plan = Plan(ModData(self.root), "map", "map_x3", {})
        self.assertEqual(upscale.custom_tiles_moved(plan, "test", {}), 1)
        plan.apply()
        self.assertIn("ford 4 7 ford.wfc", read(own))
        self.assertEqual(read(base), "ford 1 2 ford.wfc\n")

    def test_only_faction_unlock_locked_keeps_the_unlockable_factions_locked(self):
        """REX / M2EX know two words for faction_unlock in descr_caps_ex.txt: 'all' and 'locked' (written so); any
        other word is unknown and the engine keeps its default, all. The editor took 'earned' (and 'Locked') as
        locked and offered to open factions the game already opens."""
        from unittest import mock
        from campaign_editor import gamefix
        caps = os.path.join(self.root, "data", "descr_caps_ex.txt")
        with mock.patch("campaign_editor.limits.engine_of", lambda m: "M2EX.exe"):
            for word, unlocked in (("all", True), ("locked", False), ("earned", True), ("Locked", True)):
                write(caps, "faction_unlock %s ; the unlockable factions\n" % word)
                self.assertEqual(gamefix.unlock_all(ModData(self.root)), unlocked, word)
            os.remove(caps)
            self.assertTrue(gamefix.unlock_all(ModData(self.root)))
        with mock.patch("campaign_editor.limits.engine_of", lambda m: None):
            self.assertFalse(gamefix.unlock_all(ModData(self.root)))

    def test_a_brought_faction_built_for_preview_is_built_again_when_its_files_changed_since(self):
        """A New faction brought from another mod, built for Preview, was kept and written on Create even when one of
        the files it read changed on the disk since (another write, an outside edit): its old copy of the whole file
        was written back and the other change was silently lost. Create now builds it again on the files as they are."""
        import threading
        import time
        from unittest import mock
        try:
            from campaign_editor import gui
            app = gui.App()
        except Exception as e:                        # no tkinter / no display
            self.skipTest("no tkinter window: %s" % e)
        self.addCleanup(app.destroy)
        self_root = self.root
        target = os.path.join(self.root, "data", "the_faction_file.txt")
        with open(target, "wb") as fh:
            fh.write(b"line one\n")
        built, written = [], []

        class FakePlan:
            warnings = []
            copies = []
            borrowed = set()

            def __init__(self):
                with open(target, "rb") as fh:
                    self.originals = {target: fh.read()}

            stale_on_disk = Plan.stale_on_disk

            def report(self):
                return "the brought faction"

            def changed_files(self):
                return [target]

            def apply(self):                          # a whole file written, as a plan writes it
                with open(target, "wb") as fh:
                    fh.write(self.originals[target] + b"faction line\n")
                written.append(self)
                return tempfile.mkdtemp(dir=self_root)
        with mock.patch("tkinter.messagebox.showinfo"), mock.patch("tkinter.messagebox.showwarning"), \
                mock.patch("tkinter.messagebox.showerror"), mock.patch("tkinter.messagebox.askyesno",
                                                                      return_value=False):
            app.v_path.set(os.path.join(self.root, "data"))
            app.load()
            app.update()
            shown = []

            def build(mod, campaign, template, name, opts):
                built.append(threading.current_thread() is threading.main_thread())
                return FakePlan()
            opts = {"bring": {"src": "/elsewhere/data", "faction": "britons"}}

            def wait(cond):
                for _ in range(100):
                    app.update()
                    if cond():
                        return
                    time.sleep(0.05)
            with mock.patch.object(gui, "build", build), \
                    mock.patch.object(app, "pending_parts", return_value=[("faction", "New faction")]), \
                    mock.patch.object(app, "gather", return_value=("alpha", "beta", opts)), \
                    mock.patch.object(app, "map_only", return_value=False), \
                    mock.patch.object(app, "editing", return_value=False), \
                    mock.patch.object(app, "load"), \
                    mock.patch.object(app, "_new_faction_made"), \
                    mock.patch.object(app, "_part_plan", side_effect=lambda k: app._faction_plan_own()), \
                    mock.patch.object(app, "show_text", lambda title, text, **k: shown.append(text)):
                app.preview()
                wait(lambda: shown)
                self.assertEqual(built, [False])
                with open(target, "ab") as fh:        # another write changes the file meanwhile
                    fh.write(b"another change\n")
                app.create()
                wait(lambda: written)
        self.assertEqual(built, [False, False])       # built again, off the window
        self.assertEqual(read(target), "line one\nanother change\nfaction line\n")
        self.assertIsNone(getattr(app, "_bring_ready", None))

    def test_a_kept_plan_sees_a_file_made_or_removed_since(self):
        """The check of the files a kept plan read counts a file gone (and the mod's own copy of a game file made
        meanwhile) as changed."""
        mod = ModData(os.path.join(self.root, "data"))
        plan = Plan(mod, "t", "n")
        strat = mod.file("sm_factions")
        plan.edit(strat)
        self.assertEqual(plan.stale_on_disk(), [])
        os.rename(strat, strat + ".away")
        self.assertEqual(plan.stale_on_disk(), [strat])


    def test_closing_the_editor_stops_a_deep_check_spread_over_the_cores(self):
        """The deep Check's pieces run in a pool of processes started beside the window: closing the editor while it
        ran left the program alive until every queued piece was done. Closing now stops the pool and ends its
        processes; the Check's result is dropped."""
        import threading
        import time
        from campaign_editor import cores
        self.addCleanup(cores._stopped.clear)
        got, procs = {}, []

        def work():
            try:
                got["out"] = cores.run_all(time.sleep, [(30,)] * 6, workers=2)
            except Exception as e:                    # noqa: BLE001
                got["error"] = e
        th = threading.Thread(target=work, daemon=True)
        th.start()
        for _ in range(200):                          # the pool's processes started
            with cores._lock:
                pools = list(cores._live)
            procs = [p for ex in pools for p in (getattr(ex, "_processes", None) or {}).values()]
            if len(procs) == 2 and all(p.is_alive() for p in procs):
                break
            time.sleep(0.05)
        self.assertEqual(len(procs), 2)
        t0 = time.time()
        cores.cancel()
        th.join(10)
        self.assertFalse(th.is_alive())
        self.assertLess(time.time() - t0, 10)
        self.assertIsInstance(got.get("error"), cores.Cancelled)
        for p in procs:
            p.join(5)
            self.assertFalse(p.is_alive())
        with self.assertRaises(cores.Cancelled):      # nothing more is started once the editor is closing
            cores.run_all(time.sleep, [(0,), (0,)], workers=1)


if __name__ == "__main__":
    unittest.main()
