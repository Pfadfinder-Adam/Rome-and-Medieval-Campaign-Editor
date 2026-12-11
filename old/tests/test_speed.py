# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""The faster ways of reading and drawing give exactly what the plain ways gave: each is compared here with a
straightforward reading of the same tiny files."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from campaign_editor.minimod import make as make_minimod   # noqa: E402
from campaign_editor.textio import TextFile, tokens   # noqa: E402

STRAT = """campaign\t\timperial_campaign
playable
\talpha
end
unlockable
end
nonplayable
\tslave ; the rebels
end
fort 10, 12 permanent name Old Fort
landmark pharos 7, 8
watchtower,3 4
;fort 1 1
faction\talpha, balanced smith
denari 1000
settlement castle
{
\tlevel town
\tregion ; no name here
\tregion A_R
\tyear_founded 0
\tgarrisoned_army
\tunit\t\tTown Militia\t\texp 3 armour 1 weapon_lvl 0
\t; a comment between
\tunit Peasants exp 0 armour 0 weapon_lvl 0
\tgarrisoned_army
\tbuilding
\t{
\t\ttype core_building wooden_pallisade
\t}
}
character\tsub_faction alpha, Marcus, named character, leader, age 30, , x 5, y 6
army
unit\t\tGeneral\t\texp 1 armour 0 weapon_lvl 0
character_record\tLucia, female, age 20, alive, never_a_leader
relative\tMarcus, Lucia, end
watchtower 9 9
faction\tslave, balanced smith
settlement
{
\tlevel village
\tregion B_R
}
character\tSpy, spy, age 20, , x 1, y 1

;; diplomacy
core_attitudes\talpha, 100\tslave
"""


def plain_strat(f):
    """The index as the first, slow reading built it: every line's words read again for each question."""
    lines = f.texts()

    def head(l):
        t = tokens(l)
        return t[0] if t else ""
    return [head(l) for l in lines]


class SpeedTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        make_minimod(self.root)

    def tearDown(self):
        shutil.rmtree(self.root)

    def _strat_file(self, text=STRAT, cr=False):
        p = os.path.join(self.root, "descr_strat.txt")
        with open(p, "wb") as fh:
            fh.write(text.replace("\n", "\r\n" if cr else "\n").encode("latin-1"))
        return TextFile.load(p)

    def test_strat_index_reads_the_same(self):
        """descr_strat's index (its first words worked out once) finds the same lists, towns, garrisons, characters
        and forts as reading each line's words every time."""
        from campaign_editor import strat as S
        for cr in (False, True):
            f = self._strat_file(cr=cr)
            s = S.Strat(f)
            self.assertEqual(s._heads, plain_strat(f))
            self.assertEqual([x[1] for x in s.playable["items"]], ["alpha"])
            self.assertEqual([x[1] for x in s.nonplayable["items"]], ["slave"])
            self.assertEqual(s.unlockable["items"], [])
            self.assertEqual([fb.name for fb in s.factions], ["alpha", "slave"])
            town = s.factions[0].settlements[0]
            self.assertEqual(town.region, "A_R")
            self.assertEqual(town.garrison, ["Town Militia", "Peasants"])
            self.assertEqual(town.garrison_entries, ["Town Militia|3|1|0", "Peasants"])
            lines = f.texts()
            self.assertEqual(S.garrison_lines(lines, town.start, town.end),
                             (town.garrison_at, town.garrison_units, town.garrison_end))
            self.assertEqual(lines[town.garrison_end], "\tbuilding")
            self.assertEqual([(c.name, c.kind, c.role, c.xy) for fb in s.factions for c in fb.characters],
                             [("Marcus", "named character", "leader", (5, 6)), ("Spy", "spy", None, (1, 1))])
            self.assertEqual([(x.kind, x.type, x.xy, x.owner) for x in s.forts],
                             [("fort", "", (10, 12), None), ("landmark", "pharos", (7, 8), None),
                              ("watchtower", "", (9, 9), "alpha")])
            self.assertEqual(s.diplomacy_start, lines.index("core_attitudes\talpha, 100\tslave"))

    def test_texts_keep_one_line_end(self):
        f = self._strat_file(cr=True)
        f.raw.append("last\r\r")
        self.assertEqual(f.texts(), [f.text(i) for i in range(len(f.raw))])
        self.assertEqual(f.texts()[-1], "last\r")


if __name__ == "__main__":
    unittest.main()
