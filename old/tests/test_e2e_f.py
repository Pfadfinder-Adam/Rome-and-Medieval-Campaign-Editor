# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""End-to-end fixes of the faction's pictures and people (Recolour, the Art tab, Family tree, characters added on
the map), each on a tiny synthetic mod or a picture made here."""

import importlib.util
import io
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

HAVE_PIL = importlib.util.find_spec("PIL") is not None


@unittest.skipUnless(HAVE_PIL, "Pillow is not installed")
class DdsKeptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _like(self, fmt):
        """A DDS of the game's kind (fmt, a full mipmap chain) with soft see-through edges."""
        from PIL import Image, ImageDraw
        im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for r in range(28, 0, -2):
            d.ellipse((32 - r, 32 - r, 32 + r, 32 + r), fill=(200, 30 + 4 * r, 40, 255 - 8 * r))
        levels, head, w = [], None, 64
        while True:
            b = io.BytesIO()
            im.resize((w, w), Image.LANCZOS).save(b, format="DDS", pixel_format=fmt)
            head = head or bytearray(b.getvalue()[:128])
            levels.append(b.getvalue()[128:])
            if w == 1:
                break
            w //= 2
        head[8:12] = (int.from_bytes(head[8:12], "little") | 0x20000).to_bytes(4, "little")
        head[28:32] = len(levels).to_bytes(4, "little")
        path = os.path.join(self.tmp, "like.tga.dds")
        with open(path, "wb") as fh:
            fh.write(bytes(head) + b"".join(levels))
        return path

    def test_a_picture_written_unchanged_keeps_its_bytes_and_a_change_stays_where_it_is(self):
        """Recolour and the Art tab write DDS pictures through Pillow's encoder: untouched see-through moved by up
        to 51 of 255 (flag symbols, far-away sprites) and the shared flag sheet wore every other faction's flag
        down at each write. The blocks of the picture that did not change keep the file's own bytes."""
        from PIL import Image
        from campaign_editor.factionart import image_dds
        from campaign_editor.recolour import read_picture
        for fmt in ("DXT5", "DXT1"):
            like = self._like(fmt)
            with open(like, "rb") as fh:
                old = fh.read()
            im = read_picture(like)
            self.assertEqual(image_dds(im, like)[128:], old[128:], fmt)
            changed = im.copy()
            changed.paste((0, 0, 255, 255), (0, 0, 8, 8))
            new = image_dds(changed, like)
            self.assertEqual(len(new), len(old))
            a = Image.open(io.BytesIO(new)).convert("RGBA")
            b = Image.open(io.BytesIO(old)).convert("RGBA")
            for y in range(64):
                for x in range(64):
                    if x >= 8 or y >= 8:
                        self.assertEqual(a.getpixel((x, y)), b.getpixel((x, y)), (fmt, x, y))
            self.assertEqual(a.getpixel((2, 2))[2], 255)


@unittest.skipUnless(HAVE_PIL, "Pillow is not installed")
class ArtTabTest(unittest.TestCase):
    def setUp(self):
        from campaign_editor.minimod import make
        self.root = tempfile.mkdtemp()
        self.data = make(self.root)

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_an_emblem_picture_of_a_shared_loading_logo_is_shown_by_the_game(self):
        """Faction emblem / Banner... put their pictures among the Art picks without the line that names them: a
        loading-screen logo the faction shares (Medieval II: England and the Normans) was written as the faction's
        own copy while its loading_logo line kept naming the old file - the game never showed it. The made picture
        is a pick like Replace...'s: written in the old one's size and depth, the faction's line pointed at it,
        the other faction's left on the old file."""
        from PIL import Image
        from campaign_editor import factionart as FA
        from campaign_editor.edit import edit
        from campaign_editor.minimod import SM, write
        from campaign_editor.moddata import ModData
        logo = "loading_logo\t\tloading_screen/symbols/symbol128_alpha.tga\n"
        write(os.path.join(self.data, "descr_sm_factions.txt"), SM.replace(
            "blue 6\n", "blue 6\n" + logo).replace("barbarian\n", "barbarian\n" + logo))
        old = os.path.join(self.data, "loading_screen", "symbols", "symbol128_alpha.tga")
        os.makedirs(os.path.dirname(old))
        Image.new("RGBA", (128, 128), (1, 2, 3, 0)).save(old)
        src = os.path.join(self.root, "emblem.png")
        Image.new("RGBA", (128, 128), (200, 10, 10, 255)).save(src)
        mod = ModData(self.data)
        p = next(p for p in FA.faction_pictures(mod, "test", "alpha") if p.get("link") == ["sm_factions",
                                                                                              "loading_logo"])
        picks = {}
        target = FA.put_pick(picks, p, "alpha", "alpha", src)
        self.assertNotEqual(target, p["rel"])
        edit(mod, "test", "alpha", {"art": picks}).apply()
        with open(os.path.join(self.data, "descr_sm_factions.txt"), encoding="latin-1") as fh:
            lines = [l.split() for l in fh.read().splitlines() if l.startswith("loading_logo")]
        self.assertEqual(lines[0][1], target)
        self.assertEqual(lines[1][1], "loading_screen/symbols/symbol128_alpha.tga")
        with Image.open(os.path.join(self.data, *target.split("/"))) as im:
            self.assertEqual((im.size, im.mode), ((128, 128), "RGBA"))
            self.assertEqual(im.getpixel((5, 5)), (200, 10, 10, 255))
        picks = {}
        mine = dict(p, shared=[], link=["sm_factions", "loading_logo"])      # its own: the file itself, no line
        self.assertEqual(FA.put_pick(picks, mine, "alpha", "alpha", src), p["rel"])
        self.assertEqual(picks[p["rel"]], src)
    def test_a_picture_named_after_the_faction_that_only_another_faction_uses_is_not_its_own(self):
        """After a faction got its own copy of a loading logo it shared, the old file (still named after it) was
        listed as its picture again, found by its name: Replace and Faction emblem wrote into the other faction's
        logo. A file only other factions' lines name is theirs; the vanilla lists are unchanged by this."""
        from PIL import Image
        from campaign_editor import factionart as FA
        from campaign_editor.minimod import SM, write
        from campaign_editor.moddata import ModData
        sym = os.path.join(self.data, "loading_screen", "symbols")
        os.makedirs(sym)
        for n in ("symbol128_alpha.tga", "symbol128_alpha_alpha.tga"):
            Image.new("RGBA", (128, 128), (1, 2, 3, 255)).save(os.path.join(sym, n))
        write(os.path.join(self.data, "descr_sm_factions.txt"), SM.replace(
            "blue 6\n", "blue 6\nloading_logo\t\tloading_screen/symbols/symbol128_alpha_alpha.tga\n").replace(
            "barbarian\n", "barbarian\nloading_logo\t\tloading_screen/symbols/symbol128_alpha.tga\n"))
        rels = [p["rel"] for p in FA.faction_pictures(ModData(self.data), "test", "alpha")]
        self.assertIn("loading_screen/symbols/symbol128_alpha_alpha.tga", rels)
        self.assertNotIn("loading_screen/symbols/symbol128_alpha.tga", rels)
        write(os.path.join(self.data, "descr_sm_factions.txt"), SM)     # named by no line: found by its name
        rels = [p["rel"] for p in FA.faction_pictures(ModData(self.data), "test", "alpha")]
        self.assertIn("loading_screen/symbols/symbol128_alpha.tga", rels)

class MapCharactersTest(unittest.TestCase):
    def setUp(self):
        from campaign_editor.minimod import CHARACTER, make, write
        self.root = tempfile.mkdtemp()
        self.data = make(self.root)
        write(os.path.join(self.data, "descr_character.txt"), CHARACTER + "\ntype\t\theretic\nfaction\t\tslave\n")

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_an_agent_type_the_faction_has_none_of_is_refused(self):
        """Add army / fleet / agent on the map offered every agent type of the mod to every faction: Medieval II
        England got a heretic, witch and inquisitor, the rebels a princess, merchant and priest - types
        descr_character.txt gives them none of, so the game cannot make them ('Descr link error: character type
        is not valid for this faction'). Refused with the reason; a type the file has no block for is not judged;
        a faction the write adds to descr_character.txt counts."""
        from campaign_editor.moddata import ModData
        from campaign_editor.plan import Plan
        from campaign_editor.start import extra_characters, kind_problem
        mod = ModData(self.data)
        self.assertIn("alpha has no heretic", kind_problem(mod, "heretic", "alpha"))
        self.assertIsNone(kind_problem(mod, "heretic", "slave"))
        self.assertIsNone(kind_problem(mod, "named character", "alpha"))
        self.assertIsNone(kind_problem(mod, "spy", "alpha"))                  # no 'type spy' block: not judged
        plan = Plan(mod, "map", "map", {})
        f = plan.edit(mod.campaign_file("test", "descr_strat.txt"))
        with self.assertRaises(ValueError) as e:
            extra_characters(plan, f, "test", [{"kind": "heretic", "name": "Aaron", "xy": (1, 1)}], {}, set(),
                             owner="alpha")
        self.assertIn("descr_character.txt", str(e.exception))
        ch = plan.edit(mod.file("character"))
        ch.raw.append(ch.make("faction\t\talpha"))
        self.assertIsNone(kind_problem(mod, "heretic", "alpha", plan))


if __name__ == "__main__":
    unittest.main()
