# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""End-to-end checks of the Units and Buildings editors: what a button writes is whole and loads in the game."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.moddata import ModData                 # noqa: E402
from campaign_editor.plan import Plan                       # noqa: E402
from campaign_editor.minimod import write, make as make_minimod  # noqa: E402

EDB_POOL = """building barracks
{
    levels militia_drill_square
    {
        militia_drill_square city requires factions { alpha, }
        {
            capability
            {
                recruit_pool "alpha general"  1   0.5   4  0  requires factions { alpha, }
            }
            material wooden
            construction  2
            cost  400
            settlement_min town
            upgrades
            {
            }
        }
    }
    plugins
    {
    }
}
"""


def strings_bin(entries):
    """Medieval II's compiled string table of entries."""
    import struct
    out = struct.pack("<HHI", 2, 2048, len(entries))
    for k, v in entries.items():
        for t in (k, v):
            out += struct.pack("<H", len(t)) + t.encode("utf-16-le")
    return out


def bin_only(data, name, entries):
    """data/text's <name> replaced by its .strings.bin alone."""
    text = os.path.join(data, "text")
    for n in os.listdir(text):
        if n.lower().startswith(name.lower()):
            os.remove(os.path.join(text, n))
    with open(os.path.join(text, name + ".strings.bin"), "wb") as fh:
        fh.write(strings_bin(entries))


def read(path):
    with open(path, encoding="latin-1") as fh:
        return fh.read()


class E2EUnitsBuildingsTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)
        self.data = os.path.join(self.root, "data")

    def tearDown(self):
        shutil.rmtree(self.root)

    def _app(self):
        try:
            from campaign_editor import gui
            return gui.App()
        except Exception as e:                          # no tkinter / display: not tested here
            self.skipTest("no window: %s" % e)

    def test_added_recruit_pool_line_is_written(self):
        """Buildings > Add line... > Recruit a unit on a Medieval II file (recruit_pool) with 'factions named here
        that do not own the unit get it' ticked (as it starts): Apply stopped on an error and wrote nothing - only a
        Rome 'recruit' line was read for its unit."""
        from unittest import mock
        from campaign_editor import settings
        write(os.path.join(self.data, "export_descr_buildings.txt"), EDB_POOL)
        app = self._app()
        try:
            with mock.patch.object(settings, "put", lambda k, v: None), \
                    mock.patch("tkinter.messagebox.showinfo"), mock.patch("tkinter.messagebox.showerror"):
                app.v_path.set(self.data)
                app.load()
                app.v_work.set("buildings")
                app.work_changed()
                ed = app.editor()
                ed.lb.selection_set(0)
                ed.show()
                name, a, _ = ed.current
                line = 'recruit_pool "rebel spear"  1   0.5   4  0  requires factions { alpha, }'
                ed.adds.append({"at": a, "block": name, "place": "capability", "level": "militia_drill_square",
                                "key": None, "text": line, "own": ["alpha"]})
                ed._changed()
                ed.make_plan().apply()
            self.assertIn('recruit_pool "rebel spear"', read(os.path.join(self.data, "export_descr_buildings.txt")))
            edu = read(os.path.join(self.data, "export_descr_unit.txt"))
            self.assertIn("alpha", edu[edu.index("type\t\trebel spear"):])       # alpha owns it now
        finally:
            app.destroy()

    def test_engine_chain_keeps_its_name(self):
        """Buildings: the 'building' name of core_building / port (Medieval II) or defenses / port_buildings (Rome)
        changed was written, and the game stopped at loading ('Building descriptions must include 'port' building
        strand'). Refused now in plain words; any other chain is renamed as before."""
        from campaign_editor import editors as E
        write(os.path.join(self.data, "export_descr_buildings.txt"), EDB_POOL + EDB_POOL.replace("barracks", "port"))
        mod = ModData(self.root)
        for name in ("core_building", "port_buildings", "defenses"):          # the minimod is Rome
            with self.assertRaises(ValueError) as e:
                E.rename_chain(Plan(mod, "b", "b"), name, "zz")
            self.assertIn("stops at loading", str(e.exception))
        E.rename_chain(Plan(mod, "b", "b"), "port", "zz_port")                # a Rome mod's chain like any other
        E.rename_chain(Plan(mod, "b", "b"), "barracks", "zz_barracks")
        write(os.path.join(self.data, "descr_religions.txt"), "religions\n{\n    catholic\n}\n")   # Medieval II
        mod = ModData(self.root)
        for name in ("core_castle_building", "port", "castle_port"):
            with self.assertRaises(ValueError):
                E.rename_chain(Plan(mod, "b", "b"), name, "zz")

    def test_deleted_or_renamed_unit_leaves_no_horde_line(self):
        """Units > Delete this unit (and a type renamed) left the faction file's 'horde_unit <unit>' lines (Rome's
        Barbarian Invasion hordes, Medieval II's Mongols and Timurids): the game stops while it reads the factions
        ('horde unit type ... not found in unit_db'). They follow now; a horde left with none is said."""
        from campaign_editor import editors as E
        from campaign_editor.minimod import SM
        sm = os.path.join(self.data, "descr_sm_factions.txt")
        write(sm, SM.replace("secondary_colour\t\tred 4, green 5, blue 6\n",
                             "secondary_colour\t\tred 4, green 5, blue 6\nhorde_unit\t\talpha general\n"
                             "horde_unit\t\trebel spear ; a comment\n"))
        mod = ModData(self.root)
        plan = Plan(mod, "u", "u")
        E.rename_unit(plan, "rebel spear", "rebel pike")
        plan.apply()
        self.assertIn("horde_unit\t\trebel pike ; a comment", read(sm))
        write(sm, read(sm).replace("rebel pike", "rebel spear"))
        mod = ModData(self.root)
        plan = Plan(mod, "u", "u")
        E.delete_unit(plan, "alpha general")                     # not applied: the minimod's army has no other
        self.assertNotIn("alpha general", "\n".join(plan.edit(mod.file("sm_factions")).texts()))
        self.assertFalse([w for _, w in plan.warnings if "horde" in w])
        E.delete_unit(plan, "rebel spear")                        # the last one of alpha's horde
        self.assertTrue(any("no horde unit left" in w for _, w in plan.warnings), plan.warnings)

    def test_new_unit_and_building_get_texts_from_strings_bin(self):
        """Units / Buildings > New (a copy) on a Medieval II mod whose names live only in the game's compiled
        export_units.txt.strings.bin / export_buildings.txt.strings.bin (as the game ships them): the new unit's and
        levels' names and descriptions were not written at all. They are now, into a .txt made from the .bin."""
        from campaign_editor import editors as E
        text = os.path.join(self.data, "text")
        for n in os.listdir(text):
            if n.lower().startswith(("export_units", "export_buildings")):
                os.remove(os.path.join(text, n))
        with open(os.path.join(text, "export_units.txt.strings.bin"), "wb") as fh:
            fh.write(strings_bin({"rebel_spear": "Spearmen", "rebel_spear_descr": "Long", "rebel_spear_descr_short":
                                  "Short"}))
        with open(os.path.join(text, "export_buildings.txt.strings.bin"), "wb") as fh:
            fh.write(strings_bin({"militia_drill_square": "Drill Square", "militia_drill_square_desc": "D",
                                  "barracks_name": "Barracks"}))
        write(os.path.join(self.data, "export_descr_buildings.txt"), EDB_POOL)
        mod = ModData(self.root)
        plan = Plan(mod, "u", "u")
        E.copy_unit(plan, "rebel spear", "rebel pike", "rebel_pike", texts={"name": "Pikemen"})
        E.copy_building(plan, "barracks", "pike_barracks", {"militia_drill_square": "pike_square"})
        plan.apply()
        with open(os.path.join(text, "export_units.txt"), encoding="utf-16") as fh:
            units = fh.read()
        self.assertIn("{rebel_pike}\tPikemen", units)
        self.assertIn("{rebel_pike_descr}\tLong", units)
        self.assertIn("{rebel_spear}\tSpearmen", units)                  # the game's own kept
        with open(os.path.join(text, "export_buildings.txt"), encoding="utf-16") as fh:
            blds = fh.read()
        for line in ("{pike_square}\tDrill Square", "{pike_square_desc}\tD", "{pike_barracks_name}\tBarracks"):
            self.assertIn(line, blds)

    def test_renamed_unit_takes_unit_limit_lines_along(self):
        """Units: a unit's type renamed left the buildings' 'unit_limit <unit> N' lines (REX / M2EX) on the old name,
        while Delete this unit took them out: the cap was lost (the original reader refused an unknown unit there)."""
        from campaign_editor import editors as E
        edb = os.path.join(self.data, "export_descr_buildings.txt")
        write(edb, EDB_POOL.replace('requires factions { alpha, }\n            }',
                                    'requires factions { alpha, }\n                unit_limit "alpha general" 2\n'
                                    '                unit_limit rebel_x 1\n            }'))
        plan = Plan(ModData(self.root), "u", "u")
        E.rename_unit(plan, "alpha general", "alpha lord")
        plan.apply()
        self.assertIn('unit_limit "alpha lord" 2', read(edb))
        self.assertIn("unit_limit rebel_x 1", read(edb))

    def test_dictionary_renamed_and_texts_in_one_apply_on_strings_bin(self):
        """Units: a dictionary renamed, a name typed and a New unit in one Apply on a Medieval II mod with only
        export_units.txt.strings.bin: the renamed dictionary got no names, and each write made the .txt from the
        .bin again, so only the last one's texts were left."""
        from campaign_editor import editors as E
        from campaign_editor.strtables import write_texts
        bin_only(self.data, "export_units.txt", {"rebel_spear": "Spearmen", "rebel_spear_descr": "Long\nlines",
                                                 "alpha_general": "General"})
        plan = Plan(ModData(self.root), "u", "u")
        E.rename_dictionary(plan, "rebel_spear", "rebel_spear2")
        write_texts(plan, "export_units.txt", {"alpha_general": "Lord"})
        E.copy_unit(plan, "rebel spear", "rebel pike", "rebel_pike", texts={"name": "Pikemen"})
        plan.apply()
        with open(os.path.join(self.data, "text", "export_units.txt"), encoding="utf-16") as fh:
            units = fh.read()
        for line in ("{rebel_spear2}\tSpearmen", "{rebel_spear2_descr}\tLong\nlines", "{alpha_general}\tLord",
                     "{rebel_pike}\tPikemen", "{rebel_pike_descr}\tLong\nlines"):
            self.assertIn(line, units)

    def test_unit_copied_or_given_to_a_faction_gets_its_battle_texture(self):
        """Units > New (a copy for other owners) and a unit given to a faction (Rosters): the battle model got no
        texture line for the new owner, so its men wore no texture of their own in battle."""
        from campaign_editor import editors as E
        from campaign_editor import roster as R
        from campaign_editor.minimod import EDU
        write(os.path.join(self.data, "export_descr_unit.txt"), EDU.replace(
            "ownership\tslave", "soldier\t\tzz_model, 20, 0, 1\nownership\tslave"))
        model = os.path.join(self.data, "descr_model_battle.txt")
        write(model, "type\t\tzz_model\nskeleton\t\tfs_swordsman\n"
                     "texture\t\tslave, data/models_unit/textures/a.tga\nmodel_flexi\t\tdata/models_unit/a.cas, max\n")
        plan = Plan(ModData(self.root), "u", "u")
        E.copy_unit(plan, "rebel spear", "rebel pike", "rebel_pike", owners=["alpha"])
        plan.apply()
        self.assertIn("texture\t\talpha, data/models_unit/textures/a.tga", read(model))
        write(model, read(model).replace("texture\t\talpha, data/models_unit/textures/a.tga\n", ""))
        self.assertNotIn("alpha,", read(model))
        plan = Plan(ModData(self.root), "u", "u")
        R.give_unit(plan, "alpha", "rebel spear")
        plan.apply()
        self.assertIn("texture\t\talpha, data/models_unit/textures/a.tga", read(model))


if __name__ == "__main__":
    unittest.main()
