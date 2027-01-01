# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""End to end: the mod builder, new mod folders, the campaign script, events and add-ons write files the games read
(tiny mods in a temp folder)."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def put(path, data=b""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data if isinstance(data, bytes) else data.encode("latin-1"))


def read(path):
    with open(path, "rb") as fh:
        return fh.read()


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="e2e_e_")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def tiny_mod(self, script):
        camp = os.path.join(self.root, "data", "world", "maps", "campaign", "imperial_campaign")
        put(os.path.join(self.root, "data", "descr_sm_factions.txt"), "faction slave\n")
        put(os.path.join(camp, "descr_strat.txt"), "campaign imperial_campaign\n")
        put(os.path.join(camp, "campaign_script.txt"), script)
        from campaign_editor.moddata import ModData
        return ModData(os.path.join(self.root, "data"))


class NewModFolder(Base):
    def test_medieval2_mod_cfg_reads_its_own_files_first(self):
        """New mod folder on the plain Medieval II: its .cfg names the mod folder and file_first, so the game reads
        the mod's loose files before the packed vanilla copies; the .bat starts it from the game's folder."""
        from campaign_editor import newmod as NM
        put(os.path.join(self.root, "medieval2.exe"))
        put(os.path.join(self.root, "data", "descr_sm_factions.txt"), "faction slave\n")
        data, stats = NM.create_mod(os.path.join(self.root, "data"), "E2E")
        target = os.path.join(self.root, "mods", "E2E")
        self.assertEqual(os.path.abspath(data), os.path.join(target, "data"))
        cfg = read(os.path.join(target, "E2E.cfg")).decode("latin-1")
        self.assertIn("[features]\r\nmod = mods/E2E\r\n", cfg)
        self.assertIn("[io]\r\nfile_first = true\r\n", cfg)
        bat = read(os.path.join(target, "Start_E2E.bat")).decode("latin-1")
        self.assertIn('cd /d "%~dp0..\\.."', bat)
        self.assertIn("medieval2.exe @mods\\E2E\\E2E.cfg", bat)

    def test_rome_mod_bat_starts_the_mod(self):
        """New mod folder on the plain Rome with REX: <game>/<name> with a .bat that starts REX with -mod:<name>
        from the game's folder."""
        from campaign_editor import newmod as NM
        put(os.path.join(self.root, "REX.exe"))
        put(os.path.join(self.root, "data", "descr_sm_factions.txt"), "faction slave\n")
        data, _ = NM.create_mod(os.path.join(self.root, "data"), "E2E")
        self.assertTrue(os.path.isdir(os.path.join(self.root, "E2E", "data", "text")))
        bat = read(os.path.join(self.root, "E2E", "Start_E2E.bat")).decode("latin-1")
        self.assertIn('cd /d "%~dp0.."', bat)
        self.assertIn("REX.exe -nm -show_err -mod:E2E", bat)


class CampaignScript(Base):
    SCRIPT = ("script\n"
              "declare_counter my_count\n"
              "declare_counter other\n"
              "\n"
              "monitor_event FactionTurnStart FactionIsLocal\n"
              "    and I_CompareCounter my_count = 0\n"
              "    set_counter my_count 1\n"
              "end_monitor\n"
              "\n"
              "wait_monitors\n"
              "end_script\n")

    def test_counter_taken_out_but_still_used_is_said(self):
        """A declare_counter taken out while a monitor that stays reads the counter: the game looks the counter up,
        finds nothing and stops when the monitor is tested - said before Apply; the counter taken out with its
        monitor, or one nobody uses, says nothing."""
        from campaign_editor import campaignscript as CS
        from campaign_editor.plan import Plan
        mod = self.tiny_mod(self.SCRIPT)
        path = CS.path_of(mod, "imperial_campaign")
        pieces = {p["first"]: p["id"] for p in CS.read(mod.load(path))}
        plan = Plan(mod, "s", "s", {})
        self.assertEqual(CS.plan_remove(plan, path, [pieces["declare_counter my_count"]]), 1)
        said = " ".join(w for _, w in plan.warnings)
        self.assertIn("my_count", said)
        plan = Plan(mod, "s", "s", {})
        CS.plan_remove(plan, path, [pieces["declare_counter my_count"],
                                    pieces["monitor_event FactionTurnStart FactionIsLocal"]])
        self.assertFalse(plan.warnings)
        plan = Plan(mod, "s", "s", {})
        CS.plan_remove(plan, path, [pieces["declare_counter other"]])
        self.assertFalse(plan.warnings)


class ModuleBuilder(Base):
    def test_line_breaks_and_backslashes_keep_the_script_whole(self):
        """A title or message with a line break or a backslash (pasted in): the head stays comment lines and every
        string of the script is a whole Squirrel string - before, the rest of a broken comment line was code and
        a backslash made an escape the engine cannot compile, so the module never ran."""
        from campaign_editor import modbuilder as MB
        r = MB.new_recipe("Mine \\ odd")
        r["dos"] = [MB.item("do", "message", title='A "big"\nnews \\ here', body="two\nlines"),
                    MB.item("do", "log", text="x \\ y")]
        code = MB.script(r)
        head = code.split("\n\n")[0].split("\n")
        self.assertTrue(all(line.startswith("//") for line in head), head)
        for line in code.split("\n"):
            if line.lstrip().startswith("//"):
                continue
            s = line.split("//")[0] if '"' not in line else line
            i = 0
            while i < len(s):                                   # every backslash inside a string is a known escape
                if s[i] == "\\":
                    self.assertIn(s[i + 1], "tabnrvf0\\\"'x", line)
                    i += 2
                    continue
                i += 1


class Events(Base):
    def test_a_bare_date_or_position_line_is_edited(self):
        """descr_events.txt with a 'date' or 'position' line that holds nothing yet: Events writes the new date or
        place on it (it stopped with an error before) and the event still reads back in the game's order."""
        from campaign_editor import events as EV
        from campaign_editor.plan import Plan
        mod = self.tiny_mod("script\nend_script\n")
        camp = os.path.dirname(mod.in_campaign("imperial_campaign", "campaign_script.txt"))
        put(os.path.join(camp, "descr_events.txt"), "event\thistoric\ta\ndate\nposition ; here\n")
        put(os.path.join(self.root, "data", "text", "historic_events.txt"),
            "\ufeff{A_TITLE}\ta\n{A_BODY}\ta\n".encode("utf-16-le"))
        from campaign_editor.moddata import ModData
        mod = ModData(os.path.join(self.root, "data"))
        plan = Plan(mod, "e", "e", {})
        EV.apply(plan, "imperial_campaign", {"edit": {"a": {"date": "3", "position": [4, 5]}}})
        f = plan.files[EV.path_of(mod, "imperial_campaign")]
        self.assertEqual(f.texts()[:3], ["event\thistoric\ta", "date\t3", "position 4, 5 ; here"])
        self.assertEqual([(e["date"], e["position"]) for e in EV.read(f)], [("3", (4, 5))])


class CampaignRules(Base):
    def test_dates_of_a_thin_mod_campaign_are_written_as_its_own_copy(self):
        """Campaign rules on a mod New mod folder made from the plain game (it holds only its changes): the
        campaign's start date changed is written as the mod's own descr_strat.txt - it was refused with 'not in the
        mod' - and the game's file stays as it was."""
        from campaign_editor import campaignrules as CR, newmod as NM
        from campaign_editor.moddata import ModData
        from campaign_editor.plan import Plan
        put(os.path.join(self.root, "RomeTW.exe"))
        put(os.path.join(self.root, "data", "descr_sm_factions.txt"), "faction slave\n")
        game_strat = os.path.join(self.root, "data", "world", "maps", "campaign", "imperial_campaign",
                                  "descr_strat.txt")
        put(game_strat, "campaign\t\timperial_campaign\nplayable\n\tslave\nend\nstart_date\t-270 summer\n"
                        "end_date\t14 summer\ntimescale\t0.5\n\nresource\tiron, 1, 1\n")
        before = read(game_strat)
        data, _ = NM.create_mod(os.path.join(self.root, "data"), "Thin")
        # an earlier change (Events) gave the mod a campaign folder of its own, without descr_strat.txt in it
        put(os.path.join(data, "world", "maps", "campaign", "imperial_campaign", "descr_events.txt"), "\n")
        mod = ModData(data)
        name, _, own, base = next(x for x in CR.files(mod, "imperial_campaign") if x[0] == "descr_strat.txt")
        self.assertIsNone(own)
        rule = next(r for r in CR.read(base, medieval2=False) if r.key == "start_date")
        plan = Plan(mod, "r", "r", {})
        CR.apply(plan, name, {rule: "-280 summer"}, own, base)
        plan.apply()
        mine = os.path.join(data, "world", "maps", "campaign", "imperial_campaign", "descr_strat.txt")
        self.assertIn(b"start_date\t-280 summer", read(mine))
        self.assertEqual(read(game_strat), before)


class AddOns(Base):
    def test_a_text_setting_with_a_line_break_stays_one_string(self):
        """An add-on's text setting given a line break, quotes and a backslash: written as one escaped Squirrel
        string (a raw line break cut it in two - the engine could not compile the add-on) and read back the same."""
        from campaign_editor import addons as AD
        text = '// @title T\nlocal MY_TEXT = "a"   // the words\nprintln(MY_TEXT)\n'
        addon = AD.from_script(text, "t.nut")
        value = 'x\ny "q" \\ z'
        out = AD.render(addon, text, {"MY_TEXT": value})
        line = next(x for x in out.split("\n") if x.startswith("local MY_TEXT"))
        self.assertEqual(line, 'local MY_TEXT = "x\\ny \\"q\\" \\\\ z"   // the words')
        self.assertEqual(AD.read_settings(addon, out)["MY_TEXT"], value)


    def test_a_script_with_an_unclosed_list_is_listed(self):
        """Scripts in the game: someone's .nut whose 'local NAME = [' or '{' never closes (or ends on 'local NAME =')
        is listed with no settings - it stopped the whole list from opening."""
        from campaign_editor import scriptmods as SM
        mod = self.tiny_mod("script\nend_script\n")
        modules = os.path.join(self.root, "script", "modules")
        put(os.path.join(self.root, "script", "main.nut"), 'scripting.listModules("modules")\n')
        put(os.path.join(modules, "odd.nut"), "local A = [1,\nlocal B = { a = true\n")
        put(os.path.join(modules, "end.nut"), "local C =")
        put(os.path.join(modules, "fine.nut"), "local D = 3\n")
        found = {s.file: s for s in SM.scripts(mod)}
        self.assertEqual(found["odd.nut"].addon.settings, [])
        self.assertEqual(found["end.nut"].addon.settings, [])
        self.assertEqual(found["fine.nut"].values, {"D": 3})


if __name__ == "__main__":
    unittest.main()
