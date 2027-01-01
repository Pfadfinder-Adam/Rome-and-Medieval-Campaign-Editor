# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Faults found by the checks on a Windows PC with the real games (devtests): one test each."""
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="latin-1", newline="") as f:
        f.write(text)


@unittest.skipUnless(sys.platform == "win32", "the game's unpacker runs on Windows")
class UnpackTest(unittest.TestCase):
    def setUp(self):
        self.game = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.game, True)

    def test_unpack_runs_where_cmd_does_not_look_in_its_own_folder(self):
        """Medieval II's unpack_all.bat names unpacker.exe with no path. With NoDefaultCurrentDirectoryInExePath set
        cmd said 'not recognized' (both for the .bat and for what it calls) and nothing was unpacked."""
        from campaign_editor import gamefix
        folder = os.path.join(self.game, "tools", "unpacker")
        write(os.path.join(folder, "unpack_all.bat"), "call make_data.bat\r\n")
        write(os.path.join(folder, "make_data.bat"),
              "mkdir ..\\..\\data 2>nul\r\necho ; >..\\..\\data\\descr_sm_factions.txt\r\n")
        need = {"game": self.game, "unpacker": os.path.join(folder, "unpacker.exe"),
                "bat": os.path.join(folder, "unpack_all.bat"), "dlls": [], "packs": 1,
                "data": os.path.join(self.game, "data"), "campaign": ""}
        with mock.patch.dict(os.environ, {"NoDefaultCurrentDirectoryInExePath": "1"}):
            gamefix.unpack(need)
        self.assertTrue(os.path.isfile(os.path.join(self.game, "data", "descr_sm_factions.txt")))


class LoadAnotherModTest(unittest.TestCase):
    def setUp(self):
        from campaign_editor import log, minimod
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        saved = log._home, log._path
        log._home, log._path = os.path.join(self.tmp, "home"), None       # the PC's own settings are not read
        os.makedirs(log._home)
        self.addCleanup(lambda: setattr(log, "_home", saved[0]) or setattr(log, "_path", saved[1]))
        self.a = minimod.make(os.path.join(self.tmp, "a"))
        self.b = minimod.make(os.path.join(self.tmp, "b"))
        # mod b: alpha is in descr_sm_factions.txt but not in its campaign (as england in Kingdoms' Crusades)
        strat = minimod.STRAT
        start = strat.index(";#####>\nfaction\talpha")
        end = strat.index(";#####<", start) + len(";#####<\n")
        strat = strat[:start] + strat[end:]
        strat = strat.replace("playable\n\talpha\nend", "playable\nend").replace("sub_faction alpha, ", "")
        strat = "\n".join(line for line in strat.split("\n") if not line.startswith(("core_attitudes",
                                                                                    "faction_relationships")))
        write(os.path.join(self.b, "world", "maps", "campaign", "test", "descr_strat.txt"), strat)

    def test_faction_of_the_mod_before_not_in_the_new_campaign_no_error_box(self):
        """Edit faction on british_isles' england, then Load Crusades: an error box 'england is a faction of the mod
        but is not in the campaign' on an ordinary load - the faction picked for the mod before was kept because it
        is in the new mod's descr_sm_factions.txt, though not in its campaign."""
        try:
            from campaign_editor import gui, settings
            app = gui.App()
        except Exception as e:                           # no tkinter / display: not tested here
            self.skipTest("no window: %s" % e)
        errors = []
        try:
            with mock.patch.object(settings, "put", lambda k, v: None), \
                    mock.patch("tkinter.messagebox.showinfo"), \
                    mock.patch("tkinter.messagebox.showerror", lambda *a, **k: errors.append(a)), \
                    mock.patch("campaign_editor.gui_util.ask_choice", lambda *a, **k: k.get("cancel", 0)):
                app.v_path.set(self.a)
                app.load()
                app.v_work.set("edit")
                app.work_changed()
                app.v["template"].set("alpha")
                app.template_changed()
                self.assertEqual(errors, [])
                app.v_path.set(self.b)
                app.load()
                app.update()
            self.assertEqual(errors, [])
            self.assertNotEqual(app.v["template"].get(), "alpha")          # not the faction Crusades lacks
        finally:
            app.destroy()


class MergeKeptPartTest(unittest.TestCase):
    def test_same_block_added_both_sides_an_empty_line_apart_is_written_once(self):
        """Restore a write while a part is kept (the part: a town taken), then Apply: the town's settlement block
        was written twice into descr_strat.txt - the restored file adds it after the empty line under 'denari',
        the kept part right after 'denari'; two additions at different places were both kept."""
        from campaign_editor.plan import merge_lines
        block = ["settlement", "{", "\tregion B_R", "}"]
        base = ["faction\talpha, balanced smith", "denari\t1000", "", "character\tAaron, named character"]
        ours = base[:2] + block + base[2:]                    # after 'denari'
        theirs = base[:3] + block + base[3:]                  # after the empty line
        out = merge_lines(base, ours, theirs)
        self.assertEqual(out.count("\tregion B_R"), 1)
        self.assertEqual(out, theirs)
        # two different armies given the same unit, lines apart: both stay
        base = ["army", "unit\ta", "", "army", "unit\tb"]
        ours = base[:2] + ["unit\tc"] + base[2:]
        theirs = base + ["unit\tc"]
        self.assertEqual(merge_lines(base, ours, theirs).count("unit\tc"), 2)


class FactionListCommaTest(unittest.TestCase):
    def test_new_faction_in_a_list_that_ends_with_a_comma(self):
        """New faction cloned from england on vanilla Medieval II: 'era 0 england, ..., sicily,' became
        'sicily,, ce_test' - an empty entry in the unit's faction list."""
        from campaign_editor import clone, minimod
        from campaign_editor.moddata import ModData
        from campaign_editor.plan import Plan
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        data = minimod.make(os.path.join(tmp, "m"))
        edu = os.path.join(data, "export_descr_unit.txt")
        with open(edu, encoding="latin-1") as fh:
            text = fh.read()
        lines = text.split("\n")
        k = next(i for i, x in enumerate(lines) if x.startswith("ownership"))
        lines[k] = lines[k].rstrip() + ","
        lines.insert(k + 1, "era 0\t\talpha,")
        write(edu, "\n".join(lines))
        plan = Plan(ModData(os.path.dirname(data)), "alpha", "zz")
        clone.edu_ownership(plan)
        got = plan.files[edu].dump().decode("latin-1")
        self.assertNotIn(",,", got.replace(" ", ""))
        self.assertIn("alpha, zz", got)


class WonderBesideWatchtowerTest(unittest.TestCase):
    def test_a_wonder_beside_a_new_watchtower_does_not_stop_apply(self):
        """Map: a watchtower, then a wonder on the tile beside it (the Map takes it), then Apply: 'a new watchtower
        ...: right beside another fort or watchtower' - Apply counted the wonder as a fort. Still refused: a
        watchtower beside a watchtower, and a wonder on the watchtower's own tile."""
        from campaign_editor import forts as FT

        class Map:
            width = height = 20

            def get(self, x, y):
                return (200, 0, 0)

        class Mod:
            def region_map(self, campaign):
                return Map()

            def is_sea(self, campaign, xy):
                return False

            def city_tiles(self, campaign):
                return {"A_R": (1, 1)}

            def land_problem(self, campaign, xy):
                return None
        mod, tower, wonder = Mod(), (10, 10), (11, 10)
        self.assertIsNone(FT.problem(mod, "c", wonder, [tower]))                              # the Map's check
        self.assertIsNone(FT.problem(mod, "c", tower, [wonder], "watchtower", apart_from=[]))      # Apply's check now
        self.assertIn("beside", FT.problem(mod, "c", tower, [wonder], "watchtower", apart_from=[wonder]))
        self.assertIn("stands there", FT.problem(mod, "c", tower, [tower], "watchtower", apart_from=[]))


HAVE_PIL = importlib.util.find_spec("PIL") is not None


@unittest.skipUnless(HAVE_PIL, "needs Pillow")
class MapPictureNameTest(unittest.TestCase):
    def test_save_picture_with_a_name_of_another_kind(self):
        """Maps > Save picture... with 'map.txt' typed: the fault window ('unknown file extension: .txt').
        The picture is saved as PNG with .png added; a .tga name stays a TGA."""
        from types import SimpleNamespace
        from PIL import Image
        from campaign_editor.gui_map import MapView
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        said = []
        view = SimpleNamespace(cmap=True, PICTURE_PX=2, _base=lambda: Image.new("RGB", (8, 8)),
                               _per_tile=lambda pic: 2, readout=SimpleNamespace(configure=lambda **k: said.append(k)))
        got = MapView.save_picture(view, os.path.join(tmp, "map.txt"))
        self.assertEqual(got, os.path.join(tmp, "map.txt.png"))
        self.assertEqual(Image.open(got).format, "PNG")
        got = MapView.save_picture(view, os.path.join(tmp, "map.tga"))
        self.assertEqual(Image.open(got).format, "TGA")
        got = MapView.save_picture(view, os.path.join(tmp, "map"))
        self.assertTrue(got.endswith("map.png"))


class LayoutBoardEarlyClickTest(unittest.TestCase):
    def test_click_before_the_first_draw(self):
        """Interface > Layout board opened again and clicked at once (before its first draw, made a moment later):
        the fault window ('LayoutBoard' object has no attribute 'places'). A click there now finds nothing."""
        from types import SimpleNamespace
        from campaign_editor.gui_lookboard import LayoutBoard
        board = SimpleNamespace(pages=[{"id": 1, "size": (10, 10), "pieces": []}])
        self.assertEqual(LayoutBoard._hit(board, 2, 2), (None, None, 0, 0))


class LoadFolderWithoutCampaignTest(unittest.TestCase):
    def test_folder_without_a_campaign_is_not_loaded(self):
        """Browse... to a folder with descr_sm_factions.txt but no campaign (a unit pack's folder): it was loaded
        half - the window kept the campaign before, and pages read None (error boxes, the fault window). It is
        refused now and the mod loaded before stays."""
        from campaign_editor import log, minimod
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        saved = log._home, log._path
        log._home, log._path = os.path.join(tmp, "home"), None
        os.makedirs(log._home)
        self.addCleanup(lambda: setattr(log, "_home", saved[0]) or setattr(log, "_path", saved[1]))
        good = minimod.make(os.path.join(tmp, "a"))
        bad = minimod.make(os.path.join(tmp, "b"))
        shutil.rmtree(os.path.join(bad, "world"))
        try:
            from campaign_editor import gui
            app = gui.App()
        except Exception as e:
            self.skipTest("no window: %s" % e)
        errors = []
        try:
            with mock.patch("tkinter.messagebox.showinfo"), \
                    mock.patch("tkinter.messagebox.showerror", lambda *a, **k: errors.append(a[1])), \
                    mock.patch("campaign_editor.gui_util.ask_choice", lambda *a, **k: k.get("cancel", 0)):
                app.v_path.set(good)
                app.load()
                self.assertEqual(errors, [])
                app.v_path.set(bad)
                app.load()
                app.update()
            self.assertEqual(len(errors), 1)
            self.assertIn("no campaign", errors[0])
            self.assertEqual(os.path.normcase(app.mod.data), os.path.normcase(good))
            self.assertEqual(app.v_campaign.get(), "test")
        finally:
            app.destroy()


class ReloadAfterWriteTest(unittest.TestCase):
    def test_reload_reads_the_loaded_mod_not_words_typed_in_the_box(self):
        """'-1' typed in the data folder box (Load not pressed), then Map from zero > Write: the editor read
        '...\\-1' after the write ('no descr_sm_factions.txt') and showed the old towns. A reload after a write
        reads the loaded mod; the Load button still loads what the box holds."""
        from campaign_editor import log, minimod
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        saved = log._home, log._path
        log._home, log._path = os.path.join(tmp, "home"), None
        os.makedirs(log._home)
        self.addCleanup(lambda: setattr(log, "_home", saved[0]) or setattr(log, "_path", saved[1]))
        data = minimod.make(os.path.join(tmp, "a"))
        try:
            from campaign_editor import gui
            app = gui.App()
        except Exception as e:
            self.skipTest("no window: %s" % e)
        errors = []
        try:
            with mock.patch("tkinter.messagebox.showinfo"), \
                    mock.patch("tkinter.messagebox.showerror", lambda *a, **k: errors.append(a[1])), \
                    mock.patch("campaign_editor.gui_util.ask_choice", lambda *a, **k: k.get("cancel", 0)):
                app.v_path.set(data)
                app.load()
                app.globalsetvar(str(app.v_path), "-1")           # typed by a person: not through set()
                app.load()                                         # what a write calls after it
                self.assertEqual(errors, [])
                self.assertEqual(os.path.normcase(app.mod.data), os.path.normcase(data))
                app.globalsetvar(str(app.v_path), "-1")
                app.load_clicked()                                 # the Load button: the box's words
                self.assertEqual(len(errors), 1)
        finally:
            app.destroy()


class DropThemTest(unittest.TestCase):
    def test_drop_them_on_another_campaign_drops_the_kept_parts(self):
        """Recolour: pictures ticked (a kept part), another campaign picked, 'Drop them', then Apply: the
        pictures were written all the same - nothing dropped the kept part (the mod stays the same)."""
        from campaign_editor import log, minimod
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        saved = log._home, log._path
        log._home, log._path = os.path.join(tmp, "home"), None
        os.makedirs(log._home)
        self.addCleanup(lambda: setattr(log, "_home", saved[0]) or setattr(log, "_path", saved[1]))
        data = minimod.make(os.path.join(tmp, "a"))
        try:
            from campaign_editor import gui
            app = gui.App()
        except Exception as e:
            self.skipTest("no window: %s" % e)
        try:
            with mock.patch("tkinter.messagebox.showinfo"), mock.patch("tkinter.messagebox.showerror"), \
                    mock.patch("campaign_editor.gui_util.ask_choice", lambda *a, **k: k.get("cancel", 0)):
                app.v_path.set(data)
                app.load()
                app.session_add("recolour", "Recolour: 1 picture", None, build=lambda: None)
                self.assertIn("recolour", [k for k, _ in app.pending_parts()])
                with mock.patch.object(gui, "ask", lambda *a, **k: False):
                    self.assertFalse(app.may_drop("Open the campaign other"))          # Stay: kept
                self.assertIn("recolour", [k for k, _ in app.pending_parts()])
                with mock.patch.object(gui, "ask", lambda *a, **k: True):
                    self.assertTrue(app.may_drop("Open the campaign other"))           # Drop them
                self.assertNotIn("recolour", [k for k, _ in app.pending_parts()])
        finally:
            app.destroy()


class UnitPackOtherZipTest(unittest.TestCase):
    def test_a_zip_that_is_not_a_unit_pack(self):
        """Units > Import pack... with another .zip: the box showed Python's words ("There is no item named
        'manifest.json' in the archive"). It says now in plain words that this is not a unit pack."""
        import zipfile
        from campaign_editor import packs
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        for name, body in (("other.zip", None), ("bad.zip", b"{not json")):
            path = os.path.join(tmp, name)
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("readme.txt", "x")
                if body is not None:
                    z.writestr("manifest.json", body)
            with self.assertRaises(ValueError) as e:
                packs.read_pack(path)
            self.assertIn("not a unit pack", str(e.exception))


class WorkChangedUnderUsTest(unittest.TestCase):
    def test_work_set_to_a_faction_work_while_the_row_is_drawn(self):
        """Fast clicks: Campaign rules / Units pressed while a tab change waited - drawing the work row ran it, it
        set Edit faction, and the fault window said "'NoneType' object has no attribute 'pack'". The faction work
        it set is shown now."""
        from campaign_editor import log, minimod
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        saved = log._home, log._path
        log._home, log._path = os.path.join(tmp, "home"), None
        os.makedirs(log._home)
        self.addCleanup(lambda: setattr(log, "_home", saved[0]) or setattr(log, "_path", saved[1]))
        data = minimod.make(os.path.join(tmp, "a"))
        try:
            from campaign_editor import gui
            app = gui.App()
        except Exception as e:
            self.skipTest("no window: %s" % e)
        try:
            with mock.patch("tkinter.messagebox.showinfo"), mock.patch("tkinter.messagebox.showerror"), \
                    mock.patch("campaign_editor.gui_util.ask_choice", lambda *a, **k: k.get("cancel", 0)):
                app.v_path.set(data)
                app.load()
                show = app.work_row.show

                def show_and_switch(*a, **k):
                    show(*a, **k)
                    app.v_work.set("edit")                 # what a waiting tab_opened does
                app.v_work.set("units")
                with mock.patch.object(app.work_row, "show", show_and_switch):
                    app.work_changed()
                self.assertEqual(app.v_work.get(), "edit")
                self.assertTrue(app.nb.winfo_manager())         # the faction tabs are shown
        finally:
            app.destroy()


class RecolourKeptPartPageGoneTest(unittest.TestCase):
    def test_kept_recolour_part_builds_after_its_page_is_gone(self):
        """Recolour pictures ticked (a kept part), the same mod loaded again (the page is made again, the part
        stays), then Apply: an error box "invalid command name .!recolourpage..." - the part's plan wrote its
        status words on the page that was gone. It is built now."""
        import tkinter as tk
        from types import SimpleNamespace
        from campaign_editor import gui_recolour

        def gone(**k):
            raise tk.TclError('invalid command name ".!recolourpage.!frame.!label"')
        page = SimpleNamespace(picked=lambda: [{"rel": "ui/x.tga"}], mod=None, faction="alpha", source=(), target=((1, 2, 3), None),
                               colours={}, v_set=SimpleNamespace(get=lambda: False), pending=False,
                               status=SimpleNamespace(configure=gone), update_idletasks=lambda: None,
                               _from_of=lambda: "alpha")
        with mock.patch.object(gui_recolour, "R") as R, mock.patch("campaign_editor.plan.Plan") as P:
            R.plan_recolour.return_value = [({"rel": "ui/x.tga"}, 1.0)]
            got = gui_recolour._Recolour._plan(page)
        self.assertIs(got, P.return_value)


class RunPumpedTest(unittest.TestCase):
    def test_the_window_answers_while_long_work_runs(self):
        """Recolour Preview / the report's Save zip on Medieval II: the window stood still for up to a minute
        (the work ran in its thread). The work runs beside it now; the window's timers keep running."""
        import time
        import tkinter as tk
        from campaign_editor.gui_util import run_pumped
        try:
            root = tk.Tk()
        except tk.TclError as e:
            self.skipTest("no window: %s" % e)
        try:
            ticks = []

            def tick():
                ticks.append(1)
                root.after(20, tick)
            root.after(20, tick)
            self.assertEqual(run_pumped(root, lambda a, b: (time.sleep(0.6), a + b)[1], 2, 3), 5)
            self.assertGreater(len(ticks), 5)                   # the window answered meanwhile
            with self.assertRaises(ValueError):
                run_pumped(root, lambda: int("x"))
            self.assertEqual(run_pumped(object(), lambda: 7), 7)  # no window: run here
        finally:
            root.destroy()


class SameNameTwiceTest(unittest.TestCase):
    def test_a_name_the_faction_has_is_refused(self):
        """Map: a new army of dacia named Zyraxes while dacia has a Zyraxes - written beside the first. The game
        wants each name once in a faction (strat.faction_names); it is refused in words now."""
        from campaign_editor import minimod, start
        from campaign_editor.moddata import ModData
        from campaign_editor.plan import Plan
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        data = minimod.make(os.path.join(tmp, "m"))
        mod = ModData(os.path.dirname(data))
        plan = Plan(mod, "alpha", "alpha")
        f = plan.edit(mod.campaign_file("test", "descr_strat.txt"))
        pool = plan.name_pool("alpha") or {}
        new = {"kind": "army", "name": "Aaron Alphid", "age": 30, "units": ["alpha general"], "xy": (3, 0)}
        with self.assertRaises(ValueError) as e:
            start.extra_characters(plan, f, "test", [new], pool, set(), owner="alpha")
        self.assertIn("already has a character named", str(e.exception))


class SameMoveTwiceTest(unittest.TestCase):
    def test_a_town_taken_twice_by_kept_parts_is_written_once(self):
        """Kept parts: alpha gives B_R to the rebels, the rebels take A_R, the rebels take A_R again; Apply: the
        third part, laid over the second one's write, put A_R's settlement block in a second time (a region with
        two settlement blocks) - the diff cut the second one's insertion at another line."""
        from campaign_editor import edit as E
        from campaign_editor import minimod
        from campaign_editor.moddata import ModData
        from campaign_editor.plan import keep, rebased
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        data = minimod.make(os.path.join(tmp, "m"))
        parts = [keep(E.edit(ModData(data), "test", "alpha", {"give": {"B_R": "slave"}})),
                 keep(E.edit(ModData(data), "test", "slave", {"take": ["A_R"]})),
                 keep(E.edit(ModData(data), "test", "slave", {"take": ["A_R"]}))]
        for p in parts:
            rebased(p).apply()
        with open(os.path.join(data, "world", "maps", "campaign", "test", "descr_strat.txt"), encoding="latin-1") as fh:
            self.assertEqual(fh.read().count("region A_R"), 1)

class RecolourOpensBesideTest(unittest.TestCase):
    def test_the_faction_pictures_are_read_beside_the_window(self):
        """Recolour opened on Medieval II: every picture of the faction was read in the window's thread - the
        window stood still for many seconds. They are read beside it now (gui_util.run_pumped)."""
        from types import SimpleNamespace
        from campaign_editor import gui_recolour
        seen = []

        def pumped(widget, fn, *args):
            seen.append(fn)
            return fn(*args)
        page = SimpleNamespace(only=None, title=lambda *a: None, mod="mod", camp="c", colours={}, pending=None)
        with mock.patch.object(gui_recolour, "R") as R, mock.patch("campaign_editor.gui_util.run_pumped", pumped):
            R.targets_of.return_value = [{"group": "units", "skip": False}]
            R.guess_source.return_value = (((1, 2, 3), None), "alpha")
            gui_recolour._Recolour._take(page, "alpha")
        self.assertEqual(len(seen), 1)
        self.assertEqual(page.items, [{"group": "units", "skip": False}])
        self.assertEqual(page.source_of, "alpha")


if __name__ == "__main__":
    unittest.main()
