# PC check of the old editor (old/devtests)

The editor (0.35.6 and every release after it) is done only when this check is all green.
Every bug it finds gets its own test, and that test stays.

## The one command

```
old\devtests\Run-all.bat
```

`Run-all.bat --quick` runs fewer chaos steps. The result is in `old\devtests\REPORT.md`. Each step's whole output is in `out\run_all\`.

## What it needs

- The repo's `.venv` with pytest, hypothesis, ruff, pillow, numpy, moderngl, zstandard.
- Copies of the games in `RMCE_TEST_GAMES` (or that folder written in `devtests/games_path.txt`, this PC's own file, not in git): `Rome Total War Gold` (with REX), `Medieval II Total War` (unpacked, with M2EX), and `Medieval II packed` (still in .pack files). Use copies only, never the games' own folders: the tests write into copies of them.

## What it checks

| Step | What |
|---|---|
| unit tests | `old/tests` (also run by CI) |
| ruff | the code style |
| load_all | every game and mod loads with no click (Found on Load and every other question are answered by script) |
| packed | Medieval II still in .pack files: the unpack offer is answered no, and the editor stays usable |
| gl_views | the 3D map and the Model viewer draw with OpenGL, Rome and Medieval II |
| scenario | each function writes the exact lines in the files, and Restore gives every file back byte for byte; the wrong game is refused |
| property | hypothesis: random edit chains; Undo, Redo and Restore are byte-exact |
| chaos | a seeded monkey on the real window, both games and the packed one; `fast` = no waits, double presses, a second action before the first ends |

Every step runs on a hidden Windows desktop of its own (`hidden_desktop.py`): its windows never show, never take the focus and never use the mouse or keys of the person at the PC. You can work while it runs.

`harness.py` answers every message box, file box and question of the editor, puts every window off the screen, and closes windows left open. A fault window, an error box with Python words, or a hang counts as a failure with its seed and step.

Other tools: `screens/shoot.py` + `screens/compare.py` (pictures of every work: one version against another, light and dark look). `pc_checks/start_bat.py` (the mod's start .bat), `pc_checks/unpack_offer.py` (unpack on a packed copy: writes into it). A chaos failure can be replayed (`chaos/run.py --replay <json>`) and shrunk (`--shrink`).

The exe does not hold this folder: `build_exe.py` builds only `campaign_editor`.
