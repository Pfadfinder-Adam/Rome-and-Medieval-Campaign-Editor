# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The editor's last words after a fault or a hang (lastwords.py), a free name at
random for an army put on the map (gui_mapadd.free_name), and an old crash of the game not offered at the start."""

import os
import random
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from campaign_editor import crashwatch, lastwords, log, settings   # noqa: E402


class LastWords(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.root, log.LOGS))
        self.saved = (log._home, log._path)
        log._home, log._path = self.root, None

    def tearDown(self):
        log._home, log._path = self.saved
        shutil.rmtree(self.root, ignore_errors=True)

    def child(self, body):
        """A run of the editor's start in another Python that ends as body says."""
        code = textwrap.dedent("""
            import sys, time, faulthandler
            sys.path.insert(0, %r)
            from campaign_editor import log, lastwords
            log._home = %r
            lastwords.start()
        """ % (ROOT, self.root)) + textwrap.dedent(body)
        return subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=60)

    def logged(self):
        with open(os.path.join(self.root, log.LOGS, log.LOG_NAME), encoding="utf-8") as fh:
            return fh.read()

    def test_a_fault_below_python_is_told_at_the_next_start(self):
        r = self.child("faulthandler._sigsegv()\n")
        self.assertNotEqual(r.returncode, 0)
        told = lastwords.told_last_time()
        self.assertIn("stopped by itself last time", told)
        self.assertIn("Fatal Python error", told)
        self.assertIn("stopped by itself last time", self.logged())
        # told once: the next start begins with an empty file
        r = self.child("lastwords.stop()\n")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(lastwords.told_last_time(), "")

    def test_a_window_that_stopped_answering_leaves_where_it_waited(self):
        r = self.child("""
            faulthandler.dump_traceback_later(0.2, file=lastwords._fh)   # the watchdog, as watch() arms it
            def stuck():
                time.sleep(1.5)
            stuck()
            import os; os._exit(1)                                       # closed by force
        """)
        self.assertEqual(r.returncode, 1)
        told = lastwords.told_last_time()
        self.assertIn("did not answer", told)
        self.assertIn("stuck", told)

    def test_the_usual_end_tells_nothing(self):
        r = self.child("lastwords.stop()\n")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(lastwords.told_last_time(), "")

    def test_a_background_task_error_goes_into_the_log(self):
        r = self.child("""
            import threading
            def boom():
                raise KeyError("lost picture")
            t = threading.Thread(target=boom, name="cards")
            t.start(); t.join()
            lastwords.stop()
        """)
        self.assertEqual(r.returncode, 0)
        text = self.logged()
        self.assertIn("A background task stopped with an error (cards)", text)
        self.assertIn("lost picture", text)


class FreeName(unittest.TestCase):
    def test_a_free_first_name_at_random(self):
        from campaign_editor.gui_mapadd import free_name
        names = ["Hekhemmut", "Ramose", "Paser"]
        got = {free_name(names, [], {"Hekhemmut"}, random.Random(i)) for i in range(30)}
        self.assertEqual(got, {("Ramose", ""), ("Paser", "")})

    def test_every_first_name_taken_gives_a_surname(self):
        from campaign_editor.gui_mapadd import free_name
        first, last = free_name(["Hekhemmut"], ["of_Thebes", "of_Memphis"], {"Hekhemmut", "Hekhemmut of_Thebes"})
        self.assertEqual((first, last), ("Hekhemmut", "of_Memphis"))
        self.assertEqual(free_name(["A"], [], {"A"}), ("", ""))


class OldCrashAtStart(unittest.TestCase):
    def test_a_crash_hours_old_is_not_offered_at_the_start(self):
        store = {}
        now = time.time()
        old = {"key": "k1", "when": now - 5 * 3600, "why": "a crash report was written (report-1.txt)"}
        new = {"key": "k2", "when": now - 600, "why": "a crash report was written (report-2.txt)"}
        with mock.patch.object(settings, "get", lambda k, d=None: store.get(k, d)):
            with mock.patch.object(crashwatch, "last_crash", lambda g, m=None: old):
                self.assertIsNone(crashwatch.unseen_at_start("game", now=now))
                self.assertEqual(crashwatch.unseen("game"), old)                 # the report window still finds it
            with mock.patch.object(crashwatch, "last_crash", lambda g, m=None: new):
                self.assertEqual(crashwatch.unseen_at_start("game", now=now), new)


if __name__ == "__main__":
    unittest.main()


class VillageTileTaken(unittest.TestCase):
    def test_a_character_on_a_rebel_village_tile_is_named(self):
        """A report (SSHIM_EXPANDED): a region with no town in descr_strat.txt gets its rebel village on its
        town tile only when no faction's army or agent stands there - else the game skips it (no town, no owner) and
        crashes once a faction's town is next to it."""
        from campaign_editor.check import town_tile_problems
        from campaign_editor.minimod import STRAT, make, write
        from campaign_editor.moddata import ModData
        root = tempfile.mkdtemp()
        try:
            make(root)
            mod = ModData(root)
            bx, by = mod.city_tiles("test")["B_R"]
            strat = STRAT.replace("settlement\n{\n\tlevel town\n\tregion B_R\n\tpopulation 800\n}\n", "")
            camp = os.path.dirname(mod.campaign_file("test", "descr_strat.txt"))
            write(os.path.join(camp, "descr_strat.txt"), strat)
            self.assertEqual(town_tile_problems(ModData(root), "test"), [])          # nobody on B_R's town tile
            write(os.path.join(camp, "descr_strat.txt"), strat.replace("x 1, y 1", "x %d, y %d" % (bx, by)))
            got = town_tile_problems(ModData(root), "test")
            self.assertEqual(len(got), 1, got)
            self.assertIn("B_R has no town in descr_strat.txt, and Aaron Alphid (alpha) stands on its town tile", got[0])
        finally:
            shutil.rmtree(root, ignore_errors=True)


class GrownSignStays(unittest.TestCase):
    def test_a_script_sign_grown_and_put_back_stays_where_it_was(self):
        """A report: a script place's scroll (with its name beside it, which keeps its size) walked aside
        each time it grew under the mouse - its box's middle was measured anew at every step."""
        try:
            import tkinter as tk
            import types
            from campaign_editor.gui_map import MapView
            root = tk.Tk()
        except Exception as e:                        # no tkinter / display / Pillow (CI): not tested here
            self.skipTest("no window: %s" % e)
        try:
            c = tk.Canvas(root)
            scroll = c.create_rectangle(100, 100, 110, 115, tags=("script", "script:a"))
            c.create_text(115, 107, text="A long script title", anchor="w", tags=("script", "script:a"))
            v = types.SimpleNamespace(canvas=c, _hot=None, _hot_k=1.0, _hot_at=None, GROW=MapView.GROW)
            for _ in range(10):
                for near in (0.2, 0.5, 0.9, 1.0, 0.6):
                    MapView._grow(v, "script:a", near)
                MapView._grow(v, None)
            self.assertEqual([round(x, 3) for x in c.coords(scroll)], [100, 100, 110, 115])
        finally:
            root.destroy()


class StratMoveAtFullSize(unittest.TestCase):
    def test_a_move_kept_at_the_skeletons_size_is_put_back_to_the_models(self):
        """A report (EB II): the pack keeps strat_named_with_army's moves at 0.7 - posed on the full-size
        model as they were, every bone stood 0.7 of its length from its parent and the figures looked pressed
        together. The offsets go back to full size; descr_model_strat.txt's scale makes the figure smaller after."""
        try:
            import numpy  # noqa: F401  (the 3D map's loader needs it; release.yml's Windows test job has none)
        except ImportError:
            self.skipTest("NumPy")
        from campaign_editor import animations as AN
        from campaign_editor import mapmodels as MM

        class Move:
            frames, scale = 1, 0.7

            def rotations(self, k):
                return [(0.0, 0.0, 0.0, 1.0)] * 2

            def offsets(self, k):
                return [(0.0, 0.7, 0.0), None]

        with mock.patch.object(AN, "of_skeleton", lambda mod, s: [("stand_a_idle", "x.cas")]), \
                mock.patch.object(AN, "find", lambda mod, f, scale=None: Move()):
            pose = MM.Loader(None)._stand("strat_named_with_army").full_size()
        self.assertAlmostEqual(pose.offsets[0][1], 1.0)
        self.assertIsNone(pose.offsets[1])
