# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""End-to-end checks of the picture tools: unit cards, sprite sheets, wonders, the x3 upscale, the interface's own
pictures and packs - what a button writes is whole and where the game reads it."""

import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.moddata import ModData                 # noqa: E402

HAVE_PIL = importlib.util.find_spec("PIL") is not None

LANDMARKS = """; wonders
type\t\t\t\tpharos
item\t\t\t\tdata/models_strat/wonder_pharos.cas
image\t\t\t\tdata/ui/wonders/pharos.tga
movie\t\t\t\tdata/fmv/wonders/wonder_pharos.wmv
"""


def _write(path, text="", data=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data if data is not None else text.encode("latin-1"))


class TestE2EG(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.game = os.path.join(self.tmp, "Rome")
        _write(os.path.join(self.game, "RomeTW.exe"))
        self.data = os.path.join(self.game, "data")
        _write(os.path.join(self.data, "descr_sm_factions.txt"), "faction romans_julii\n")
        self.mod = os.path.join(self.game, "thin")
        os.makedirs(os.path.join(self.mod, "data", "text"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_wonders_of_the_game_found_on_a_thin_mod(self):
        """A mod holding only its changes: the game's wonders are still offered on the Map and shown (their
        picture too) - the game reads descr_sm_landmarks.txt and ui/wonders from its own data."""
        from campaign_editor import forts as FT
        from campaign_editor import wonders as W
        _write(os.path.join(self.data, "descr_sm_landmarks.txt"), LANDMARKS)
        _write(os.path.join(self.data, "ui", "wonders", "pharos.tga"), data=b"x")
        mod = ModData(self.mod)
        self.assertIsNotNone(mod.under)
        self.assertEqual(FT.landmark_types(mod), ["pharos"])
        self.assertEqual(list(W.types(mod)), ["pharos"])
        self.assertTrue(W.info(mod, "pharos")["image"].endswith("pharos.tga"))
        # the mod's own picture wins over the game's
        _write(os.path.join(self.mod, "data", "ui", "wonders", "pharos.tga"), data=b"y")
        self.assertTrue(W.info(ModData(self.mod), "pharos")["image"].startswith(os.path.join(self.mod, "data")))

    @unittest.skipUnless(HAVE_PIL, "Pillow is not installed")
    def test_card_save_a_copy_into_a_refusing_place_says_so(self):
        """Make a card... > Save a copy... into a folder that is not there (or as a kind Pillow cannot write): a
        message saying it was not saved - not the editor's fault window."""
        from types import SimpleNamespace
        from unittest import mock
        from PIL import Image
        from campaign_editor import gui_cardmaker as GC
        fake = SimpleNamespace(what="card", picture=lambda: Image.new("RGBA", (48, 64)))
        for out in (os.path.join(self.tmp, "no", "such", "card.png"), os.path.join(self.tmp, "card.xyz")):
            with mock.patch.object(GC.filedialog, "asksaveasfilename", return_value=out), \
                    mock.patch.object(GC.messagebox, "showerror") as said:
                GC.CardMaker.save_copy(fake)
            self.assertEqual(said.call_count, 1, out)
            self.assertIn("could not be saved", said.call_args[0][1])


if __name__ == "__main__":
    unittest.main()
