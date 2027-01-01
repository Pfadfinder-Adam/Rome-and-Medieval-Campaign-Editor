# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The faster ways of reading and drawing give exactly what the plain ways gave: each is compared here with a
straightforward reading of the same tiny files."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.minimod import make as make_minimod   # noqa: E402
from campaign_editor.textio import TextFile, tokens   # noqa: E402
import importlib.util

HAVE_PIL = importlib.util.find_spec("PIL") is not None

STRAT = """campaign\t\timperial_campaign
playable
\talpha
end
unlockable
end
nonplayable
\tslave ; the rebels
end
fort 10, 12 permanent name Old Fort
landmark pharos 7, 8
watchtower,3 4
;fort 1 1
faction\talpha, balanced smith
denari 1000
settlement castle
{
\tlevel town
\tregion ; no name here
\tregion A_R
\tyear_founded 0
\tgarrisoned_army
\tunit\t\tTown Militia\t\texp 3 armour 1 weapon_lvl 0
\t; a comment between
\tunit Peasants exp 0 armour 0 weapon_lvl 0
\tgarrisoned_army
\tbuilding
\t{
\t\ttype core_building wooden_pallisade
\t}
}
character\tsub_faction alpha, Marcus, named character, leader, age 30, , x 5, y 6
army
unit\t\tGeneral\t\texp 1 armour 0 weapon_lvl 0
character_record\tLucia, female, age 20, alive, never_a_leader
relative\tMarcus, Lucia, end
watchtower 9 9
faction\tslave, balanced smith
settlement
{
\tlevel village
\tregion B_R
}
character\tSpy, spy, age 20, , x 1, y 1

;; diplomacy
core_attitudes\talpha, 100\tslave
"""


def plain_strat(f):
    """The index as the first, slow reading built it: every line's words read again for each question."""
    lines = f.texts()

    def head(l):
        t = tokens(l)
        return t[0] if t else ""
    return [head(l) for l in lines]


class SpeedTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)

    def tearDown(self):
        shutil.rmtree(self.root)

    def _strat_file(self, text=STRAT, cr=False):
        p = os.path.join(self.root, "descr_strat.txt")
        with open(p, "wb") as fh:
            fh.write(text.replace("\n", "\r\n" if cr else "\n").encode("latin-1"))
        return TextFile.load(p)

    def test_strat_index_reads_the_same(self):
        """descr_strat's index (its first words worked out once) finds the same lists, towns, garrisons, characters
        and forts as reading each line's words every time."""
        from campaign_editor import strat as S
        for cr in (False, True):
            f = self._strat_file(cr=cr)
            s = S.Strat(f)
            self.assertEqual(s._heads, plain_strat(f))
            self.assertEqual([x[1] for x in s.playable["items"]], ["alpha"])
            self.assertEqual([x[1] for x in s.nonplayable["items"]], ["slave"])
            self.assertEqual(s.unlockable["items"], [])
            self.assertEqual([fb.name for fb in s.factions], ["alpha", "slave"])
            town = s.factions[0].settlements[0]
            self.assertEqual(town.region, "A_R")
            self.assertEqual(town.garrison, ["Town Militia", "Peasants"])
            self.assertEqual(town.garrison_entries, ["Town Militia|3|1|0", "Peasants"])
            lines = f.texts()
            self.assertEqual(S.garrison_lines(lines, town.start, town.end),
                             (town.garrison_at, town.garrison_units, town.garrison_end))
            self.assertEqual(lines[town.garrison_end], "\tbuilding")
            self.assertEqual([(c.name, c.kind, c.role, c.xy) for fb in s.factions for c in fb.characters],
                             [("Marcus", "named character", "leader", (5, 6)), ("Spy", "spy", None, (1, 1))])
            self.assertEqual([(x.kind, x.type, x.xy, x.owner) for x in s.forts],
                             [("fort", "", (10, 12), None), ("landmark", "pharos", (7, 8), None),
                              ("watchtower", "", (9, 9), "alpha")])
            self.assertEqual(s.diplomacy_start, lines.index("core_attitudes\talpha, 100\tslave"))

    def test_texts_keep_one_line_end(self):
        f = self._strat_file(cr=True)
        f.raw.append("last\r\r")
        self.assertEqual(f.texts(), [f.text(i) for i in range(len(f.raw))])
        self.assertEqual(f.texts()[-1], "last\r")

    def test_family_read_on_a_given_index(self):
        """Check hands its one index of descr_strat to every faction's family: the same family as read alone."""
        from campaign_editor import family as FM
        from campaign_editor.strat import Strat
        f = self._strat_file()
        s = Strat(f)

        def plain(fam):
            return {k: [vars(p) for p in v] if k == "people" else v for k, v in fam.items()}
        for fb in s.factions:
            self.assertEqual(plain(FM.read(f, fb.name)), plain(FM.read(f, fb.name, s)))

    def test_skeleton_table_kept_while_the_file_stays(self):
        """descr_skeleton.txt is read once while its text stays the same (Check asked it once per skeleton); a
        changed file is read again; a child's own lines take its parent's places by name in any letter case."""
        from campaign_editor import animations as AN
        from campaign_editor.moddata import ModData
        p = os.path.join(self.root, "data", "descr_skeleton.txt")
        text = ("type base\nanim stand data/a/stand.cas\nanim Run data/a/run.cas\nanim run data/a/run2.cas\n"
                "type Kid ; a child\nparent BASE\nanim RUN data/b/run.cas\nanim swim data/b/swim.cas\n")
        with open(p, "w") as fh:
            fh.write(text)
        mod = ModData(os.path.join(self.root, "data"))
        want = [("stand", "data/a/stand.cas"), ("RUN", "data/b/run.cas"), ("swim", "data/b/swim.cas")]
        self.assertEqual(AN.skeleton_anims(mod, "Kid"), want)
        self.assertEqual(AN.skeleton_anims(mod, "kid"), want)
        AN.skeleton_anims(mod, "Kid").append(("x", "y"))          # a caller's list is its own
        self.assertEqual(AN._skeleton_table(mod, "descr_skeleton.txt")["Kid"], want)
        with open(p, "w") as fh:
            fh.write(text.replace("data/b/swim.cas", "data/c/swim.cas"))
        self.assertEqual(AN.skeleton_anims(mod, "Kid")[-1], ("swim", "data/c/swim.cas"))
        self.assertEqual(AN.skeletons(mod)["kid"][-1], ("swim", "data/c/swim.cas"))

    def test_unit_and_building_blocks_follow_the_text(self):
        """The unit and building blocks are worked out once per text: the same blocks, a list of the caller's own,
        and read again once the file's lines change (a unit added in memory)."""
        from campaign_editor import editors as E
        p = os.path.join(self.root, "edu.txt")
        with open(p, "w") as fh:
            fh.write("; type commented\ntype   a one ; x\ndictionary a\n\ntype b\nsoldier b_type, 1\n")
        f = TextFile.load(p)
        self.assertEqual(E.unit_blocks(f), [("a one", 1, 4), ("b", 4, 7)])
        E.unit_blocks(f).clear()
        self.assertEqual(len(E.unit_blocks(f)), 2)
        f.insert(len(f.raw), ["type c"])
        self.assertEqual(E.unit_blocks(f)[-1], ("c", 7, 8))
        p = os.path.join(self.root, "edb.txt")
        with open(p, "w") as fh:
            fh.write("building core ; {\n{\n  levels a b\n  {\n  }\n}\nbuilding x\n{ }\nbuilding\n")
        f = TextFile.load(p)
        self.assertEqual(E.building_blocks(f), [("core", 0, 6), ("x", 6, 8)])
        f.set(6, "building y")
        self.assertEqual(E.building_blocks(f)[-1], ("y", 6, 8))

    def test_rehearsal_on_several_cores_gives_the_one_core_result(self):
        """The deep Check rehearses the factions side by side in processes of their own: the same failures in the
        same order as one after another; with no process to be had it runs here, without a word."""
        from unittest import mock
        from campaign_editor import check as C, cores
        from campaign_editor.build import build
        from campaign_editor.moddata import ModData
        data = os.path.join(self.root, "data")
        build(ModData(data), "test", "alpha", "beta", {"start": {"regions": ["B_R"], "leader": {"name": "Boris"}}}
              ).apply()                                           # two factions to rehearse
        one = C.rehearse(data, "test", workers=1)
        steps = []
        self.assertEqual(C.rehearse(data, "test", step=steps.append, workers=2), one)
        self.assertEqual(steps, ["rehearsing alpha (1/2)...", "rehearsing beta (2/2)..."])
        with mock.patch.object(cores, "_in_processes", side_effect=OSError("no processes here")):
            self.assertEqual(C.rehearse(data, "test", workers=2), one)
        self.assertEqual(cores.run_all(pow, [(2, 3), (3, 2), (5, 1)], workers=2), [8, 9, 5])
        self.assertEqual(cores.workers_for(1), 1)

    def test_max_filter_by_rows_and_columns_is_pillows(self):
        """The faction-select map's 'near the sea' band: the wide max filter worked out by rows then columns gives
        Pillow's MaxFilter byte for byte (the edges too), on masks and on any grey."""
        try:
            import numpy as np
            from PIL import Image, ImageFilter
        except ImportError as e:
            self.skipTest(str(e))
        from campaign_editor.factionart import max_filtered
        rng = np.random.default_rng(7)
        for shape, size in (((37, 53), 5), ((120, 90), 25), ((7, 9), 11), ((1, 1), 7), ((64, 3), 3)):
            for a in ((rng.random(shape) > 0.97).astype(np.uint8) * 255, rng.integers(0, 256, shape, dtype=np.uint8)):
                im = Image.fromarray(a)
                self.assertEqual(max_filtered(im, size).tobytes(), im.filter(ImageFilter.MaxFilter(size)).tobytes())

    def test_ground_blend_by_parts_is_the_whole_blend(self):
        """The 3D map's and the minimap's ground textures are mixed per ground only over the rows and columns where
        that ground can weigh anything: the same picture, to the bit, as mixing each over the whole map."""
        try:
            import numpy as np
            from campaign_editor import terrain3d as T3
        except ImportError as e:
            self.skipTest(str(e))

        def whole(tex, gi, ci, k, period, bh, bw, rng):       # the blend as it was: every ground over the whole map
            H, W = gi.shape
            yy = np.broadcast_to((np.arange(bh) % period)[:, None], (bh, bw))
            xx = np.broadcast_to((np.arange(bw) % period)[None, :], (bh, bw))
            pair = np.where(gi < 0, -1, ci * tex.shape[1] + gi)
            wobble = 1.0 + 0.8 * T3._smooth_up(rng.uniform(-1, 1, (H, W)).astype(np.float32), k)[:bh, :bw]
            out = np.zeros((bh, bw, 3), np.float32)
            total = np.full((bh, bw), 1e-6, np.float32)
            for p in np.unique(pair):
                if p < 0:
                    continue
                w = T3._smooth_up(T3._box3((pair == p).astype(np.float32)), k)[:bh, :bw]
                w = np.clip(w * wobble, 0, None) ** 2
                if not w.any():
                    continue
                c, g = divmod(int(p), tex.shape[1])
                out += w[..., None] * tex[c, g][yy, xx]
                total += w
            out += (total <= 1e-6)[..., None] * tex[0, 0][yy, xx]
            return out / total[..., None]
        rng = np.random.default_rng(5)
        for (H, W), k in (((9, 13), 3), ((17, 11), 4), ((5, 6), 1), ((12, 12), 6)):
            tex = rng.uniform(0, 255, (2, 5, 8, 8, 3)).astype(np.float32)
            gi = rng.integers(-1, 5, (H, W)).astype(np.int32)
            gi[: H // 2, : W // 2] = 2                            # a ground of its own in one corner
            gi[-1, -1] = 4
            ci = rng.integers(0, 2, (H, W)).astype(np.int32)
            a = T3._blended(tex, gi, ci, k, 8, H * k, W * k, np.random.default_rng(1))
            b = whole(tex, gi, ci, k, 8, H * k, W * k, np.random.default_rng(1))
            self.assertEqual(a.tobytes(), b.tobytes())
            self.assertEqual(T3._smooth_up(gi.astype(np.float32), k, (2, 5, 1, 7)).tobytes(),
                             T3._smooth_up(gi.astype(np.float32), k)[2:5, 1:7].tobytes())

    def _app(self):
        try:
            from campaign_editor import gui
            app = gui.App()
        except Exception as e:                        # no tkinter / no display
            self.skipTest("no tkinter window: %s" % e)
        self.addCleanup(app.destroy)
        return app

    def test_maps_reads_the_map_once_per_switch(self):
        """Switching to Maps hides the faction tabs, which changes the tab on show several times in a row: the map
        is read and drawn once for them all (it was once per change - seconds on a big mod), and it is drawn."""
        from unittest import mock
        app = self._app()
        with mock.patch("tkinter.messagebox.showinfo"), mock.patch("tkinter.messagebox.showwarning"), \
                mock.patch("tkinter.messagebox.showerror"), mock.patch("tkinter.messagebox.askyesno",
                                                                      return_value=False):
            app.v_path.set(os.path.join(self.root, "data"))
            app.load()
            app.update()
            calls = []
            orig = app.show_map
            app.show_map = lambda: (calls.append(1), orig())[1]
            app.v_work.set("map")
            app.work_changed()
            for _ in range(5):
                app.update()
            self.assertLessEqual(len(calls), 2)                 # work_changed's own, then the tab's once
            self.assertEqual(app.tab_name(), "Map")
            self.assertTrue(app.map_view.canvas.find_withtag("bg"))
            app.v_work.set("edit")
            app.work_changed()
            app.update()
            calls.clear()
            app.nb.select([app.nb.tab(t, "text").strip() for t in app.nb.tabs()].index("Map"))
            app.update()
            self.assertEqual(len(calls), 1)                     # a tab picked by hand still opens at once

    @unittest.skipUnless(HAVE_PIL, "Pillow is not installed")

    def test_a_brought_faction_is_built_off_the_window(self):
        """Preview of a New faction brought from another mod: the faction is built in the background (a minute on a
        big mod, the window stood still), with the busy bar; the Preview then shows that very plan - built once."""
        import threading
        import time
        from unittest import mock
        from campaign_editor import gui
        app = self._app()
        with mock.patch("tkinter.messagebox.showinfo"), mock.patch("tkinter.messagebox.showwarning"), \
                mock.patch("tkinter.messagebox.showerror"), mock.patch("tkinter.messagebox.askyesno",
                                                                      return_value=False):
            app.v_path.set(os.path.join(self.root, "data"))
            app.load()
            app.update()
            built, shown = [], []

            class Plan:
                warnings = []

                def report(self):
                    return "the brought faction"

            def build(mod, campaign, template, name, opts):
                built.append(threading.current_thread() is threading.main_thread())
                from campaign_editor import factionbring
                factionbring._step("its units")
                time.sleep(0.3)
                return Plan()
            opts = {"bring": {"src": "/elsewhere/data", "faction": "britons"}, "start": {"regions": ["B_R"]}}
            with mock.patch.object(gui, "build", build), \
                    mock.patch.object(app, "pending_parts", return_value=[("faction", "New faction")]), \
                    mock.patch.object(app, "gather", return_value=("alpha", "beta", opts)), \
                    mock.patch.object(app, "map_only", return_value=False), \
                    mock.patch.object(app, "editing", return_value=False), \
                    mock.patch.object(app, "show_text", lambda title, text, **k: shown.append(text)):
                app.preview()
                self.assertEqual(shown, [])                      # the window goes on meanwhile
                self.assertTrue(app._busy_n)
                app.preview()                                    # a second click while it runs: nothing more
                for _ in range(100):
                    app.update()
                    if shown:
                        break
                    time.sleep(0.05)
            self.assertEqual(built, [False])
            self.assertEqual(shown, ["the brought faction"])
            self.assertFalse(app._busy_n)

    def test_check_report_unchanged_on_the_tiny_mod(self):
        from campaign_editor.check import check_mod
        from campaign_editor.moddata import ModData
        mod = ModData(os.path.join(self.root, "data"))
        a = [l for l in check_mod(mod, "test").splitlines() if not l.startswith("(")]
        b = [l for l in check_mod(ModData(mod.data), "test").splitlines() if not l.startswith("(")]
        self.assertEqual(a, b)
        self.assertTrue(any(l.startswith("FACTIONS:") for l in a))


if __name__ == "__main__":
    unittest.main()
