# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The editor's last words when it goes without a word of its own: a fault below Python (Windows ends the program -
OpenGL, a picture library, Tk) or a window that stopped answering. Neither reaches the log by itself, so a report
said only 'it crashed' (the user: 'the new exe falls when I open Art or 3D models' - the log just
stopped). Python's faulthandler writes where the program stood into CampaignEditor_logs/last_words.txt:

- at a fault (access violation and the like), every thread's place at that moment;
- when the window has not answered for HANG seconds (a watchdog re-armed from the window's own loop), where the
  main thread waits - written while it waits, so a window closed by force still leaves it.

At the next start what the file holds goes into the log (and so into the next report) and the file is emptied. A
thread's own uncaught error goes into the log too (it went nowhere in the exe, which has no console)."""

import faulthandler
import os
import threading

from . import log

NAME = "last_words.txt"
HANG = 90                    # seconds the window may not answer before its place is written down
REARM = 5000                 # ms between the window's 'still here'
KEEP = 60                    # lines of the last words put into the log

_fh = None


def _file():
    d = log.logs_dir()
    return os.path.join(d, NAME) if d else None


def told_last_time():
    """The last words of the run before, put into the log (once): the text, or '' when it ended in the usual way."""
    p = _file()
    if not p or not os.path.isfile(p):
        return ""
    try:
        with open(p, encoding="utf-8", errors="replace") as fh:
            text = fh.read().strip()
    except OSError:
        return ""
    if not text:
        return ""
    lines = text.splitlines()
    crashed = any(line.startswith(("Fatal Python error", "Windows fatal exception")) for line in lines)
    what = ("The editor stopped by itself last time (a fault below Python) - where it stood:" if crashed else
            "Last time the window did not answer for %d s or more - where it waited:" % HANG)
    if len(lines) > KEEP:
        lines = lines[:KEEP] + ["... (%d more lines)" % (len(lines) - KEEP)]
    out = what + "\n    " + "\n    ".join(lines)
    log.write(out)
    return out


def start():
    """Writes the run before's last words into the log, then listens for this run's faults (watch(): its hangs
    too). Never raises."""
    global _fh
    try:
        told_last_time()
        p = _file()
        if not p:
            return
        _fh = open(p, "w", encoding="utf-8")      # noqa: SIM115 - kept open for the whole run: faulthandler writes to it
        faulthandler.enable(file=_fh, all_threads=True)
    except (OSError, ValueError, RuntimeError):
        return

    def thread_error(args):
        if args.exc_type is SystemExit:
            return
        import traceback
        log.write("A background task stopped with an error (%s): %s" % (
            getattr(args.thread, "name", "?"), "".join(traceback.format_exception(
                args.exc_type, args.exc_value, args.exc_traceback)).strip()))
    threading.excepthook = thread_error


def watch(root):
    """The window's hangs written down too: root's loop re-arms the watchdog every REARM ms."""
    if _fh is not None:
        _rearm(root)


def _rearm(root):
    try:
        faulthandler.cancel_dump_traceback_later()
        faulthandler.dump_traceback_later(HANG, repeat=False, file=_fh, exit=False)
        root.after(REARM, lambda: _rearm(root))
    except Exception:                             # the window is gone: nothing to watch
        pass


def stop():
    """The usual end: nothing to tell next time."""
    global _fh
    try:
        faulthandler.cancel_dump_traceback_later()
        faulthandler.disable()
        if _fh is not None:
            _fh.close()
            _fh = None
            p = _file()
            if p:
                open(p, "w").close()            # noqa: SIM115
    except (OSError, ValueError):
        pass


__all__ = ["start", "watch", "stop", "told_last_time", "HANG", "NAME"]
