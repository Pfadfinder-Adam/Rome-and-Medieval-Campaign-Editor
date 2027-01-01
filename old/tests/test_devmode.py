# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The live-edit mode (--dev): the word is taken out of the arguments, a file that does not compile holds the restart
back with its line, a good one lets it go."""
import os
import tempfile
import unittest

from campaign_editor import devmode


class DevModeTest(unittest.TestCase):
    def tearDown(self):
        os.environ.pop("RMCE_DEV", None)

    def test_the_word_turns_it_on_and_is_taken_out(self):
        argv = ["campaign_editor.py", "--dev"]
        self.assertTrue(devmode.take_arg(argv))
        self.assertEqual(argv, ["campaign_editor.py"])            # no arguments left: the window, not the CLI
        os.environ.pop("RMCE_DEV")
        argv = ["campaign_editor.py", "list", "--data", "x"]
        self.assertFalse(devmode.take_arg(argv))
        self.assertEqual(len(argv), 4)

    def test_a_typing_error_holds_the_restart(self):
        with tempfile.TemporaryDirectory() as d:
            good, bad = os.path.join(d, "good.py"), os.path.join(d, "bad.py")
            with open(good, "w") as fh:
                fh.write("x = 1\n")
            with open(bad, "w") as fh:
                fh.write("x = 1\ny = (\n")
            self.assertIsNone(devmode._bad([good]))
            self.assertIn("bad.py line", devmode._bad([good, bad]))

    def test_it_watches_its_own_files(self):
        stamps = devmode._stamps()
        self.assertTrue(any(p.endswith("devmode.py") for p in stamps))
        self.assertFalse(any("__pycache__" in p for p in stamps))


if __name__ == "__main__":
    unittest.main()
