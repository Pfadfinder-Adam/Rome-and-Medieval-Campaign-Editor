# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""Where the PC checks find the editor and the test game copies. RMCE_TEST_GAMES: the folder with the copies
(Rome Total War Gold, Medieval II Total War, Medieval II packed - copies, never the games' own folders)."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OLD = os.path.normpath(os.path.join(HERE, ".."))
GAMES = os.environ.get("RMCE_TEST_GAMES", r"D:\Dev\games\rmce-old-test")
