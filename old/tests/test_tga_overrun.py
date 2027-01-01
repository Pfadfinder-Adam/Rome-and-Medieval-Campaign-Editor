# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Run-length TGAs whose last run reaches past the picture's end (EB II's ground, sky and character pictures): Pillow
refuses them ('buffer overrun'), the game reads them - and so does the editor now (tga.pil_image), so Maps > 3D draws
them instead of a plain colour / a white model."""

import os
import struct
import sys
import tempfile
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from campaign_editor import tga  # noqa: E402

try:
    import PIL.Image  # noqa: F401
    HAVE_PIL = True
except ImportError:                     # CI's test job has no Pillow
    HAVE_PIL = False


def overrunning_tga(top_down=False):
    """A 2 x 2 24-bit run-length TGA: 3 red pixels, then a run of 5 blue - 4 more than the picture holds."""
    head = struct.pack("<BBBHHBHHHHBB", 0, 0, 10, 0, 0, 0, 0, 0, 2, 2, 24, 0x20 if top_down else 0)
    return head + bytes([0x82, 0, 0, 255, 0x84, 255, 0, 0])


@unittest.skipUnless(HAVE_PIL, "needs Pillow")
class OverrunTest(unittest.TestCase):
    def test_read_as_the_game_reads_it(self):
        for top_down in (False, True):
            im = tga.pil_image(overrunning_tga(top_down), "x.tga")
            self.assertEqual(im.size, (2, 2))
            # the file's first three pixels are red, the fourth blue - bottom row first unless stored top-down
            first = [(0, 1), (1, 1), (0, 0)] if not top_down else [(0, 0), (1, 0), (0, 1)]
            last = (1, 0) if not top_down else (1, 1)
            for xy in first:
                self.assertEqual(im.getpixel(xy), (255, 0, 0))
            self.assertEqual(im.getpixel(last), (0, 0, 255))

    def test_short_file_padded(self):
        data = overrunning_tga()[:-4]                 # the blue run cut off: the rest left black, no error
        im = tga.pil_image(data, "x.tga")
        self.assertEqual(im.getpixel((1, 0)), (0, 0, 0))

    def test_not_a_picture_still_fails(self):
        with self.assertRaises((OSError, ValueError)):
            tga.pil_image(b"not a picture at all", "x.dds")

    def test_3d_map_reads_it(self):
        from campaign_editor import glmap, terrain3d
        d = tempfile.mkdtemp()
        p = os.path.join(d, "ground.tga")
        with open(p, "wb") as fh:
            fh.write(overrunning_tga())
        mod = types.SimpleNamespace(find_any=lambda rel: p if rel.endswith("ground.tga") else None)
        arr = glmap._image(mod, ["terrain/aerial_map/ground_types/ground.tga"])
        self.assertEqual(arr.shape, (2, 2, 3))
        self.assertEqual(tuple(int(v) for v in arr[0, 1]), (0, 0, 255))      # top row first
        self.assertIsNotNone(terrain3d._texture(mod, "ground.tga", 8))
        os.remove(p)
        os.rmdir(d)


if __name__ == "__main__":
    unittest.main()
