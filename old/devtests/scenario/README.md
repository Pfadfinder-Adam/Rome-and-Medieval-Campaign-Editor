# Scenario tests (devtests/scenario)

Every user-facing function that writes is run through the code its button uses (mostly the core calls of
Tools > Test mod, `old/campaign_editor/selftest.py`), on a fresh copy of the REAL game data of Rome: Total War and
Medieval II. The exact resulting lines of the game files are checked, then Undo this write / Restore a backup
(`plan.restore_to`, which both call) must give back every file byte-exact (file-name case folded on Windows).

- `test_scenarios.py` - new faction, edit faction, characters, diplomacy / alliances, victory, resources, forts,
  many towns, Town window, map army / town moved, region rename, family, character traits, new trait, roster,
  campaign-map figures, new unit + texts + delete, new building, events, campaign rules, campaign start,
  mercenaries, rebels, religions (Medieval II), add-on, Module builder module, faction rename, titles, terrain,
  region delete, and the window's Undo this write / Restore a backup.
- `test_wrong_game.py` - Medieval II-only functions on Rome (and the reverse) are hidden or refuse in words, and
  then nothing is written.

## Run

From `C:\Dev\repos\RMCE-old\old`:

    ..\.venv\Scripts\python.exe -m pytest ..\devtests\scenario -q -p no:cacheprovider

Takes about 15-25 minutes (each test copies ~60 MB of game data). `-k <name>` runs a part.

## What it needs / what it touches

- Read only: `D:\Dev\games\rmce-old-test\Rome Total War Gold` and `...\Medieval II Total War` (unpacked). A game
  whose data is missing is skipped.
- Writes only under `D:\Dev\games\rmce-old-test\runs\scen_<time>_<pid>\` (env `RMCE_SCENARIO_RUNS` changes it):
  once per session `pristine_<game>` (data/*.* files, text/, world/maps/base, world/maps/campaign/imperial_campaign,
  banners/, descr_building_battle/), then one copy per test. Every run folder gets EMPTY placeholder files named
  like the game exes (RomeTW.exe + REX.exe / medieval2.exe + M2EX.exe) - the editor tells the game by these names;
  nothing is ever started. A failed test's folder is kept to look at; `RMCE_SCENARIO_KEEP=1` keeps all.
- The editor's own settings / logs: `log._home` is set to the session's `_editor_home` before any other editor
  module is imported (`scen_env.py`); `test_isolation_*` checks that old\CampaignEditor is not written.
- Windows: the shared harness `devtests/harness.py` answers every dialog, puts windows off-screen and records
  fault windows / error boxes (a test with the App fails on any). Game, browser and file launching is stubbed.
