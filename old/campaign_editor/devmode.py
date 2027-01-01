# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Live-edit mode for working on the editor itself: started with --dev (python campaign_editor.py --dev), the
window watches its own .py files. A file saved: it is checked first (a typing error stays in the status line, the
window stays as it is), then the editor starts again by itself on the same mod, campaign, tab, faction and page.
Changes not written yet are never lost: while there are some, the restart waits and the status line says so.
Only for the source (a built exe has no .py files to watch); the normal start is not touched."""
import json
import os
import sys
import time

ON_ARGS = ("--dev",)
_ENV = "RMCE_DEV"
PACKAGE = os.path.dirname(os.path.abspath(__file__))
EVERY_MS = 700


def take_arg(argv):
    """--dev given: the mode is on (for this run and the restarts), the word taken out of argv so the rest of the
    start sees no arguments (no arguments = the window)."""
    if any(a in ON_ARGS for a in argv[1:]):
        os.environ[_ENV] = "1"
        argv[:] = [a for a in argv if a not in ON_ARGS]
    return on()


def on():
    frozen = getattr(sys, "frozen", False) or "__compiled__" in globals()      # the exe: no source to watch
    return os.environ.get(_ENV) == "1" and not frozen


def _state_file():
    from . import log
    return os.path.join(log.home(), "dev_state.json")


def _stamps():
    out = {}
    for root, dirs, files in os.walk(PACKAGE):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            if f.endswith(".py"):
                p = os.path.join(root, f)
                try:
                    out[p] = os.stat(p).st_mtime_ns
                except OSError:
                    pass
    return out


def _bad(paths):
    """The first changed file that does not compile, with the error - None when all compile (nothing is written)."""
    for p in paths:
        try:
            with open(p, "rb") as fh:
                compile(fh.read(), p, "exec")
        except SyntaxError as e:
            return "%s line %s: %s" % (os.path.basename(p), e.lineno, e.msg)
        except (OSError, ValueError) as e:
            return "%s: %s" % (os.path.basename(p), e)
    return None


def state_of(app):
    """Where the window is: kept over the restart."""
    st = {"time": time.time(), "geometry": app.geometry()}
    try:
        st["data"] = app.mod.data if app.mod else app.v_path.get().strip()
        st["campaign"] = app.v_campaign.get()
        st["tab"] = app.tab_name()
        st["work"] = app.v_work.get()
        st["faction"] = app.v["template"].get().strip()
        st["page"] = app.v_page.get() if hasattr(app, "v_page") else "main"
    except Exception:
        pass
    return st


def start(app):
    """Watch the package; restart on a change. Called once the window is built."""
    seen = _stamps()
    app.title(app.title() + "  [live edit]")
    _restore(app)

    def tick():
        nonlocal seen
        now = _stamps()
        changed = [p for p, t in now.items() if seen.get(p) != t]
        if not changed:
            app.after(EVERY_MS, tick)
            return
        bad = _bad(changed)
        if bad:
            app.status.set("Live edit: not restarted - %s" % bad)
            seen = now                               # waits for the next save of the file
            app.after(EVERY_MS, tick)
            return
        waiting = app.pending_parts() if app.mod else []
        if waiting:
            app.status.set("Live edit: the code changed - Apply or Undo the %d change(s) first, then it restarts by "
                           "itself." % len(waiting))
            app.after(EVERY_MS * 3, tick)            # 'seen' kept: it restarts once the changes are gone
            return
        restart(app)
    app.after(EVERY_MS, tick)


def restart(app):
    from . import log
    try:
        with open(_state_file(), "w", encoding="utf-8") as fh:
            json.dump(state_of(app), fh)
    except OSError as e:
        log.write("Live edit: state not kept: %s" % e)
    log.write("Live edit: restart")
    import subprocess
    args = [sys.executable, "-m", "campaign_editor"]
    subprocess.Popen(args, cwd=os.path.dirname(PACKAGE), env=dict(os.environ, **{_ENV: "1"}))
    app._closing = True
    try:
        app.destroy()
    finally:
        os._exit(0)


def _restore(app):
    """The state the run before left (a minute old at most): the same mod, then its campaign, tab, faction, page."""
    path = _state_file()
    try:
        with open(path, encoding="utf-8") as fh:
            st = json.load(fh)
        os.remove(path)
    except (OSError, ValueError):
        return
    if time.time() - st.get("time", 0) > 60:
        return
    try:
        app.geometry(st["geometry"])
    except Exception:
        pass
    if not st.get("data"):
        return

    def after_load(tries=0):
        if app.mod is None:
            if tries < 100:
                app.after(200, lambda: after_load(tries + 1))
            return
        try:
            if st.get("campaign") and st["campaign"] != app.v_campaign.get():
                app.v_campaign.set(st["campaign"])
            if st.get("tab"):
                app.select_tab(st["tab"])
            if st.get("work") in ("new", "edit"):
                app.v_work.set(st["work"])
                app.work_changed()
            if st.get("faction"):
                app.v["template"].set(st["faction"])
                app.template_changed()
            if st.get("page") and hasattr(app, "v_page"):
                app.v_page.set(st["page"])
                app._page_picked()
            app.status.set("Live edit: restarted on the changed code.")
        except Exception as e:
            app.status.set("Live edit: restarted; the place before not found again (%s)." % e)

    def load():
        app.v_path.set(st["data"])
        app.after(200, after_load)       # before Load: a question Load may ask must not hold the place back
        app.load_clicked()
    app.after(300, load)
