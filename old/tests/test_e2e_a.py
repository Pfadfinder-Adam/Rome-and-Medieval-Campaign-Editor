# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The main window's own actions end to end (load, the set-up fixes, writes, Restore, the Tools menu) - each on a
tiny mod in a temp folder."""

import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.minimod import make as make_minimod, write   # noqa: E402
from campaign_editor.moddata import ModData                      # noqa: E402


class MainWindowTest(unittest.TestCase):
    def setUp(self):
        self.game = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.game)
        write(os.path.join(self.game, "RomeTW.exe"), "exe")
        self.data = make_minimod(self.game)              # the game's own data folder, no mod of the editor's

    def _app(self):
        try:
            from campaign_editor import gui
            app = gui.App()
        except Exception as e:                            # no tkinter / no display
            self.skipTest("no tkinter window: %s" % e)
        self.addCleanup(app.destroy)
        return app

    def test_a_write_on_a_fresh_read_of_the_game_data_asks_for_an_own_mod_folder(self):
        """Found on Load's 'Put them right', Copy them in and Take them out build their plan on the loaded mod read
        afresh: the write into the game's own data still asks 'Make your own mod folder first?'."""
        from campaign_editor import gui_util, settings
        from campaign_editor.plan import Plan, backups
        from campaign_editor.textio import NotWritten
        app = self._app()
        app.mod = ModData(self.data)
        app.new_mod = lambda: None                        # the New mod folder window is not opened here
        key = os.path.normcase(os.path.dirname(os.path.abspath(self.data)))
        settings.put("own_folder_ok", [k for k in settings.get("own_folder_ok", []) or [] if k != key])
        asked = []

        def choice(parent, title, text, choices, **kw):
            asked.append(text)
            return 0                                      # 'Make my own mod folder'
        from campaign_editor import gamefix

        def fix_plan(mod, found):
            plan = Plan(mod, "setup", "setup_fix")
            plan.edit(mod.file("sm_factions"))
            return plan
        with mock.patch.object(gui_util, "ask_choice", choice), mock.patch.object(gamefix, "fix_plan", fix_plan), \
                mock.patch.object(gamefix, "grouped_words", lambda found: ["a set-up problem"]), \
                mock.patch("tkinter.messagebox.showinfo"), mock.patch("tkinter.messagebox.showwarning"), \
                mock.patch("tkinter.messagebox.showerror"):
            with self.assertRaises(NotWritten):
                app._offer_found([{"id": "x"}])            # Found on Load: 'Put them right'
        asked = asked[1:]                                 # the second question: the own mod folder
        self.assertEqual(len(asked), 1)
        self.assertIn("own mod folder", asked[0])
        self.assertEqual(backups(app.mod), [])            # nothing written, no backup

    def _buttons(self, top):
        out = {}
        for w in top.winfo_children():
            out.update(self._buttons(w))
            if w.winfo_class() == "TButton":
                out[str(w.cget("text"))] = w
        return out

    def test_save_as_and_the_ignore_list_into_a_refusing_folder_say_so(self):
        """A report's Save as... and the Scan ignore list's Save into a folder that refuses the file: a message
        saying what was not written - not the editor's fault window."""
        import tkinter as tk
        from tkinter import filedialog, messagebox
        app = self._app()
        app.mod = ModData(self.data)
        errors = []
        app.report_callback_exception = lambda *a: errors.append(a)
        gone = os.path.join(self.game, "no", "such", "folder", "report.txt")
        with mock.patch.object(messagebox, "showerror") as said, \
                mock.patch.object(filedialog, "asksaveasfilename", return_value=gone):
            app.show_text("Report", "text")
            top = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            self._buttons(top)["Save as..."].invoke()
            self.assertEqual(said.call_count, 1)
            self.assertIn("Could not write", said.call_args[0][1])
            top.destroy()
            os.makedirs(os.path.join(self.game, "CampaignEditor_ignore.txt"))      # a folder where the file goes
            app.edit_ignore()
            top = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)][-1]
            self._buttons(top)["Save"].invoke()
            self.assertEqual(said.call_count, 2)
            self.assertTrue(top.winfo_exists())                                    # kept open: the text is not lost
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
