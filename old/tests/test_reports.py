# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The Send a report window and what it packs. No test here reaches the real report service: report.send is replaced."""

import io
import os
import shutil
import sys
import tempfile
import time
import unittest
import zipfile
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from campaign_editor import log, report, settings   # noqa: E402
from campaign_editor.moddata import ModData   # noqa: E402


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


class SentReport(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.saved = (log._home, log._path, settings._data)
        log._home, log._path, settings._data = os.path.join(self.root, "home"), None, None
        os.makedirs(os.path.join(log._home, log.LOGS))

    def tearDown(self):
        log._home, log._path, settings._data = self.saved

    def press_send(self, mod):
        """The window opened on mod, a few words written, Send pressed -> what report.send was given."""
        try:
            import tkinter as tk
            from tkinter import ttk
            from campaign_editor import gui_report
            app = tk.Tk()
        except Exception as e:                        # no tkinter / no display
            self.skipTest("no tkinter window: %s" % e)
        got = {}

        def send(data, message="", contact="", info=None, timeout=60, full=False):
            got.update(data=data, message=message, info=info)
            return "R-20261222-AAAAAA", 1
        self.addCleanup(app.destroy)
        app.withdraw()
        app.mod = mod
        settings.put("report_hide", "Bobby")
        with mock.patch.object(report, "send", send), mock.patch.object(gui_report, "messagebox"), \
                mock.patch.object(gui_report, "snap_window", return_value=False), \
                mock.patch("campaign_editor.gui_answers._fetch"):
            w = gui_report.open_report(app, message="it broke for Bobby")
            todo, button = [w], None
            while todo:
                c = todo.pop()
                todo += c.winfo_children()
                if isinstance(c, ttk.Button) and c.cget("text") == "Send":
                    button = c
            button.invoke()
            end = time.monotonic() + 20
            while w.winfo_exists() and time.monotonic() < end:
                app.update()
                time.sleep(0.01)
        self.assertTrue(got, "Send was pressed, nothing was sent")
        return got

    def test_the_words_to_hide_leave_every_part_of_the_report(self):
        """The mod's folder name went to the service as it is in the set-up lines beside the zip, though the zip and
        the message had the word cut out."""
        root = os.path.join(self.root, "Bobby mod")
        write(os.path.join(root, "data", "descr_sm_factions.txt"), "faction\tslave\nculture\tbarbarian\n")
        got = self.press_send(ModData(os.path.join(root, "data")))
        with zipfile.ZipFile(io.BytesIO(got["data"])) as z:
            inside = "\n".join(z.read(n).decode("utf-8") for n in z.namelist())
        self.assertNotIn("Bobby", inside)
        self.assertNotIn("Bobby", got["message"])
        self.assertNotIn("Bobby", str(got["info"]))
        self.assertEqual(got["info"]["mod"], report.HIDDEN + " mod")
        self.assertEqual(got["info"]["kind"], "bug")


if __name__ == "__main__":
    unittest.main()
