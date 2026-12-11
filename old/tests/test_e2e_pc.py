# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""Faults found by the checks on a Windows PC with the real games (devtests): one test each."""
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


if __name__ == "__main__":
    unittest.main()
