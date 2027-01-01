# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Fixes of faction pictures, colours, the 3D viewer, voices and settings windows (on the tiny synthetic mod)."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.minimod import SM, write, make as make_minimod  # noqa: E402
from campaign_editor.moddata import ModData                          # noqa: E402
import importlib.util

HAVE_PIL = importlib.util.find_spec("PIL") is not None

# Barbarian Invasion's Goths: the second comma left out of the primary colour line
# a Medieval II man's 20 bones and each one's parent (the game's own skeletons)
MAN_BONES = ("bone_pelvis", "bone_RThigh", "bone_Rlowerleg", "bone_Rfoot", "bone_abs", "bone_torso", "bone_head",
             "bone_jaw", "bone_eyebrow", "bone_Rclavical", "bone_Rupperarm", "bone_Relbow", "bone_Rhand",
             "bone_Lclavical", "bone_Lupperarm", "bone_Lelbow", "bone_Lhand", "bone_LThigh", "bone_Llowerleg",
             "bone_Lfoot")
MAN_PARENTS = (-1, 0, 1, 2, 0, 4, 5, 6, 6, 5, 9, 10, 11, 5, 13, 14, 15, 0, 17, 18)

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

    @unittest.skipUnless(HAVE_PIL, "Pillow is not installed")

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

    @unittest.skipUnless(HAVE_PIL, "Pillow is not installed")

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

    @unittest.skipUnless(HAVE_PIL, "Pillow is not installed")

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

    def _art_stub(self, ran):
        """An Art tab without a window: the app's long work recorded, not run (the test runs it as the thread would)."""
        from types import SimpleNamespace as NS
        mod = ModData(self.root)
        status = {"text": ""}
        app = NS(mod=mod, v_campaign=NS(get=lambda: "test"), chosen=["A_R"], strat=None,
                 colours={"primary": (200, 30, 30), "secondary": (10, 220, 10)}, art_replace={},
                 remember=lambda: None, status=NS(set=lambda t: status.__setitem__("text", t),
                                                   get=lambda: status["text"]),
                 run_long=lambda title, work, done, window=None: ran.append((title, work, done)))
        return NS(app=app, _names=lambda: ("alpha", None), _template_primary=lambda key="primary_colour": None,
                  load=lambda: ran.append("load"))

    @unittest.skipUnless(HAVE_PIL, "Pillow is not installed")

    def test_draw_from_the_map_runs_off_the_window_thread(self):
        """Draw from the map: the drawing (seconds on a big map) runs as long work beside the window, which stays
        responsive and shows the progress; the picture is taken when it is done."""
        from unittest import mock
        from campaign_editor import gui_art, log
        ran = []
        stub = self._art_stub(ran)
        target = os.path.join(self.root, "data", "world", "maps", "campaign", "test", "map_alpha.tga")
        with mock.patch.object(log, "home", lambda: self.root):
            with mock.patch.object(gui_art.FA, "map_drawing", side_effect=AssertionError("drawn on the window")):
                gui_art.ArtEditor.draw_start_map(stub, target, None)
            self.assertEqual(len(ran), 1)                       # handed to the long-work runner, nothing drawn yet
            title, work, done = ran[0]
            self.assertTrue(work(lambda text: None))
            done(True, None)
        self.assertTrue(os.path.isfile(stub.app.art_replace[target]))
        self.assertIn("load", ran)

    def test_select_map_preview_runs_off_the_window_thread(self):
        """The Art tab's campaign-select map preview: drawn as long work too (learning where the map lies in a
        Medieval II mod's pictures takes seconds the first time); an older drawing that ends after a newer one
        started is dropped."""
        from types import SimpleNamespace as NS
        from unittest import mock
        from campaign_editor import gui_art
        ran, shown = [], []
        stub = self._art_stub(ran)
        stub.app.sel_map = {}
        stub.v_draw = NS(set=lambda v: None, get=lambda: False)
        stub.v_open = NS(get=lambda: True)
        stub.b_colour = None
        stub._state_text = lambda: None
        stub.colour = lambda: (200, 30, 30)
        stub._show_select_map = lambda im, error: shown.append(im)
        with mock.patch.object(gui_art.theme, "paint", lambda *a: None), \
                mock.patch.object(gui_art.FA, "draw_select_map", return_value="picture") as drawn:
            gui_art.ArtEditor.draw_map(stub)
            gui_art.ArtEditor.draw_map(stub)
            self.assertFalse(drawn.called)                      # nothing drawn on the window's thread
            (_, w1, d1), (_, w2, d2) = ran
            d2(w2(lambda t: None), None)
            d1(w1(lambda t: None), None)                        # the older one ends last: not shown
        self.assertEqual(shown, ["picture"])

    def test_raze_button_inside_the_capture_scroll_with_the_games_text_size(self):
        """Plugin Raze Settlement (Medieval II): the capture scroll is made for three buttons and the game gives it no
        name a script can find, so growing it never worked and the Raze button stood on the frame's bottom edge.
        The game's three buttons now make room for the 4th inside the frame each time the scroll opens. The label is
        as big as the game's own words (Verdana 10 of the 1024 x 768 layout, stretched as the game stretches its
        words), not a share of the button's height (it came out about half the size of the game's three)."""
        import re
        from campaign_editor import addons as A
        text = A.by_key("raze_settlement").template()
        code = re.sub(r'"(?:[^"\\\n]|\\.)*"', '""', re.sub(r"//[^\n]*", "", text))     # strings and comments out
        self.assertEqual(code.count("{"), code.count("}"))
        self.assertEqual(code.count("("), code.count(")"))
        self.assertNotIn("raze_grow_scroll", code)
        fit = code[code.index("function raze_fit_buttons"):]
        fit = fit[:fit.index("\nfunction ")]
        for name in ("loot_settlement_occupy_button", "loot_settlement_sack_button",
                     "loot_settlement_extermintate_button"):
            self.assertIn(name, text[text.index("function raze_fit_buttons"):])
        self.assertIn("el.height = h2", fit)
        self.assertIn("raze_fit_buttons()", code[code.index("function raze_fit_buttons") + 30:])
        self.assertIn("local RAZE_BUTTON_EM = 10", text)
        self.assertIn("RAZE_BUTTON_EM * vs[1]", code)
        # the modder's settings of the plugin still read as before
        got = A.read_settings(A.by_key("raze_settlement"), text)
        self.assertIn("RAZE_BUTTON_LABEL", got)

    def test_view_in_3d_keeps_a_quiver_weighted_0_1(self):
        """View in 3D (Medieval II): a modder's re-exported archer has its quiver's points weighted 0 / 1 with a
        filler second bone - the game reads only the first weight (the turns blend w0 / 1 - w0, the first bone's
        shift whole), so the quiver hangs on the back. The viewer read w0 + w1 and the quiver collapsed to a point
        in every animation."""
        from campaign_editor import animations as AN
        from campaign_editor import meshview as MV
        rest = [(0, 1, 0)] + [(0, 0.5, 0)] * 19
        sk = AN.Skeleton("MTW2_Bowman", MAN_PARENTS, rest, MAN_BONES)
        rot = [(0, 0, 0, 1)] * 20
        pts = [(1, 1, 0), (0, 4.5, 0), (0.2, 3.0, -0.3)]
        for pure in (True, False):
            mesh = MV.Mesh([MV.Group("Body", "x", (0, 1, 2), False)], list(pts), None)
            mesh.pure = pure
            mesh.skin = [(0, 4, 1.0, 0.0), (5, 6, 0.5, 0.5), (5, 255, 0.0, 1.0)]    # the last: the quiver, 0 / 1
            still = MV.pose_mesh(mesh, MV.Pose(rot, [None] * 20), sk)
            for got, want in zip(still.positions[2], pts[2]):
                self.assertAlmostEqual(got, want, places=5)
            lifted = MV.pose_mesh(mesh, MV.Pose(rot, [(0, 2.5, 0)] + [None] * 19), sk)   # the man a step higher
            for got, want in zip(lifted.positions[2], (0.2, 4.5, -0.3)):
                self.assertAlmostEqual(got, want, places=5)

    def test_view_in_3d_opens_rome_models_it_dropped(self):
        """View in 3D (Rome): siege engines, map resources, towers and some Barbarian Invasion men did not open, and
        shields, weapons and banner poles of some models were missing. Read as the game files are laid out: the
        root bone written 'Scene_Root', an empty text after each bone's record, a frame time that looks like a count,
        a part hung on a bone with no place of its own after it, a part whose normals are not all unit long, a
        texture repeated many times over a part (u v past 4)."""
        import struct
        from campaign_editor import meshview as MV

        def text(t):
            b = t.encode() + b"\0"
            return struct.pack("<I", len(b)) + b
        head = struct.pack("<f", 3.18) + b"\0" * 40 + bytes([2]) + struct.pack("<2I", 0, 0)
        head += struct.pack("<I", 1) + struct.pack("<f", 0.0)             # one frame, its time 0
        bones = b"".join(text(n) + struct.pack("<5I", 0, 0, 0, 0, 0) + b"\0" * 4 for n in ("Scene_Root", "bone_a"))
        rest = struct.pack("<6f", 0, 0, 0, 0, 1, 0)
        pos = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
        nrm = [(0, 0, 1), (0, 0, 1), (0.3, 0.3, 0.3)]                      # two of three unit long
        uv = [(0, 0), (10, 0), (0, 10)]
        body = struct.pack("<2H2B", 3, 1, 1, 0) + b"".join(struct.pack("<3f", *v) for v in pos + nrm)
        body += struct.pack("<3H", 0, 1, 2) + b"\0" * 4 + b"".join(struct.pack("<2f", *t) for t in uv)
        part = text("plank") + struct.pack("<I", 1) + body                  # hung on bone_a, no floats
        m = MV.read_cas(head + bones + rest + part + b"\0" * 16)
        self.assertEqual([g.name for g in m.groups], ["plank"])
        self.assertEqual(m.positions, [(0.0, 1.0, 0.0), (1.0, 1.0, 0.0), (0.0, 2.0, 0.0)])   # from bone_a's place
        self.assertEqual(m.uvs[1], (10.0, 0.0))

    def test_set_up_check_on_load_runs_off_the_window_thread(self):
        """Load on a big mod: the set-up check (problems that stop the game from starting) ran on the window's
        thread after Load and held the window ('not responding'). It runs beside it; the question comes when it is
        done, and not at all when another mod was loaded meanwhile."""
        import threading
        from types import SimpleNamespace as NS
        from unittest import mock
        try:
            from campaign_editor import gui, gamefix
        except Exception as e:                          # no tkinter / no Pillow's ImageTk
            self.skipTest("no window code here: %s" % e)
        later, asked, started, go = [], [], threading.Event(), threading.Event()

        def slow(mod, on_load=False):
            started.set()
            go.wait(5)
            return [{"id": "x"}]
        mod = ModData(self.root)
        app = NS(mod=mod, _fix_queued=True, after=lambda ms, f: later.append(f), _offer_found=asked.append)
        with mock.patch.object(gamefix, "problems", slow):
            gui.App.offer_fixes(app)                    # returns at once: the check is still running
            self.assertTrue(started.wait(5))
            self.assertEqual(asked, [])
            go.set()
            while later:
                later.pop(0)()
                if later:
                    import time
                    time.sleep(0.05)
        self.assertEqual(asked, [[{"id": "x"}]])
        # another mod loaded while it ran: no question about the old one
        asked.clear()
        app2 = NS(mod=mod, _fix_queued=True, after=lambda ms, f: later.append(f), _offer_found=asked.append)
        with mock.patch.object(gamefix, "problems", lambda m, on_load=False: [{"id": "y"}]):
            gui.App.offer_fixes(app2)
            app2.mod = NS(data=os.path.join(self.root, "another", "data"))
            import time
            time.sleep(0.1)
            while later:
                later.pop(0)()
        self.assertEqual(asked, [])

    def test_rising_regions_take_the_campaign_read_already(self):
        """Load reads descr_strat.txt once: the regions a later faction may rise in come from the same reading."""
        from unittest import mock
        from campaign_editor import emergence as EM
        from campaign_editor.strat import Strat
        mod = ModData(self.root)
        s = Strat(mod.load(mod.campaign_file("test", "descr_strat.txt")))
        with mock.patch("campaign_editor.strat.Strat", side_effect=AssertionError("read again")):
            self.assertEqual(EM.rising_regions(mod, "test", s), ["B_R"])


def _display():
    try:
        import tkinter as tk
        r = tk.Tk()
        r.destroy()
        return True
    except Exception:
        return False


@unittest.skipUnless(_display(), "needs a display (run under xvfb-run with a small screen to see it)")
class SettingsWindowTest(unittest.TestCase):

    def test_settings_window_stays_inside_the_screen(self):
        """Settings grew taller than the screen, ran under the task bar with Close out of reach: it opens inside
        the screen, its boxes scroll, Close stays in sight at the bottom, and it can be made smaller."""
        import tkinter as tk
        from campaign_editor import gui_settings
        root = tk.Tk()
        try:
            root.mod, root.map_view = None, None
            w = gui_settings.SettingsWindow(root)
            root.after(400, root.quit)
            root.mainloop()
            root.update()
            self.assertLessEqual(w.winfo_height(), w.winfo_screenheight() - 80)
            self.assertEqual(w.resizable(), (True, True))
            close = [b for b in _all(w) if b.winfo_class() == "TButton" and b.cget("text") == "Close"][0]
            self.assertLessEqual(close.winfo_rooty() + close.winfo_height(), w.winfo_rooty() + w.winfo_height())
        finally:
            root.destroy()


def _all(w):
    out, stack = [], [w]
    while stack:
        x = stack.pop()
        out.append(x)
        stack.extend(x.winfo_children())
    return out


if __name__ == "__main__":
    unittest.main()
