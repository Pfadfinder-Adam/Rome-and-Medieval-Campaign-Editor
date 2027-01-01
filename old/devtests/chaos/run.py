# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Chaos (monkey) test of the OLD Tk editor RMCE 0.35.x on the real Tk window.

    python run.py --game rome --seed 1 --steps 2000          # a random run (seeded, reproducible)
    python run.py --replay <failure>.json [--only 3,17,40]   # repeat a run's recorded steps (or a subset)
    python run.py --shrink <failure>.json                    # shrink a failure to a minimal step list (ddmin)

Run with cwd old/ and the repo's .venv Python. Nothing is written into the product code
or the base game copies: every run works on a fresh copy under <test games>\\runs\\<game>-<seed>\\
and keeps the editor's settings/logs in that run folder (log._home is set before anything else is imported).
"""
import argparse
import faulthandler
import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
OLD = os.path.normpath(os.path.join(HERE, "..", ".."))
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

BASE = games_folder(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GAMES = {"rome": os.path.join(BASE, "Rome Total War Gold"), "m2": os.path.join(BASE, "Medieval II Total War"),
         "m2packed": os.path.join(BASE, "Medieval II packed")}         # Steam's Medieval II, still in .pack files
SKIP_EXT = {".pak", ".dat", ".wmv", ".m1v", ".wfc", ".bik", ".psd"}     # sound / movies: never read by the editor
EXES = ("REX.exe", "REX.xdb", "RomeTW.exe", "RomeTW-BI.exe", "RomeTW-ALX.exe", "M2EX.exe", "M2EX.xdb",
        "medieval2.exe", "kingdoms.exe")
RESULTS = os.path.join(HERE, "results")

# ----------------------------------------------------------------------------------------------- run folder
def template(game):
    """A trimmed copy of the base game (exes as plain files - never started - and data without sound/movies),
    made once; each run copies this, never the base."""
    src = GAMES[game]
    if game != "m2packed" and not os.path.isfile(os.path.join(src, "data", "descr_sm_factions.txt")):
        sys.exit("the base copy %s is not ready (no data\\descr_sm_factions.txt)" % src)
    dst = os.path.join(BASE, "runs", "_template_" + game)
    if os.path.isfile(os.path.join(dst, ".done")):
        return dst
    os.makedirs(dst, exist_ok=True)
    for e in EXES:
        if os.path.isfile(os.path.join(src, e)):
            shutil.copy2(os.path.join(src, e), os.path.join(dst, e))
    cmd = ["robocopy", os.path.join(src, "data"), os.path.join(dst, "data"), "/E", "/MT:16", "/NFL", "/NDL",
           "/NJH", "/NJS", "/NP", "/R:1", "/W:1", "/XF"] + ["*" + x for x in sorted(SKIP_EXT)]
    r = subprocess.run(cmd)
    if r.returncode >= 8:
        sys.exit("robocopy failed %d" % r.returncode)
    if game == "m2packed":
        # the packed game: its unpacker folder (small) and the .pack files as EMPTY stand-ins of the same names - the
        # editor only lists them (gamefix.unpack_needed); the unpacker itself is never run (subprocess is stubbed)
        if os.path.isdir(os.path.join(src, "tools", "unpacker")):
            shutil.copytree(os.path.join(src, "tools", "unpacker"), os.path.join(dst, "tools", "unpacker"))
        homes = [("", src)] + [(os.path.join("mods", n), os.path.join(src, "mods", n))
                               for n in (os.listdir(os.path.join(src, "mods")) if os.path.isdir(
                                   os.path.join(src, "mods")) else [])]
        for rel, folder in homes:
            packs = os.path.join(folder, "packs")
            if os.path.isdir(packs):
                os.makedirs(os.path.join(dst, rel, "packs"), exist_ok=True)
                for n in os.listdir(packs):
                    open(os.path.join(dst, rel, "packs", n), "wb").close()
            if rel and os.path.isdir(os.path.join(folder, "data")):
                subprocess.run(["robocopy", os.path.join(folder, "data"), os.path.join(dst, rel, "data"), "/E",
                                "/MT:16", "/NFL", "/NDL", "/NJH", "/NJS", "/NP", "/R:1", "/W:1", "/XF"] +
                               ["*" + x for x in sorted(SKIP_EXT)])
    open(os.path.join(dst, ".done"), "w").close()
    return dst


LINK_EXT = {".dds", ".tga", ".cas", ".spr", ".bpi", ".item", ".texture", ".png", ".wav", ".mp3", ".ttf", ".bik",
            ".exe", ".xdb", ".pack"}


def clone(tpl, run):
    """The run's copy of the template: every text and everything under world/ (the map files the editor writes)
    copied; the big pictures / models outside world/ hard-linked to the TEMPLATE (never the base copy) - the editor
    writes files by a new file + os.replace (textio.py, plan.py), which leaves a link's other side alone. A run
    checks at its end that no linked file of the template changed (template_intact)."""
    linked = []
    for root, dirs, files in os.walk(tpl):
        rel = os.path.relpath(root, tpl)
        dst_root = os.path.normpath(os.path.join(run, rel))
        os.makedirs(dst_root, exist_ok=True)
        in_world = os.path.normcase(rel).startswith(os.path.normcase(os.path.join("data", "world")))
        for f in files:
            if rel == "." and f == ".done":
                continue
            src, dst = os.path.join(root, f), os.path.join(dst_root, f)
            if not in_world and os.path.splitext(f)[1].lower() in LINK_EXT and os.path.getsize(src) > 65536:
                os.link(src, dst)
                linked.append(src)
            else:
                shutil.copy2(src, dst)
    with open(os.path.join(run, ".linked.json"), "w", encoding="utf-8") as fh:
        json.dump({p: [os.path.getsize(p), os.path.getmtime(p)] for p in linked}, fh)


def template_intact(run):
    """[template files a run's hard link changed] (none expected)."""
    try:
        with open(os.path.join(run, ".linked.json"), encoding="utf-8") as fh:
            linked = json.load(fh)
    except OSError:
        return []
    bad = []
    for p, (size, mtime) in linked.items():
        try:
            if os.path.getsize(p) != size or abs(os.path.getmtime(p) - mtime) > 1:
                bad.append(p)
        except OSError:
            bad.append(p)
    return bad


def make_run_dir(game, tag):
    tpl = template(game)
    run = os.path.join(BASE, "runs", "%s-%s" % (game, tag))
    if os.path.exists(run):
        shutil.rmtree(run, ignore_errors=True)
    os.makedirs(run)
    clone(tpl, run)
    home = os.path.join(run, "_editor_home")
    os.makedirs(os.path.join(home, "CampaignEditor_logs"), exist_ok=True)
    data = os.path.join(run, "data")
    key = os.path.normcase(run)
    settings = {"license_accepted": "x", "mod_data": data, "game": run, "games": [run], "own_folder_ok": [key],
                "release_check": False, "reports_check": False, "theme": "light"}
    with open(os.path.join(home, "CampaignEditor_settings.json"), "w", encoding="utf-8") as fh:
        json.dump(settings, fh, indent=1)
    return run, home, data


# ----------------------------------------------------------------------------------------------- the harness
class Rec:
    ORDINARY = ("ValueError", "OSError", "WriteError", "NotWritten", "FileNotFoundError", "PermissionError",
                "LimitError", "OutsideError", "LntError", "MeshError", "ModelDBError", "CasError", "Cancelled",
                "UnicodeDecodeError", "IsADirectoryError", "NotADirectoryError", "FileExistsError",
                "UnidentifiedImageError", "TimeoutError", "ConnectionError", "URLError", "HTTPError")
    # a ValueError whose words are Python's own, not the editor's: a code fault shown as a refusal
    INTERNAL = re.compile(r"invalid literal for|too many values to unpack|not enough values to unpack|is not in list|"
                          r"math domain|could not convert string|substring not found|empty range|"
                          r"object has no attribute|NoneType|not subscriptable|unsupported operand|"
                          r"list index out of range|KeyError|takes \d+ positional|missing \d+ required")

    def __init__(self, args, rng, replay_steps=None):
        self.args = args
        self.rng = rng
        self.replay = replay_steps            # {i: step dict} in replay mode
        self.step_i = -1
        self.cur = None                       # the step being run (its dict)
        self.failures = []
        self.notes = []                       # stubs asked, etc. (counts)
        self.asked = {}
        self.depth = 0
        self.hb = time.monotonic()
        self.loaded = False
        self.written = False
        self.logbuf = []
        self.dlg_queue = []
        self.closed = False
        self.last_tb = ""
        self.old_run = None
        self.run = None
        self.steps_file = None

    # ---- recording
    def note(self, kind, what):
        self.asked[kind] = self.asked.get(kind, 0) + 1
        if self.cur is not None:
            self.cur.setdefault("dlg", []).append({"k": kind, "v": str(what)[:200]})

    def answer(self, kind, options, default=None):
        """A dialog's answer: in replay the recorded one, else a seeded random pick. Recorded either way."""
        pick = None
        if self.dlg_queue:
            for j, d in enumerate(self.dlg_queue):
                if d.get("k") == kind:
                    pick = d.get("a")
                    if isinstance(pick, str) and self.old_run:      # the recorded run's folder -> this run's
                        pick = pick.replace(self.old_run, self.run)
                    del self.dlg_queue[:j + 1]
                    break
        if pick is None or (options and pick not in options and not kind.startswith("ask")):
            pick = self.rng.choice(options) if options else default
        if self.cur is not None:
            self.cur.setdefault("dlg", []).append({"k": kind, "a": pick})
        self.asked[kind] = self.asked.get(kind, 0) + 1
        return pick

    def fail(self, kind, text, extra=None):
        f = {"step": self.step_i, "kind": kind, "text": text}
        if extra:
            f.update(extra)
        self.failures.append(f)
        print("FAIL step %d %s: %s" % (self.step_i, kind, text.strip().splitlines()[-1] if text.strip() else ""),
              flush=True)


R = None


def is_fault(ev):
    """An exception that is a code fault, not the editor's own refusal in words or the system refusing a file."""
    if isinstance(ev, OSError):
        return False
    if isinstance(ev, ValueError):
        return bool(Rec.INTERNAL.search(str(ev)))
    return classify_exc(type(ev).__name__, str(ev)) == "fault"


def classify_exc(name, msg):
    if name in Rec.ORDINARY and not (name == "ValueError" and Rec.INTERNAL.search(msg or "")):
        return "ordinary"
    return "fault"


# ----------------------------------------------------------------------------------------------- stubs
def check_active_exc(kind, title, message):
    """A box shown while an exception is being handled: a code fault (KeyError, AttributeError...) shown as if it
    were a refusal is a failure."""
    et, ev, tb = sys.exc_info()
    if ev is None:
        return
    if str(ev) and str(ev) not in str(message):
        return          # the box says it in the editor's own words ("'Sharpen' is not a number: {"), not Python's
    if is_fault(ev):
        R.fail("error-box-hides-fault", "%s shown while handling %s: %s\nbox: %s\n%s" % (
            kind, type(ev).__name__, ev, message, "".join(traceback.format_exception(et, ev, tb))))


WORDS = ["", "chaos_x", "new_faction", "a b", "1", "-5", "99999", "x" * 120, "Ünïcødé", "slave", "../x", "q"]


def small_pack():
    """chaos_out/pack/data/... and chaos_out/pack.zip: a small pack for the pack and folder dialogs."""
    out = os.path.join(os.path.dirname(R.data), "chaos_out")
    d = os.path.join(out, "pack", "data")
    if not os.path.isdir(d):
        os.makedirs(os.path.join(d, "text"), exist_ok=True)
        src = os.path.join(R.data, "descr_sm_factions.txt")
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(d, "descr_sm_factions.txt"))
        else:                                       # the packed game has none: a small one of its own
            with open(os.path.join(d, "descr_sm_factions.txt"), "w", encoding="latin-1") as fh:
                fh.write("faction\t\tchaos\nculture\t\tnorthern_european\n")
        with open(os.path.join(d, "text", "chaos.txt"), "w", encoding="utf-16") as fh:
            fh.write("{CHAOS}chaos\n")
        import zipfile
        with zipfile.ZipFile(os.path.join(out, "pack.zip"), "w") as z:
            z.write(os.path.join(d, "descr_sm_factions.txt"), "data/descr_sm_factions.txt")
            z.write(os.path.join(d, "text", "chaos.txt"), "data/text/chaos.txt")
    return out


def paths(kind, title, app):
    data = app.mod.data if app is not None and getattr(app, "mod", None) else R.data
    run = os.path.dirname(data)
    out = small_pack()
    if kind == "askdirectory":
        big = [data, run] if (R.args.big_folders or "pack" not in title.lower()) else []
        return ["", os.path.join(run, "no_such_folder"), out, os.path.join(out, "pack")] + big
    return ["", os.path.join(data, "descr_sm_factions.txt"), os.path.join(out, "pack.zip"),
            os.path.join(run, "no_such_file.txt"), os.path.join(data, "world", "maps", "base", "map_regions.tga")]


def chaos_answer(app_holder):
    """The answer function given to the shared harness (devtests/harness.py): every question it intercepts is
    answered by a seeded random pick (in replay: the recorded pick), recorded in the step."""
    def answer(kind, title, text, options):
        check_active_exc(kind, title, text)
        title = str(title or "")
        R.note("asked:" + kind, "%s | %s" % (title, str(text)[:160].replace("\n", " ")))
        if kind == "showerror" and text and Rec.INTERNAL.search(str(text)):
            R.fail("error-box-internal-words", "showerror says: %s" % text)
        if kind in ("showinfo", "showwarning", "showerror"):
            return "ok"
        if kind == "ask" and "not unpacked yet" in str(text) and R.args.unpack != "random":
            return R.answer("unpack", [R.args.unpack == "yes"])
        if kind in ("askyesno", "askokcancel", "askretrycancel", "ask"):
            return R.answer(kind, [True, False])
        if kind == "askyesnocancel":
            return R.answer(kind, [True, False, None])
        if kind == "askquestion":
            return R.answer(kind, ["yes", "no"])
        if kind == "ask_choice":
            n = len(options.get("choices") or [])
            cancel = options.get("cancel")
            if FAULT_WORDS in str(text):
                return cancel if cancel is not None else 1          # 'Go on working'
            return R.answer(kind, list(range(n)) + ([cancel] if cancel is not None and cancel >= n else []))
        if kind.startswith("filedialog."):
            k = kind.split(".", 1)[1]
            if k in ("askopenfile", "askopenfiles", "asksaveasfile"):
                return None
            base = "askdirectory" if k == "askdirectory" else "askopenfilename"
            p = R.answer(base, paths(base, title, app_holder[0]))
            if k == "asksaveasfilename" and p:
                # the extension the box asks for (defaultextension / its first file type), or now and then a wrong
                # one a person may type
                ext = options.get("defaultextension") or ""
                ft = options.get("filetypes") or ()
                if not ext and ft:
                    m = re.search(r"\*(\.\w+)", str(ft[0][1] if isinstance(ft[0], (tuple, list)) else ft[0]))
                    ext = m.group(1) if m else ""
                ext = R.answer("save-ext", [ext or ".txt", ext or ".txt", ".txt", ""])
                p = os.path.join(os.path.dirname(R.data), "chaos_out", "saved_%d%s" % (R.step_i, ext))
                os.makedirs(os.path.dirname(p), exist_ok=True)
            if k == "askopenfilenames":
                return (p,) if p else ()
            return p or None
        if kind.startswith("simpledialog."):
            v = R.answer(kind, WORDS + [None])
            if v is None:
                return None
            try:
                return {"askinteger": int, "askfloat": float}.get(kind.split(".")[1], str)(v)
            except ValueError:
                return None
        if kind == "colorchooser.askcolor":
            v = R.answer(kind, ["#ff0000", "#00ff00", "#123456", None])
            return None if v is None else (tuple(int(v[i:i + 2], 16) for i in (1, 3, 5)), v)
        if kind == "menu.tk_popup":
            idx = options.get("indexes") or []
            return R.answer(kind, idx + [None])
        return None                                       # modal-window / modal-variable: closed (cancel)
    return answer


def install_stubs(tk):
    """What the shared harness does not cover: the browser, the network, starting programs, sounds, the user's
    clipboard and screen."""
    import webbrowser
    import urllib.request
    import urllib.error
    webbrowser.open = lambda url, *a, **k: R.note("webbrowser.open", url) or True
    webbrowser.open_new = webbrowser.open_new_tab = webbrowser.open

    def no_net(req, *a, **k):
        R.note("urlopen", getattr(req, "full_url", req))
        raise urllib.error.URLError("chaos test: no network")
    urllib.request.urlopen = no_net
    os.startfile = lambda *a, **k: R.note("os.startfile", a)

    class FakeProc:
        returncode = 1
        pid = 0
        stdout = b""
        stderr = b""

        def __init__(self, *a, **k):
            pass

        def poll(self):
            return 1

        def wait(self, *a, **k):
            return 1

        def communicate(self, *a, **k):
            return (b"", b"")

        def kill(self):
            pass
        terminate = kill

    def popen(args, *a, **k):
        R.note("subprocess.Popen", args)
        return FakeProc()

    def run(args, *a, **k):
        R.note("subprocess.run", args)
        return subprocess.CompletedProcess(args, 1, b"", b"")
    subprocess.Popen = popen
    subprocess.run = run
    subprocess.call = lambda args, *a, **k: (R.note("subprocess.call", args), 1)[1]
    subprocess.check_output = lambda args, *a, **k: (R.note("subprocess.check_output", args), b"")[1]
    try:
        import winsound
        winsound.PlaySound = lambda *a, **k: R.note("winsound", a[:1])
        winsound.Beep = lambda *a, **k: None
        winsound.MessageBeep = lambda *a, **k: None
    except ImportError:
        pass
    tk.Misc.clipboard_clear = lambda self, **kw: R.note("clipboard_clear", "")
    tk.Misc.clipboard_append = lambda self, s, **kw: R.note("clipboard_append", s[:60])
    tk.Misc.clipboard_get = lambda self, **kw: "chaos clipboard"
    tk.Misc.focus_force = tk.Misc.focus_set
    tk.Misc.bell = lambda self, *a, **k: None
    tk.Misc.wait_visibility = lambda self, window=None: None
    try:
        from PIL import ImageGrab
        ImageGrab.grab = lambda *a, **k: (R.note("ImageGrab.grab", ""), None)[1]
        ImageGrab.grabclipboard = lambda *a, **k: None
    except ImportError:
        pass
    # besides off-screen (the harness): see-through, so not even a taskbar preview shows them
    real_init = tk.Toplevel.__init__

    def tl_init(self, *a, **k):
        real_init(self, *a, **k)
        self._harness_keep = True       # a tool window stays while the monkey works in it (closed by the cap of 6)
        try:
            self.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
    tk.Toplevel.__init__ = tl_init


def widget_text(w):
    try:
        return str(w.cget("text"))
    except Exception:
        return ""


def all_text(w, out=None, depth=0):
    out = [] if out is None else out
    if depth > 30:
        return out
    t = widget_text(w)
    if t:
        out.append(t)
    try:
        if w.winfo_class() == "Text":
            out.append(w.get("1.0", "end")[:2000])
        kids = w.winfo_children()
    except Exception:
        kids = []
    for c in kids:
        all_text(c, out, depth + 1)
    return out


def run_postcommand(menu):
    try:
        pc = menu.cget("postcommand")
        if pc:
            menu.tk.call(pc)
    except Exception:
        pass


def menu_entries(menu, prefix=""):
    """[(index, label)] of the enabled command / check / radio entries (cascades flattened into (menu, i))."""
    out = []
    try:
        end = menu.index("end")
    except Exception:
        return out
    if end is None:
        return out
    for i in range(end + 1):
        try:
            t = menu.type(i)
            if t in ("separator", "tearoff"):
                continue
            if str(menu.entrycget(i, "state")) == "disabled":
                continue
            label = str(menu.entrycget(i, "label"))
            if t in ("command", "checkbutton", "radiobutton"):
                out.append((i, prefix + label))
        except Exception:
            continue
    return out


def menu_tree(menu, prefix="", depth=0):
    """[(menu, index, label path)] through cascades."""
    out = []
    if depth > 4:
        return out
    run_postcommand(menu)
    for i, l in menu_entries(menu):
        out.append((menu, i, prefix + l))
    try:
        end = menu.index("end")
        for i in range(0 if end is None else end + 1):
            if menu.type(i) == "cascade" and str(menu.entrycget(i, "state")) != "disabled":
                sub = menu.nametowidget(menu.entrycget(i, "menu"))
                out += menu_tree(sub, prefix + str(menu.entrycget(i, "label")) + " > ", depth + 1)
    except Exception:
        pass
    return out


FAULT_WORDS = "Something went wrong inside the editor"


def walk(w, depth=0):
    out = []
    if depth > 40:
        return out
    try:
        kids = w.winfo_children()
    except Exception:
        return out
    for c in kids:
        out.append(c)
        out += walk(c, depth + 1)
    return out


def usable(w):
    try:
        if not w.winfo_viewable():
            return False
        try:
            if w.instate(["disabled"]):
                return False
        except Exception:
            if str(w.cget("state")) == "disabled":
                return False
        return True
    except Exception:
        return False


ENTRY_WORDS = ["", "0", "1", "-1", "2", "50", "999999", "3.5", "abc", "chaos_new", "new faction", "Ünïcødé ß",
               "   ", "x" * 300, "../..", "C:\\", "slave", "'\"", ";comment", "{", "}", "a,b", "1e9", "-0", "nan"]
KEYS = ["<Control-z>", "<Control-y>", "<F5>", "<Escape>", "<Return>", "<Tab>", "<Control-s>", "<Control-p>",
        "<Delete>", "<Up>", "<Down>", "<space>", "<Control-1>", "<Control-2>", "<Control-3>", "<Control-4>",
        "<Control-5>", "<Control-6>", "<Control-7>", "<Control-8>", "<Control-9>", "<F1>"]


# ----------------------------------------------------------------------------------------------- the driver
class Driver:
    WEIGHTS = [("invoke", 30), ("menu", 9), ("combo", 12), ("entry", 9), ("tab", 8), ("key", 9), ("undo", 4),
               ("double", 4), ("select", 7), ("canvas", 4), ("close", 3), ("apply", 2), ("scale", 2)]

    FAST_WEIGHTS = [("invoke", 22), ("menu", 6), ("combo", 10), ("entry", 7), ("tab", 8), ("key", 9), ("undo", 5),
                    ("double", 12), ("select", 6), ("canvas", 8), ("close", 2), ("apply", 3), ("scale", 2),
                    ("pair", 16)]

    def __init__(self, app, tk, fast=False, selftest=False):
        self.selftest = selftest
        self.app = app
        self.tk = tk
        self.fast = fast
        if fast:
            self.WEIGHTS = self.FAST_WEIGHTS

    # ---- the widgets on show
    def tops(self):
        out = [self.app]
        for w in walk(self.app):
            if isinstance(w, self.tk.Toplevel):
                try:
                    if w.winfo_viewable():
                        out.append(w)
                except Exception:
                    pass
        return out

    def widgets(self, classes):
        out = []
        for w in walk(self.app):
            try:
                if w.winfo_class() in classes and usable(w):
                    out.append(w)
            except Exception:
                pass
        out.sort(key=lambda w: str(w))
        return out

    def describe(self, w):
        try:
            top = w.winfo_toplevel().title()
        except Exception:
            top = ""
        return {"path": str(w), "cls": w.winfo_class(), "text": widget_text(w)[:80], "top": top}

    def find(self, d):
        try:
            w = self.app.nametowidget(d["path"])
            if w.winfo_exists() and w.winfo_class() == d["cls"]:
                return w
        except Exception:
            pass
        for w in walk(self.app):        # the same kind of widget with the same words in the same window
            try:
                if w.winfo_class() == d["cls"] and widget_text(w)[:80] == d["text"] and d["text"] and \
                        w.winfo_toplevel().title() == d["top"] and usable(w):
                    return w
            except Exception:
                pass
        def bare_of(path):                  # the same place in a page / window made again (.!recolourpage5 ...)
            return re.sub(r"^(\.!\D+)\d*", r"\1", path)
        bare = bare_of(d["path"])
        for w in walk(self.app):
            try:
                if bare_of(str(w)) == bare and w.winfo_class() == d["cls"] and w.winfo_exists():
                    return w
            except Exception:
                pass
        return None

    # ---- choosing (random mode)
    def choose(self, rng):
        kinds = [k for k, _ in self.WEIGHTS]
        weights = [wt for _, wt in self.WEIGHTS]
        for _ in range(8):
            kind = rng.choices(kinds, weights)[0]
            st = getattr(self, "c_" + kind)(rng)
            if st:
                st["kind"] = kind
                return st
        return {"kind": "key", "key": "<Escape>", "w": self.describe(self.app)}

    def c_pair(self, rng):
        """A fast user: a second action started before the first one ends (Apply then Undo, Load then a tab...)."""
        first = rng.choice(["apply", "apply", "load", "invoke", "combo", "double", "preview"])
        second = rng.choice(["undo", "undo", "tab", "invoke", "key", "close", "canvas"])
        a = self.sub(first, rng)
        b = self.sub(second, rng)
        if not a or not b:
            return None
        return {"a": a, "b": b}

    def sub(self, kind, rng):
        if kind == "load":
            return {"kind": "key", "key": "<F5>", "w": self.describe(self.app), "focus": False}
        if kind == "preview":
            return {"kind": "key", "key": "<Control-p>", "w": self.describe(self.app), "focus": False}
        st = getattr(self, "c_" + kind)(rng)
        if st:
            st.setdefault("kind", kind)
        return st

    def c_invoke(self, rng):
        ws = self.widgets(("TButton", "Button", "TCheckbutton", "Checkbutton", "TRadiobutton", "Radiobutton"))
        return {"w": self.describe(rng.choice(ws))} if ws else None

    def c_double(self, rng):
        ws = self.widgets(("TButton", "Button"))
        return {"w": self.describe(rng.choice(ws))} if ws else None

    def c_apply(self, rng):
        ws = [w for w in self.widgets(("TButton", "Button"))
              if re.match(r"\s*(Apply|Write|Preview)", widget_text(w))]
        if ws:
            return {"w": self.describe(rng.choice(ws))}
        return {"kind": "key", "key": "<Control-s>", "w": self.describe(self.app)}

    def c_menu(self, rng):
        items = []
        for mb in self.widgets(("TMenubutton", "Menubutton")):
            try:
                m = mb.nametowidget(mb.cget("menu"))
            except Exception:
                continue
            for menu, i, label in menu_tree(m):
                items.append((mb, menu, label))
        try:
            bar = self.app.cget("menu")
            if bar:
                m = self.app.nametowidget(bar)
                for menu, i, label in menu_tree(m):
                    items.append((self.app, menu, label))
        except Exception:
            pass
        if not items:
            return None
        if not self.selftest:                # Tools > Test mod (the author's stress test): minutes of disk work
            items = [x for x in items if "stress test" not in x[2]]
        if not items:
            return None
        mb, menu, label = rng.choice(items)
        return {"w": self.describe(mb), "label": label}

    def c_combo(self, rng):
        ws = self.widgets(("TCombobox",))
        if not ws:
            return None
        w = rng.choice(ws)
        vals = list(w.cget("values") or ())
        ro = str(w.cget("state")) == "readonly"
        if ro and not vals:                 # a person cannot type into a read-only list with nothing in it
            return None
        if vals and (ro or rng.random() < .8):
            v = rng.choice(vals)
        else:
            v = rng.choice(ENTRY_WORDS)
        return {"w": self.describe(w), "value": str(v)}

    def c_entry(self, rng):
        ws = self.widgets(("TEntry", "Entry", "TSpinbox", "Spinbox", "Text"))
        if not ws:
            return None
        w = rng.choice(ws)
        if w.winfo_class() == "Text" and str(w.cget("state")) == "disabled":
            return None
        return {"w": self.describe(w), "value": rng.choice(ENTRY_WORDS),
                "then": rng.choice(["<Return>", "<FocusOut>", "<KeyRelease>", "<Tab>", ""])}

    def c_tab(self, rng):
        ws = self.widgets(("TNotebook",))
        if not ws:
            return None
        w = rng.choice(ws)
        tabs = [i for i, t in enumerate(w.tabs()) if str(w.tab(t, "state")) != "hidden"]
        if not tabs:
            return None
        return {"w": self.describe(w), "index": rng.choice(tabs)}

    def c_key(self, rng):
        return {"key": rng.choice(KEYS), "w": self.describe(self.app), "focus": rng.random() < .5}

    def c_undo(self, rng):
        return {"kind": "key", "key": rng.choice(["<Control-z>", "<Control-y>"]), "w": self.describe(self.app),
                "focus": False}

    def c_select(self, rng):
        ws = self.widgets(("Treeview", "Listbox"))
        if not ws:
            return None
        w = rng.choice(ws)
        if w.winfo_class() == "Treeview":
            items = list(w.get_children(""))
            if not items:
                return None
            it = rng.choice(items)
            return {"w": self.describe(w), "item": it, "how": rng.choice(["select", "select", "double", "right"])}
        n = w.size()
        if not n:
            return None
        return {"w": self.describe(w), "item": rng.randrange(n), "how": rng.choice(["select", "select", "double",
                                                                                     "right"])}

    def c_canvas(self, rng):
        ws = self.widgets(("Canvas",))
        ws = [w for w in ws if w.winfo_width() > 40 and w.winfo_height() > 40]
        if not ws:
            return None
        w = rng.choice(ws)
        x, y = rng.randrange(w.winfo_width()), rng.randrange(w.winfo_height())
        return {"w": self.describe(w), "x": x, "y": y,
                "how": rng.choice(["click", "click", "right", "drag", "wheel", "double"])}

    def c_close(self, rng):
        tops = [t for t in self.tops() if t is not self.app]
        if not tops:
            return None
        return {"w": self.describe(rng.choice(tops)), "how": rng.choice(["protocol", "protocol", "escape"])}

    def c_scale(self, rng):
        ws = self.widgets(("TScale", "Scale"))
        if not ws:
            return None
        w = rng.choice(ws)
        lo, hi = float(w.cget("from")), float(w.cget("to"))
        return {"w": self.describe(w), "value": lo + (hi - lo) * rng.random()}

    # ---- doing
    def do(self, st):
        tk = self.tk
        kind = st["kind"]
        if kind == "pair":                  # both at once: no turn of the loop between them
            self.do(st["a"])
            self.do(st["b"])
            if st["a"].get("skipped") and st["b"].get("skipped"):
                st["skipped"] = "both gone"
            return
        w = self.find(st["w"]) if "w" in st else None
        if w is None and kind not in ("key", "undo"):
            st["skipped"] = "widget gone"
            return
        if w is None:
            w = self.app
        if kind in ("invoke", "apply"):
            if w.winfo_class() in ("TButton", "Button", "TCheckbutton", "Checkbutton", "TRadiobutton",
                                   "Radiobutton"):
                w.invoke()
            else:
                self.key(w, st.get("key", "<Control-s>"))
        elif kind == "double":
            w.invoke()
            try:
                if w.winfo_exists() and usable(w):
                    w.invoke()
            except tk.TclError:
                pass
        elif kind == "menu":
            m = w.nametowidget(w.cget("menu")) if w is not self.app else self.app.nametowidget(self.app.cget("menu"))
            for menu, i, label in menu_tree(m):
                if label == st["label"]:
                    menu.invoke(i)
                    break
            else:
                st["skipped"] = "menu entry gone"
        elif kind == "combo":
            w.set(st["value"])
            w.event_generate("<<ComboboxSelected>>")
        elif kind == "entry":
            if w.winfo_class() == "Text":
                w.delete("1.0", "end")
                w.insert("1.0", st["value"])
                w.event_generate("<<Modified>>")
                w.event_generate("<KeyRelease>")
            else:
                w.delete(0, "end")
                w.insert(0, st["value"])
                if st.get("then"):
                    w.event_generate(st["then"])
        elif kind == "tab":
            tabs = w.tabs()
            if st.get("tabtext"):           # a hand-written repro names the tab
                st["index"] = next((i for i, t in enumerate(tabs) if w.tab(t, "text").strip() == st["tabtext"]),
                                   len(tabs))
            if st["index"] < len(tabs):
                w.select(tabs[st["index"]])
            else:
                st["skipped"] = "tab gone"
        elif kind in ("key", "undo"):
            target = w
            if st.get("focus"):
                f = self.app.focus_get()
                target = f if f is not None else w
            self.key(target, st["key"])
        elif kind == "select":
            if w.winfo_class() == "Treeview":
                it = st["item"]
                if not w.exists(it):
                    st["skipped"] = "row gone"
                    return
                w.see(it)
                w.selection_set(it)
                w.focus(it)
                w.event_generate("<<TreeviewSelect>>")
                if st["how"] in ("double", "right"):
                    w.update_idletasks()
                    bb = w.bbox(it)
                    if bb:
                        x, y = bb[0] + min(10, bb[2] // 2), bb[1] + bb[3] // 2
                        if st["how"] == "double":
                            for _ in range(2):
                                w.event_generate("<Button-1>", x=x, y=y)
                                w.event_generate("<ButtonRelease-1>", x=x, y=y)
                        else:
                            w.event_generate("<Button-3>", x=x, y=y)
            else:
                i = st["item"]
                if i >= w.size():
                    st["skipped"] = "row gone"
                    return
                w.selection_clear(0, "end")
                w.selection_set(i)
                w.activate(i)
                w.see(i)
                w.event_generate("<<ListboxSelect>>")
                if st["how"] in ("double", "right"):
                    w.update_idletasks()
                    bb = w.bbox(i)
                    if bb:
                        for _ in range(2 if st["how"] == "double" else 1):
                            w.event_generate("<Button-1>" if st["how"] == "double" else "<Button-3>",
                                             x=bb[0] + 5, y=bb[1] + 2)
                            if st["how"] == "double":
                                w.event_generate("<ButtonRelease-1>", x=bb[0] + 5, y=bb[1] + 2)
        elif kind == "canvas":
            x, y, how = st["x"], st["y"], st["how"]
            if how == "click":
                w.event_generate("<Button-1>", x=x, y=y)
                w.event_generate("<ButtonRelease-1>", x=x, y=y)
            elif how == "double":
                for _ in range(2):              # Tk makes the double click of two quick ones
                    w.event_generate("<Button-1>", x=x, y=y)
                    w.event_generate("<ButtonRelease-1>", x=x, y=y)
            elif how == "right":
                w.event_generate("<Button-3>", x=x, y=y)
                w.event_generate("<ButtonRelease-3>", x=x, y=y)
            elif how == "drag":                 # press - move - release in one go (a quick drag)
                w.event_generate("<Button-1>", x=x, y=y)
                for k in range(1, 6 if self.fast else 2):
                    w.event_generate("<B1-Motion>", x=x + 15 * k, y=y + 10 * k)
                w.event_generate("<ButtonRelease-1>", x=x + 15 * k, y=y + 10 * k)
            elif how == "wheel":
                w.event_generate("<MouseWheel>", x=x, y=y, delta=120 if (x + y) % 2 else -120)
        elif kind == "close":
            if st["how"] == "escape":
                w.event_generate("<Escape>")
            else:
                cmd = w.protocol("WM_DELETE_WINDOW")
                if cmd:
                    w.tk.call(cmd)
                else:
                    w.destroy()
        elif kind == "scale":
            w.set(st["value"])

    def key(self, w, seq):
        w.event_generate(seq)
        m = re.match(r"<(Control-)?(.+)>", seq)
        if m and m.group(2) not in ("FocusOut",):
            try:
                w.event_generate("<KeyRelease-%s>" % m.group(2).split("-")[-1])
            except self.tk.TclError:
                pass


# ----------------------------------------------------------------------------------------------- data checks
def own_factions(data):
    out = []
    with open(os.path.join(data, "descr_sm_factions.txt"), encoding="latin-1") as fh:
        for line in fh:
            t = line.split(";")[0].split()
            if len(t) >= 2 and t[0] == "faction":
                out.append(t[1].rstrip(","))
    return out


def own_campaigns(data):
    root = os.path.join(data, "world", "maps", "campaign")
    out = []
    if not os.path.isdir(root):
        return out

    def has(d):
        return os.path.isdir(d) and any(n.lower() == "descr_strat.txt" for n in os.listdir(d))
    for n in os.listdir(root):
        if has(os.path.join(root, n)):
            out.append(n)
        if n.lower() == "custom" and os.path.isdir(os.path.join(root, n)):
            for c in os.listdir(os.path.join(root, n)):
                if has(os.path.join(root, n, c)):
                    out.append("%s/%s" % (n, c))
    return sorted(out)


def own_owners(strat_file):
    owners, cur, in_settlement = {}, None, False
    with open(strat_file, encoding="latin-1") as fh:
        for line in fh:
            t = line.split(";")[0].replace(",", " ").split()
            if not t:
                continue
            if t[0] == "faction" and len(t) >= 2:
                cur = t[1]
            elif t[0] == "settlement":
                in_settlement = True
            elif t[0] == "region" and len(t) >= 2 and in_settlement and cur:
                owners[t[1]] = cur
                in_settlement = False
            elif t[0] in ("character", "character_record", "relative", "army"):
                in_settlement = False
            elif t[0] in ("core_attitudes", "faction_relationships", "script"):
                cur = None
    return owners


def check_data(app):
    """What the window shows equals what the files say (only when nothing waits for Apply)."""
    out = []
    if not app.mod:
        return out
    data = app.mod.data
    if not os.path.isfile(os.path.join(data, "descr_sm_factions.txt")):
        return out
    facs = own_factions(data)
    want = [f for f in facs if f != "slave"] + (["slave"] if app.editing() and "slave" in facs else [])
    shown = list(app.cb_template._labels.keys())
    if shown != want:
        out.append("faction list differs from descr_sm_factions.txt: shown %s, file %s (missing %s, extra %s)" % (
            len(shown), len(want), sorted(set(want) - set(shown)), sorted(set(shown) - set(want))))
    camps = own_campaigns(data)
    shown_c = sorted(app.cb_campaign.cget("values") or ())
    if camps and sorted(map(str, shown_c)) != camps:
        out.append("campaign list differs: shown %s, files %s" % (list(shown_c), camps))
    c = app.v_campaign.get()
    if c and c in camps and app.strat is not None:
        if app.map_owners or app.new_regions or app.v_search.get().strip() or \
                app.v_owner.get() not in ("", "(all)") or app.session_parts():
            return out
        f = app.mod.campaign_file(c, "descr_strat.txt")
        own = own_owners(f)
        rows = {}
        for iid in app.tv.get_children(""):
            vals = app.tv.item(iid, "values")
            rows[iid] = vals[1] if len(vals) > 1 else None
        bad = [(r, o, rows.get(r)) for r, o in own.items() if rows.get(r) != o]
        extra = [r for r, o in rows.items() if r not in own and o != "slave"]
        if bad or extra:
            out.append("town owners shown differ from %s: %s%s" % (f, bad[:8], (" extra " + str(extra[:8]))
                                                                  if extra else ""))
    return out


# ----------------------------------------------------------------------------------------------- one run
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", choices=("rome", "m2", "m2packed"))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--steps", type=int, default=500)
    ap.add_argument("--replay", help="a failure / steps .json to repeat")
    ap.add_argument("--only", help="replay: only these step numbers (comma list)")
    ap.add_argument("--shrink", help="shrink a failure .json to a minimal step list")
    ap.add_argument("--which", default="", help="with --shrink: only the signatures holding these words")
    ap.add_argument("--hang", type=float, default=10.0, help="seconds without a Tk loop answer = hang")
    ap.add_argument("--hard", type=float, default=900.0, help="seconds of hang after which the run stops")
    ap.add_argument("--big-folders", action="store_true", help="pack dialogs may also get the whole mod folder")
    ap.add_argument("--selftest", action="store_true", help="also Tools > Test mod (the author's stress test)")
    ap.add_argument("--fast", action="store_true", help="a fast user: no wait between actions, two at once")
    ap.add_argument("--unpack", choices=("no", "yes", "random"), default="random",
                    help="the answer to Medieval II's 'Unpack it now?' (m2packed)")
    ap.add_argument("--visible", action="store_true")
    ap.add_argument("--keep", action="store_true", help="keep the run folder even when nothing failed")
    ap.add_argument("--stop-on-fail", action="store_true")
    ap.add_argument("--signature", help="replay: exit 10 when a failure with this signature happens")
    ap.add_argument("--tag", default=None)
    args = ap.parse_args()
    if args.shrink:
        return shrink(args)
    replay = None
    old_run = None
    if args.replay:
        with open(args.replay, encoding="utf-8") as fh:
            rep = json.load(fh)
        args.game = rep["game"]
        args.seed = rep["seed"]
        args.fast = args.fast or rep.get("fast", False)
        if args.unpack == "random":
            args.unpack = rep.get("unpack", "random")
        replay = rep["steps"]
        old_run = rep.get("run")
        if args.only:
            keep = {int(x) for x in args.only.split(",") if x != ""}
            replay = [s for s in replay if s["i"] in keep]
    if not args.game:
        ap.error("--game or --replay")
    tag = args.tag or ("%d%s" % (args.seed, "-fast" if args.fast else "") if not replay else
                       "%d-replay-%d" % (args.seed, os.getpid()))
    run, home, data = make_run_dir(args.game, tag)

    # ---- isolation first: nothing of the editor is imported before its home is set
    os.chdir(OLD)
    sys.path.insert(0, OLD)
    sys.path.insert(0, os.path.dirname(HERE))
    global R
    rng = random.Random(args.seed)
    R = Rec(args, rng)
    R.data = data
    R.run = run
    R.old_run = old_run
    app_holder = [None]
    import harness                                  # the shared harness: every dialog answered, off-screen
    HX = harness.install(answer=chaos_answer(app_holder), offscreen=True, step=lambda: R.step_i, home=home)
    from campaign_editor import log
    log._path = None
    log.move_into_own_folder = lambda: []
    log.beside_exe = lambda: []
    from campaign_editor import settings as ce_settings
    ce_settings._data = None
    assert os.path.normcase(log.home()) == os.path.normcase(home), log.home()
    assert os.path.normcase(os.path.dirname(ce_settings._path())) == os.path.normcase(home)

    import tkinter as tk
    install_stubs(tk)
    real_write = log.write

    def write(text):
        R.logbuf.append(str(text))
        return real_write(text)
    log.write = write
    from campaign_editor import relocate
    relocate.move_to = lambda *a, **k: R.note("relocate.move_to", a) or None
    relocate.start = lambda *a, **k: R.note("relocate.start", a)
    relocate.desktop_shortcut = lambda *a, **k: R.note("relocate.shortcut", a)
    try:
        from campaign_editor import gui_report
        gui_report.snap_window = lambda *a, **k: R.note("snap_window", "") or False
        from campaign_editor import gui_lookboard  # noqa: F401
    except Exception:
        pass
    from campaign_editor import gui

    os.makedirs(RESULTS, exist_ok=True)
    name = "%s-seed%d%s%s" % (args.game, args.seed, "-fast" if args.fast else "", "-replay" if replay else "")
    steps_path = os.path.join(RESULTS, name + ".steps.jsonl")
    sf = open(steps_path, "w", encoding="utf-8")  # noqa: SIM115  (kept open for the whole run)
    hangfile = os.path.join(RESULTS, name + ".hang.txt")
    if os.path.exists(hangfile):
        os.remove(hangfile)

    def save_failure(final=False):
        out = {"game": args.game, "seed": args.seed, "fast": args.fast, "unpack": args.unpack, "steps": steps, "failures": R.failures, "run": run,
               "asked": R.asked}
        p = os.path.join(RESULTS, name + ".json")
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1, default=str)
        return p

    real_rce = gui.App.report_callback_exception

    def rce(exc, val, tb):
        """The window's callback exceptions: recorded with the traceback, then the editor's own handling (its
        fault window, answered by the harness and recorded there as 'editor fault window')."""
        text = "".join(traceback.format_exception(exc, val, tb))
        R.last_tb = text
        if is_fault(val):
            R.fail("callback-exception", text)
        else:
            R.note("callback-refusal", "%s: %s" % (exc.__name__, val))
        return real_rce(app_holder[0], exc, val, tb)
    real_load, real_write_parts = gui.App._load, gui.App._write

    def _load(self):
        r = real_load(self)
        R.loaded = True
        return r

    def _write(self, *a, **k):
        r = real_write_parts(self, *a, **k)
        R.written = True
        return r
    gui.App._load = _load
    for meth in ("undo", "redo", "load_clicked", "create", "preview"):     # to see the keys reach the editor
        def counted(self, *a, _real=getattr(gui.App, meth), _m=meth, **k):
            R.asked["called-" + _m] = R.asked.get("called-" + _m, 0) + 1
            return _real(self, *a, **k)
        setattr(gui.App, meth, counted)
    gui.App._write = _write

    # ---- watchdog
    stop = threading.Event()

    def watchdog():
        """The harness records a hang (> 10 s) with every stack and the run goes on; a hang past --hard s stops
        the run here (stacks kept)."""
        dumped = None
        while not stop.wait(1.0):
            late = time.monotonic() - R.hb
            if late > args.hang and dumped != R.step_i:
                # the harness says it too, but cuts the stacks short: the window's own thread is in this dump
                dumped = R.step_i
                with open(hangfile, "a", encoding="utf-8") as fh:
                    fh.write("\n=== HANG at step %d (no Tk loop answer for %.0f s)\nstep: %s\n\n" % (
                        R.step_i, late, json.dumps(R.cur, default=str)))
                    faulthandler.dump_traceback(file=fh, all_threads=True)
                with open(hangfile, encoding="utf-8") as fh:
                    hf = {"step": R.step_i, "kind": "hang", "text": "HANG" + fh.read().split("=== HANG")[-1]}
                R.failures.append(hf)
                print("HANG at step %d (%s)" % (R.step_i, signature(hf)), flush=True)
                if args.signature and signature(hf) == args.signature:
                    save_failure()
                    sys.stdout.flush()
                    os._exit(10)
            if late > args.hard:
                with open(hangfile, "a", encoding="utf-8") as fh:
                    fh.write("\n=== HANG at step %d (no Tk loop answer for %.0f s)\nstep: %s\n\n" % (
                        R.step_i, late, json.dumps(R.cur, default=str)))
                    faulthandler.dump_traceback(file=fh, all_threads=True)
                with open(hangfile, encoding="utf-8") as fh:
                    R.failures.append({"step": R.step_i, "kind": "hang", "text": "HANG" + fh.read().split(
                        "=== HANG")[-1]})
                print("still hung after %.0f s - run stopped; stacks in %s" % (late, hangfile), flush=True)
                try:
                    sf.flush()
                    save_failure()
                except Exception:
                    traceback.print_exc()
                sys.stdout.flush()
                os._exit(3)
    threading.Thread(target=watchdog, daemon=True, name="chaos-watchdog").start()

    t0 = time.time()
    app = gui.App()
    app_holder[0] = app
    HX.watch(app)
    app.report_callback_exception = rce              # after watch(): ours keeps the editor's own handling
    try:
        app.attributes("-alpha", 0.0)
    except tk.TclError:
        pass
    seen_hx = [0]

    def harvest():
        """The shared harness's records into ours: an error box is a refusal (looked at by chaos_answer), the rest
        are failures."""
        for f in HX.failures[seen_hx[0]:]:
            what, detail = f["what"], f["detail"]
            if what == "error box" or what.startswith("window does not answer"):
                continue                            # (a hang: our watchdog keeps the whole stacks)
            kind = {"editor fault window": "fault-window", "uncaught exception": "sys.excepthook",
                    "exception in a thread": "thread-exception", "answer script raised": "harness"}.get(
                what, "hang" if what.startswith("window does not answer") else what)
            if kind == "fault-window":
                if R.failures and R.failures[-1]["kind"] == "callback-exception" and \
                        R.failures[-1]["step"] == R.step_i:
                    continue                        # the same fault, its traceback already recorded
                detail += "\n" + (R.last_tb or "")
            if kind == "hang":
                detail = "HANG step %s\n%s" % (f.get("step"), detail)
            R.fail(kind, detail)
        seen_hx[0] = len(HX.failures)
    real_destroy = app.destroy

    def destroy():
        R.note("app.destroy", "")
        R.closed = True
        real_destroy()
    app.destroy = destroy

    def closed_from_outside():
        """The window's close box (nothing of the monkey presses it - main()'s close() is not in use here): another
        program closed the window. Said and the run ends cleanly - not the editor's failure."""
        R.note("closed-from-outside", "WM_DELETE_WINDOW at step %d" % R.step_i)
        print("the window was closed from outside at step %d - run ended" % R.step_i, flush=True)
        R.closed = True
        app.quit()
    app.protocol("WM_DELETE_WINDOW", closed_from_outside)

    def tick():
        R.hb = time.monotonic()
        try:
            app.after(200, tick)
        except tk.TclError:
            pass
    tick()

    def settle(limit=3.0):
        """After an action: a few turns of the Tk loop, then while the editor's busy bar runs, up to `limit` s
        (yields the ms to wait; the loop itself is app.mainloop(), as in the real editor). --fast: no wait at all,
        the next action comes at the loop's next turn."""
        if args.fast:
            yield 1
            return
        yield 30
        end = time.monotonic() + limit
        while getattr(app, "_busy_n", 0) and time.monotonic() < end:
            yield 50

    steps = []
    result = {}

    def body():
        R.cur = {"i": -1, "kind": "start"}
        R.step_i = -1
        yield from settle(60)                           # load_last loads the run's data
        if args.game == "m2packed":                     # nothing to load by itself: Load pressed on the packed game
            app.v_path.set(data)
            app.load_clicked()
            yield from settle(10)
        end_t = time.monotonic() + (5 if args.game == "m2packed" else 120)
        while not app.mod and time.monotonic() < end_t:
            yield 100
        if not app.mod and args.game != "m2packed":
            R.fail("start", "the run's data was not loaded at start: %s" % app.status.get())
        print("loaded %s in %.1f s: %s" % (data, time.time() - t0, app.status.get()), flush=True)
        harvest()
        for msg in check_data(app):
            R.fail("data-mismatch", msg)
        steps.append(R.cur)
        drv = Driver(app, tk, fast=args.fast, selftest=args.selftest)
        result["drv"] = drv
        plan = replay if replay is not None else range(args.steps)
        for n, item in enumerate(plan):
            if R.closed:
                break
            if replay is not None:
                st = {k: v for k, v in item.items() if k not in ("dlg", "skipped", "fails", "t", "tclerror")}
                R.dlg_queue = [d for d in item.get("dlg", []) if "a" in d]
                R.step_i = st["i"]
            else:
                R.step_i = n
                try:
                    st = drv.choose(rng)
                except Exception:
                    R.fail("harness", "choosing: " + traceback.format_exc())
                    continue
                st["i"] = n
            R.cur = st
            steps.append(st)
            sf.write(json.dumps({k: v for k, v in st.items() if k != "dlg"}, default=str) + "\n")
            sf.flush()
            nfail = len(R.failures)
            R.loaded = R.written = False
            R.logbuf = []
            t_step = time.monotonic()
            if st.get("kind") == "dump":        # a hand-written repro: the widgets whose path matches
                print("\n".join("%s %s %r usable=%s" % (w, w.winfo_class(), widget_text(w)[:40], usable(w))
                                for w in walk(app) if re.search(st["re"], str(w))), flush=True)
                continue
            if st.get("kind") == "wait":        # a hand-written repro: let the window work for a while
                end_w = time.monotonic() + st.get("s", 1)
                while time.monotonic() < end_w:
                    yield 100
                continue
            try:
                drv.do(st)
            except tk.TclError as e:
                st["tclerror"] = str(e)     # a widget gone between choosing and doing: not the editor's fault
            except Exception:
                R.fail("harness", "doing %s: %s" % (st, traceback.format_exc()))
            if R.closed:
                break
            yield from settle()
            st["t"] = round(time.monotonic() - t_step, 2)
            # tracebacks the editor only logged (a thread's work that stopped)
            for entry in R.logbuf:
                if "Traceback (most recent call last)" in entry:
                    last = entry.strip().splitlines()[-1]
                    m = re.match(r"([\w.]+):\s*(.*)", last)
                    if m and classify_exc(m.group(1).split(".")[-1], m.group(2)) == "fault":
                        R.fail("logged-traceback", entry[-3000:])
            if (R.loaded or R.written) and not R.closed:
                try:
                    for msg in check_data(app):
                        R.fail("data-mismatch", msg)
                except Exception:
                    R.fail("harness", "check: " + traceback.format_exc())
            harvest()
            # tool windows the steps opened stay (see install_stubs): at most 6, the oldest closed first
            try:
                tops = [t for t in drv.tops() if t is not app]
                while len(tops) > 6:
                    t = tops.pop(0)
                    R.note("closed-extra-window", t.title())
                    t.destroy()
            except tk.TclError:
                pass
            if len(R.failures) > nfail:
                st["fails"] = [f["kind"] for f in R.failures[nfail:]]
                if args.signature and any(signature(f) == args.signature for f in R.failures[nfail:]):
                    stop.set()
                    save_failure()
                    print("SIGNATURE HIT", flush=True)
                    sys.stdout.flush()
                    os._exit(10)
                if args.stop_on_fail:
                    break
            if n % 100 == 0:
                print("step %d  %.0f s  windows %d  failures %d" % (n, time.time() - t0, len(drv.tops()),
                                                                     len(R.failures)), flush=True)

    gen = body()

    def drive():
        R.hb = time.monotonic()
        try:
            ms = next(gen)
        except StopIteration:
            app.quit()
            return
        except Exception:
            R.fail("harness", "driver: " + traceback.format_exc())
            app.quit()
            return
        try:
            app.after(ms, drive)
        except tk.TclError:
            pass
    app.after(10, drive)
    app.mainloop()
    stop.set()
    sf.close()
    for p_bad in template_intact(run):
        R.fail("harness", "a linked template file changed: %s" % p_bad)
    p = save_failure()
    print("\n%d steps in %.0f s, %d failure(s); record: %s" % (len(steps) - 1, time.time() - t0, len(R.failures), p))
    sigs = {}
    for f in R.failures:
        sigs.setdefault(signature(f), []).append(f["step"])
    for s, at in sigs.items():
        print("  %s  at steps %s" % (s, at[:10]))
    print("asked: %s" % json.dumps(R.asked, sort_keys=True))
    print("replay: %s %s --replay %s" % (sys.executable, os.path.abspath(__file__), p))
    try:
        if not R.closed:
            app.destroy()
    except Exception:
        pass
    sys.stdout.flush()
    if args.signature:
        os._exit(0)
    if not R.failures and not args.keep:
        shutil.rmtree(run, ignore_errors=True)
    sys.stdout.flush()
    os._exit(1 if R.failures else 0)


def signature(f):
    """A failure's kind and where: the last frame inside campaign_editor (or the first words)."""
    text = f.get("text", "")
    frames = re.findall(r'File "[^"]*campaign_editor[\\/](\w+\.py)", line (\d+)', text)
    last = text.strip().splitlines()[-1] if text.strip() else ""
    exc = re.match(r"([\w.]+)(:|$)", last)
    where = "%s:%s" % frames[-1] if frames else ""
    if f["kind"] in ("data-mismatch",):
        return "%s|%s" % (f["kind"], text.split(":")[0])
    if f["kind"] == "hang":
        for block in text.split("\n\n"):
            if "in main\n" in block or "in <module>" in block:          # the window's (main) thread
                # the outermost frame of the editor: the action that holds the loop (stable between runs)
                fr = re.findall(r'campaign_editor[\\/](\w+\.py)", line \d+ in (\w+)', block)
                if fr:
                    return "hang|%s:%s" % fr[-1]
        return "hang"
    return "%s|%s|%s" % (f["kind"], exc.group(1) if exc and frames else "", where or last[:60])


# ----------------------------------------------------------------------------------------------- shrinking
def shrink(args):
    with open(args.shrink, encoding="utf-8") as fh:
        rep = json.load(fh)
    fails = rep["failures"]
    if not fails:
        sys.exit("no failure in %s" % args.shrink)
    sigs = []
    for f in fails:
        s = signature(f)
        if args.which and args.which not in s:
            continue
        if s not in [x[0] for x in sigs]:
            sigs.append((s, f["step"]))
    out = {}
    for sig, at in sigs:
        steps = [s["i"] for s in rep["steps"] if 0 <= s["i"] <= at]
        print("shrinking %s (first at step %d, %d steps)" % (sig, at, len(steps)), flush=True)

        def fails_with(sub):
            cmd = [sys.executable, os.path.abspath(__file__), "--replay", args.shrink, "--only",
                   ",".join(map(str, sub)), "--signature", sig, "--hang", str(args.hang),
                   "--tag", "shrink-%d" % os.getpid()]
            r = subprocess.run(cmd, cwd=OLD, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print("   %d steps -> %s" % (len(sub), "FAILS" if r.returncode == 10 else "passes"), flush=True)
            return r.returncode == 10
        if not fails_with(steps):
            print("   not reproduced by replay")
            out[sig] = {"reproduced": False, "steps": steps}
            continue
        if fails_with([at]):
            steps = [at]
        else:
            n = 2
            while len(steps) >= 2:
                chunk = max(1, len(steps) // n)
                parts = [steps[i:i + chunk] for i in range(0, len(steps), chunk)]
                done = False
                for p in parts:                          # a complement without this part
                    rest = [s for s in steps if s not in p]
                    if rest and fails_with(rest):
                        steps, n, done = rest, max(n - 1, 2), True
                        break
                if not done:
                    if n >= len(steps):
                        break
                    n = min(len(steps), n * 2)
        out[sig] = {"reproduced": True, "steps": steps,
                    "detail": [s for s in rep["steps"] if s["i"] in steps]}
        print("   minimal: %s" % steps, flush=True)
    p = os.path.splitext(args.shrink)[0] + (".%s" % re.sub(r"\W+", "_", args.which) if args.which else "") + \
        ".shrunk.json"
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, default=str)
    print("written %s" % p)


if __name__ == "__main__":
    main()
