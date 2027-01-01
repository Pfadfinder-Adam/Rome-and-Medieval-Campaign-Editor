# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Where the PC checks find the editor and the test game copies. RMCE_TEST_GAMES: the folder with the copies
(Rome Total War Gold, Medieval II Total War, Medieval II packed - copies, never the games' own folders)."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OLD = os.path.normpath(os.path.join(HERE, ".."))
def games_folder(devtests):
    """The folder with the test copies of the games: env RMCE_TEST_GAMES, else the line in devtests/games_path.txt
    (this PC's own, not in git)."""
    if os.environ.get("RMCE_TEST_GAMES"):
        return os.environ["RMCE_TEST_GAMES"]
    try:
        with open(os.path.join(devtests, "games_path.txt"), encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        raise SystemExit("Set RMCE_TEST_GAMES or write the test games folder in devtests/games_path.txt") from None

GAMES = games_folder(os.path.dirname(os.path.abspath(__file__)))
