# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Shared harness of the developer tests: the editor never waits for a person.

    import harness                       # FIRST, before any campaign_editor import except log
    H = harness.install()                # or install(answer=my_function, offscreen=False)
    from campaign_editor import gui
    app = gui.App(); H.watch(app)
    ...
    H.failures  -> list of dicts (an unexpected dialog, a fault window, a window left open, a hang)
    H.dialogs   -> every dialog asked, in order (kind, title, text, answer)

Every modal way the editor has is answered by script: tkinter.messagebox.*, filedialog.*, simpledialog.*,
colorchooser.askcolor, the editor's own ask() / ask_choice() and ask_* helpers, and any other window it waits on
(wait_window / wait_variable / grab_set). An expected question gets `answer(kind, title, text, options)`'s value; the
editor's fault window ('Something went wrong inside the editor') and an error box are recorded as FAILURES and the run
goes on. A watchdog closes any extra window open longer than TOPLEVEL_MAX s (a failure) and dumps every thread's stack
when the Tk loop does not answer for HANG_MAX s. With offscreen=True every window is put off the screen so the
desktop of the person at the PC is not covered."""
import faulthandler
import os
import sys
import tempfile
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
OLD = os.environ.get("RMCE_OLD_SRC") or os.path.join(HERE, "..")   # another version: set RMCE_OLD_SRC
if OLD not in sys.path:
    sys.path.insert(0, OLD)

TOPLEVEL_MAX = 1.5
HANG_MAX = 10.0
OFF = "+-20000+-20000"
FAULT_WORDS = "Something went wrong inside the editor"


def default_answer(kind, title, text, options):
    """Yes / the first choice for a question, cancel for a file or a colour, nothing typed."""
    if kind.startswith("filedialog") or kind.startswith("colorchooser") or kind.startswith("simpledialog"):
        return None
    if kind == "ask_choice":
        return options.get("default", 0)
    if kind in ("askyesnocancel", "askyesno", "askokcancel", "askretrycancel", "ask"):
        return True
    if kind == "askquestion":
        return "yes"
    return None


class Harness:
    def __init__(self, answer=None, offscreen=True, step=None):
        self.answer = answer or default_answer
        self.offscreen = offscreen
        # "invisible": every window at the screen corner but fully see-through (alpha 0) - its picture can still be
        # taken (wincap.grab), which a window off the screen does not give (it is drawn white)
        self.off = "+0+0" if offscreen == "invisible" else OFF
        self.step = step or (lambda: None)       # () -> the current step's name (for the failure record)
        self.dialogs = []
        self.failures = []
        self.closed = []                         # extra windows the watchdog closed (open > TOPLEVEL_MAX s)
        self._opened = {}
        self._beat = time.time()
        self.app = None

    # -------------------------------------------------------------- records
    def fail(self, what, detail=""):
        self.failures.append({"what": what, "detail": str(detail)[:2000], "step": self.step(), "time": time.time()})

    def _ask(self, kind, title, text, options=None, fault=False):
        text = str(text or "")
        try:
            got = self.answer(kind, title, text, options or {})
        except Exception as e:                   # the script's own fault: recorded, answered with cancel
            self.fail("answer script raised", "%s: %s" % (kind, e))
            got = None
        self.dialogs.append({"kind": kind, "title": str(title or ""), "text": text[:500], "answer": got,
                             "step": self.step()})
        if fault or FAULT_WORDS in text:
            self.fail("editor fault window", text)
        elif kind == "showerror":
            self.fail("error box", "%s: %s" % (title, text))
        return got

    # -------------------------------------------------------------- patches
    def patch(self):
        import tkinter as tk
        from tkinter import colorchooser, filedialog, messagebox, simpledialog
        H = self
        for name in ("showinfo", "showwarning", "showerror"):
            setattr(messagebox, name, lambda title=None, message=None, _n=name, **kw: H._ask(_n, title, message))
        for name in ("askyesno", "askokcancel", "askyesnocancel", "askquestion", "askretrycancel"):
            setattr(messagebox, name, lambda title=None, message=None, _n=name, **kw: H._ask(_n, title, message))
        for name in ("askopenfilename", "askopenfilenames", "asksaveasfilename", "askdirectory",
                     "askopenfile", "askopenfiles", "asksaveasfile"):
            def fd(_n=name, **kw):
                got = H._ask("filedialog." + _n, kw.get("title"), kw.get("initialdir") or "", kw)
                if got is None:
                    return () if _n.endswith("s") else ""
                return got
            setattr(filedialog, name, fd)
        for name in ("askstring", "askinteger", "askfloat"):
            setattr(simpledialog, name, lambda title=None, prompt=None, _n=name, **kw:
                    H._ask("simpledialog." + _n, title, prompt, kw))
        colorchooser.askcolor = lambda color=None, **kw: (lambda g: g if g else (None, None))(
            H._ask("colorchooser.askcolor", kw.get("title"), str(color), kw))

        # any window waited on: recorded as an unexpected modal, closed, the wait ends (the caller reads 'cancel')
        def wait_window(w=None, _self=None):
            target = w or _self
            title = ""
            try:
                title = target.title() if hasattr(target, "title") else str(target)
            except tk.TclError:
                pass
            # the editor's own dialog windows (a picker, a form): answered with 'cancel' (closed), recorded
            H._ask("modal-window", title, "", {})
            try:
                target.destroy()
            except tk.TclError:
                pass
        tk.Misc.wait_window = lambda self, window=None: wait_window(window, self)
        def wait_variable(self, name="PY_VAR"):
            H._ask("modal-variable", str(name), "", {})
            top = self.winfo_toplevel() if hasattr(self, "winfo_toplevel") else None
            if isinstance(top, tk.Toplevel):          # the dialog that waited: closed (its answer: cancel)
                try:
                    top.destroy()
                except tk.TclError:
                    pass
        tk.Misc.wait_variable = wait_variable
        tk.Misc.waitvar = tk.Misc.wait_variable
        # a right-click menu: on Windows tk_popup runs the system's own menu loop and waits for a click (a person).
        # Asked instead: answer -> the index of the entry to invoke, None = dismissed (added by the chaos test)
        def popup(menu, x=0, y=0, entry=""):
            try:
                pc = menu.cget("postcommand")
                if pc:
                    menu.tk.call(pc)
            except tk.TclError:
                pass
            labels, indexes = [], []
            try:
                end = menu.index("end")
                for i in range(0 if end is None else end + 1):
                    if menu.type(i) in ("command", "checkbutton", "radiobutton") and \
                            str(menu.entrycget(i, "state")) != "disabled":
                        labels.append(str(menu.entrycget(i, "label")))
                        indexes.append(i)
            except tk.TclError:
                pass
            got = H._ask("menu.tk_popup", "", "\n".join(labels), {"labels": labels, "indexes": indexes})
            if isinstance(got, int) and not isinstance(got, bool):
                try:
                    menu.invoke(got)
                except tk.TclError:
                    pass
        tk.Menu.tk_popup = popup
        tk.Menu.post = lambda menu, x=0, y=0: popup(menu, x, y)
        tk.Misc.grab_set = lambda self: None     # no window takes the whole desktop's mouse
        tk.Misc.grab_set_global = lambda self: None

        if self.offscreen:                      # every window off the screen (the person at the PC is not covered)
            orig_geometry = tk.Wm.wm_geometry

            def geometry(w, newGeometry=None):
                if newGeometry is None:
                    return orig_geometry(w)
                size = str(newGeometry).split("+")[0].split("-")[0]
                return orig_geometry(w, (size + H.off) if size and "x" in size else H.off)
            tk.Wm.wm_geometry = tk.Wm.geometry = geometry

        # every new window: off the screen at once (when offscreen) and listed, so the watchdog closes it
        orig_init = tk.Toplevel.__init__

        def toplevel_init(w, *a, **kw):
            orig_init(w, *a, **kw)
            H._opened.setdefault(str(w), time.time())
            if H.offscreen:
                try:
                    if H.offscreen == "invisible":
                        w.attributes("-alpha", 0.0)
                    tk.Wm.wm_geometry(w, H.off)
                except tk.TclError:
                    pass
        tk.Toplevel.__init__ = toplevel_init

    def patch_editor(self):
        """The editor's own question boxes (gui_util.ask / ask_choice and the ask_* helpers), before the editor's
        other modules import them by name."""
        from campaign_editor import gui_util
        H = self
        gui_util.ask = lambda title, text, yes=None, no="Cancel", danger=False, parent=None, icon=None: \
            H._ask("ask", title, text, {"yes": yes, "no": no, "danger": danger})

        def ask_choice(parent, title, text, choices, default=0, cancel=None, danger=None):
            got = H._ask("ask_choice", title, text, {"choices": list(choices), "default": default, "cancel": cancel},
                         fault=FAULT_WORDS in str(text))
            return got if isinstance(got, int) else (cancel if cancel is not None else default)
        gui_util.ask_choice = ask_choice

    # -------------------------------------------------------------- watchdog
    def watch(self, app):
        """Report exceptions of the window's callbacks, close windows left open, catch a hung loop."""
        import tkinter as tk
        self.app = app
        H = self
        app.report_callback_exception = lambda *a: H.fail("exception in a callback",
                                                           "".join(traceback.format_exception(*a)))
        sys.excepthook = lambda *a: H.fail("uncaught exception", "".join(traceback.format_exception(*a)))
        threading.excepthook = lambda a: H.fail("exception in a thread", "".join(
            traceback.format_exception(a.exc_type, a.exc_value, a.exc_traceback)))
        if self.offscreen:
            try:
                if self.offscreen == "invisible":
                    app.attributes("-alpha", 0.0)
                app.geometry(self.off)
            except tk.TclError:
                pass

        def tick():
            H._beat = time.time()
            now = time.time()
            try:
                tops = []
                todo = list(app.winfo_children())
                while todo:                      # every window, also one opened from another window
                    w = todo.pop()
                    if isinstance(w, tk.Toplevel):
                        tops.append(w)
                    todo.extend(w.winfo_children())
            except tk.TclError:
                return
            alive = set()
            for w in tops:
                key = str(w)
                alive.add(key)
                first = H._opened.setdefault(key, now)
                if now - first > TOPLEVEL_MAX and getattr(w, "_harness_keep", False) is False:
                    try:
                        title = w.title()
                    except tk.TclError:
                        title = key
                    # a tool window the action opened (not a fault): closed so the run goes on, listed
                    H.closed.append({"title": title, "step": H.step()})
                    try:
                        w.destroy()
                    except tk.TclError:
                        pass
            for key in list(H._opened):
                if key not in alive:
                    del H._opened[key]
            try:
                app.after(500, tick)
            except tk.TclError:
                pass
        app.after(500, tick)
        H._beat = time.time()                    # a new window: its own clock (not the time since the last one)
        H._gen = getattr(H, "_gen", 0) + 1
        gen = H._gen

        def guard():
            while H.app is not None and H._gen == gen:     # one guard a window: the one before ends
                time.sleep(1)
                if time.time() - H._beat > HANG_MAX:
                    path = os.path.join(tempfile.gettempdir(), "rmce_hang_%d.txt" % os.getpid())
                    with open(path, "w") as f:
                        faulthandler.dump_traceback(f, all_threads=True)
                    with open(path) as f:
                        H.fail("window does not answer > %.0f s" % HANG_MAX, f.read())
                    H._beat = time.time()
        threading.Thread(target=guard, daemon=True).start()

    def keep(self, window):
        """A window the test opened on purpose (not closed by the watchdog)."""
        window._harness_keep = True

    def stop(self):
        self.app = None


def install(answer=None, offscreen=True, step=None, home=None):
    """Isolate the editor's settings (log._home), patch every dialog; returns the Harness."""
    from campaign_editor import log
    log._home = home or tempfile.mkdtemp(prefix="rmce_home_")
    h = Harness(answer, offscreen, step)
    h.patch()
    h.patch_editor()
    return h



