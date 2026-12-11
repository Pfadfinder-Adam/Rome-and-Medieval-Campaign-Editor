# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""Bring a faction from another mod: the fixes of what the game read wrongly after it (tiny mods in a temp folder)."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.minimod import make as make_minimod, write   # noqa: E402
from campaign_editor.moddata import ModData                         # noqa: E402
from campaign_editor.plan import Plan                               # noqa: E402


class BringFactionFixesTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)
        self.data = os.path.join(self.root, "data")
        self.src = tempfile.mkdtemp()
        self.sdata = os.path.join(self.src, "data")
        os.makedirs(self.sdata)

    def tearDown(self):
        shutil.rmtree(self.root)
        shutil.rmtree(self.src)

    def test_battle_model_lines_go_among_their_own_kind(self):
        """Rome: the brought faction's model_sprite line was put among the texture lines of descr_model_battle.txt
        (all its lines in the place of the frame's first copy) - the game closed before its menu. Each line goes
        after the block's last line of its own kind."""
        from campaign_editor import factionbring as FB
        block = ("type\t\tpike\nskeleton\tfs_spear\n%s"
                 "model_flexi_m\tdata/models_unit/pike.cas, max\n%smodel_tri\t400, 0.5f, 0.5f, 0.5f\n\n")
        mine_tex = "texture\talpha, data/models_unit/textures/pike_alpha.tga\n"
        mine_spr = "model_sprite\talpha, 60.0, data/sprites/alpha_pike_sprite.spr\n"
        for copies in (True, False):                    # the frame's copies for the new faction there, or none
            tex = mine_tex + ("texture\tbeta, data/models_unit/textures/pike_alpha.tga\n" if copies else "")
            spr = mine_spr + ("model_sprite\tbeta, 60.0, data/sprites/alpha_pike_sprite.spr\n" if copies else "")
            write(os.path.join(self.data, "descr_model_battle.txt"), block % (tex, spr))
            write(os.path.join(self.sdata, "descr_sm_factions.txt"), "faction\tzz\nculture\teastern\n")
            write(os.path.join(self.sdata, "descr_model_battle.txt"), block % (
                "texture\tzz, data/models_unit/textures/pike_zz.tga\n",
                "model_sprite\tzz, 60.0, data/sprites/zz_pike_sprite.spr\n"))
            mod = ModData(self.root)
            plan = Plan(mod, "alpha", "beta", {})
            self.assertEqual(FB.bring_battle_textures(plan, ModData(self.src), "zz", "beta"), 1)
            got = [x for x in plan.edit(mod.file("model_battle")).texts() if x.strip()]
            self.assertEqual(got, [
                "type\t\tpike", "skeleton\tfs_spear",
                "texture\talpha, data/models_unit/textures/pike_alpha.tga",
                "texture\tbeta, data/models_unit/textures/pike_zz.tga",
                "model_flexi_m\tdata/models_unit/pike.cas, max",
                "model_sprite\talpha, 60.0, data/sprites/alpha_pike_sprite.spr",
                "model_sprite\tbeta, 60.0, data/sprites/zz_pike_sprite.spr",
                "model_tri\t400, 0.5f, 0.5f, 0.5f"])


if __name__ == "__main__":
    unittest.main()
