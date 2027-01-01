# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Entry point: no arguments opens the window, arguments run the command line.

    python campaign_editor.py                      (window)
    python campaign_editor.py list --data PATH     (command line, see README)
    python campaign_editor.py --dev                (window, restarts by itself when its code changes)
"""
import sys

from campaign_editor.cli import main as cli_main

if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()          # a process the deep Check started does its piece and nothing else
    from campaign_editor.devmode import take_arg
    take_arg(sys.argv)
    if len(sys.argv) > 1:
        sys.exit(cli_main())
    try:
        import tkinter  # noqa: F401 - the window; some Linux Pythons come without it
    except ImportError:
        sys.exit("The window needs tkinter, which this Python lacks.\n"
                 "  Debian / Ubuntu / Mint:  sudo apt install python3-tk python3-pil python3-pil.imagetk\n"
                 "  Fedora:                  sudo dnf install python3-tkinter python3-pillow-tk\n"
                 "  Arch:                    sudo pacman -S tk python-pillow\n"
                 "then run it again with: python3 campaign_editor.py")
    from campaign_editor.gui import main as gui_main
    gui_main()
