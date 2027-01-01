# RMCE 0.35.7 (the old Python version)

This folder holds the source of RMCE (Rome and Medieval Campaign Editor) 0.35.7, the last version written in Python
with a Tk window (tkinter). A new version is being written.

It is open for development: you may keep improving it here. Send your changes as pull requests to this repository
(see CONTRIBUTING.md in the root).

To run it: Python 3 with tkinter, Pillow, numpy, moderngl and zstandard installed, then `python campaign_editor.py` in this
folder. Tests: `python -m unittest discover -s tests`.

The guide to this version: [docs/wiki/Home.md](docs/wiki/Home.md).

The license in the root of this repository (PolyForm Noncommercial 1.0.0 with additional terms)
covers this folder too, except the scripts in `assets/addons` (MIT License, see the LICENSE file there).
Read AGENTS.md in the root before you copy or port code from here.
