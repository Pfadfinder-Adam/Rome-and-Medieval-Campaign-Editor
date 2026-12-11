# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""The window's own parts, one set for every page: a section with its title, a faction's colour chip, a list on the
left that hides, a faction's identity band. A page is built from these, never from its own look, so a fix here is a
fix on every page."""
import os
import tkinter as tk
from tkinter import ttk

from . import theme

GAP = 6                 # the one gap between parts
TITLE_FONT = ("", 10, "bold")


class Section(ttk.Frame):
    """A titled part of a page: a bold title, an optional blue '?', a thin line, then .body. Lighter than a box with a
    border; configure(text=...) changes the title like a LabelFrame's."""

    def __init__(self, parent, text="", hint_text=None, **kw):
        super().__init__(parent, **kw)
        head = ttk.Frame(self)
        head.pack(fill="x")
        self.title = ttk.Label(head, text=text, font=TITLE_FONT)
        self.title.pack(side="left")
        if hint_text:
            from .gui_util import hint
            hint(head, hint_text, width=520).pack(side="left")
        tk.Frame(self, height=1, background=theme.palette().get("border", "#b4b4b4")).pack(fill="x", pady=(1, 4))
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True)

    def configure(self, cnf=None, **kw):
        if "text" in kw:
            self.title.configure(text=kw.pop("text"))
        if cnf or kw:
            return super().configure(cnf, **kw)
    config = configure


def hexrgb(rgb):
    return "#%02x%02x%02x" % tuple(rgb)


def chip(master, primary, secondary=None, size=14):
    """A faction's colours as a small square: the primary, the secondary in its lower right corner."""
    im = tk.PhotoImage(master=master, width=size, height=size)
    p = hexrgb(primary) if primary else "#888888"
    s = hexrgb(secondary) if secondary else p
    im.put(p, to=(0, 0, size, size))
    k = size // 2
    im.put(s, to=(k, k, size, size))
    im.put("#202020", to=(0, 0, size, 1))
    im.put("#202020", to=(0, size - 1, size, size))
    im.put("#202020", to=(0, 0, 1, size))
    im.put("#202020", to=(size - 1, 0, size, size))
    return im


def symbol_path(mod, faction, px):
    """The faction's own menu symbol of `px` pixels (menu/symbols/FE_buttons_<px>/symbol<px>_<faction>.tga), the
    mod's first, then the game's; None when it has none."""
    if mod is None:
        return None
    want = "symbol%d_%s.tga" % (px, faction.lower())
    for d in mod.dirs("menu/symbols"):
        if not os.path.isdir(d):
            continue
        for sub in os.listdir(d):
            if sub.lower() != "fe_buttons_%d" % px:
                continue
            folder = os.path.join(d, sub)
            for n in os.listdir(folder):
                if n.lower() == want:
                    return os.path.join(folder, n)
    return None


def picture(master, path, most):
    """A PhotoImage of a picture file fitted into `most` (w, h); None when it cannot be read."""
    try:
        from PIL import Image, ImageTk
        with Image.open(path) as im:
            im = im.convert("RGBA")
            im.thumbnail(most)
            return ImageTk.PhotoImage(im, master=master)
    except Exception:
        return None


class SideList(ttk.Frame):
    """The list on a page's left: a search box over rows of a picture and a name; a click picks a row. The '◀'
    folds it to a thin strip and gives the page the room; '▶' brings it back (every left list can be hidden)."""

    def __init__(self, parent, title, on_pick, width=210):
        super().__init__(parent)
        self.on_pick, self.rows, self.width = on_pick, [], width
        self.open = True
        self.strip = ttk.Frame(self)
        self.b_fold = ttk.Button(self.strip, text="◀", width=2, command=self.toggle)
        self.b_fold.pack(side="top")
        self.strip.pack(side="right", fill="y")
        self.box = ttk.Frame(self, width=width)
        self.box.pack(side="left", fill="both", expand=True)
        ttk.Label(self.box, text=title, font=TITLE_FONT).pack(anchor="w")
        self.v_search = tk.StringVar()
        self.v_search.trace_add("write", lambda *_: self._fill())
        ttk.Entry(self.box, textvariable=self.v_search).pack(fill="x", pady=(2, 4))
        wrap = ttk.Frame(self.box)
        wrap.pack(fill="both", expand=True)
        st = ttk.Style(self)
        st.configure("Side.Treeview", rowheight=26)
        self.tv = ttk.Treeview(wrap, show="tree", style="Side.Treeview", selectmode="browse")
        self.tv.column("#0", width=width - 20)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        self.tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tv.bind("<<TreeviewSelect>>", self._picked)
        self._quiet = False

    def toggle(self):
        self.open = not self.open
        if self.open:
            self.box.pack(side="left", fill="both", expand=True)
            self.b_fold.configure(text="◀")
        else:
            self.box.pack_forget()
            self.b_fold.configure(text="▶")

    def set_rows(self, rows):
        """rows: [(key, text, image or None)]."""
        self.rows = list(rows)
        self._fill()

    def _fill(self):
        want = self.v_search.get().strip().lower()
        keep = self.tv.selection()
        self._quiet = True
        self.tv.delete(*self.tv.get_children())
        for key, text, img in self.rows:
            if want and want not in text.lower() and want not in key.lower():
                continue
            self.tv.insert("", "end", iid=key, text="  " + text, image=img or "")
        for k in keep:
            if self.tv.exists(k):
                self.tv.selection_set(k)
        self._quiet = False

    def select(self, key):
        self._quiet = True
        if key and self.tv.exists(key):
            self.tv.selection_set(key)
            self.tv.see(key)
        else:
            self.tv.selection_remove(*self.tv.selection())
        self.update_idletasks()
        self._quiet = False

    def _picked(self, _e=None):
        if self._quiet:
            return
        sel = self.tv.selection()
        if sel:
            self.on_pick(sel[0])


class IdentityBand(tk.Canvas):
    """A faction's identity across the page's top, in its own colours: its symbol, its name, and one line of what it
    is (culture, capital, towns, money, playable)."""

    HEIGHT = 64

    def __init__(self, parent):
        super().__init__(parent, height=self.HEIGHT, highlightthickness=0, borderwidth=0)
        self.state = None
        self.bind("<Configure>", lambda e: self._draw())
        theme.on_change(self._draw)          # drawn again in the new look (it kept the light one in the dark)

    def show(self, name=None, facts="", primary=None, secondary=None, symbol=None):
        self.state = (name, facts, primary, secondary, symbol)
        self._draw()

    def _draw(self):
        self.delete("all")
        w = max(self.winfo_width(), 200)
        h = self.HEIGHT
        name, facts, primary, secondary, symbol = self.state or (None, "", None, None, None)
        if not name:
            self.create_rectangle(0, 0, w, h, fill=theme.palette().get("bg", "#f0f0f0"), width=0)
            self.create_text(12, h // 2, anchor="w", fill=theme.palette().get("muted", "#555"),
                             text="Pick a faction on the left.", font=("", 11))
            return
        p = hexrgb(primary) if primary else "#606060"
        s = hexrgb(secondary) if secondary else "#ffffff"
        self.create_rectangle(0, 0, w, h, fill=p, width=0)
        self.create_rectangle(0, h - 5, w, h, fill=s, width=0)
        x = 10
        if symbol is not None:
            self.create_oval(x - 2, 6, x + 50, 58, fill="#1a1a1a", outline=s, width=2)
            self.create_image(x + 24, 32, image=symbol)
            self._keep = symbol
            x += 62
        light = sum(primary or (96, 96, 96)) > 450
        ink = "#101010" if light else "#ffffff"
        soft = "#303030" if light else "#e8e8e8"
        self.create_text(x, 22, anchor="w", text=name, fill=ink, font=("", 16, "bold"))
        self.create_text(x, 45, anchor="w", text=facts, fill=soft, font=("", 10))


def fill_height(scroll, texts, least=4):
    """The text boxes of a scrolling page grow into the room left under the page's last row and shrink back to
    `least` lines when the window gets lower: no empty band at the bottom of a high window (density)."""
    import tkinter.font as tkfont
    pending = []

    def fit():
        pending.clear()
        room = scroll.canvas.winfo_height()
        if room <= 1 or not texts:
            return
        line = tkfont.nametofont("TkDefaultFont").metrics("linespace") or 16
        now = int(texts[0].cget("height"))
        free = room - scroll.inner.winfo_reqheight() - 4
        want = max(least, now + free // line)
        if want != now:
            for t in texts:
                t.configure(height=want)

    def soon(_e=None):
        if not pending:
            pending.append(scroll.after_idle(fit))
    scroll.canvas.bind("<Configure>", soon, add="+")
    scroll.inner.bind("<Configure>", soon, add="+")


def centre_on_screen(win):
    """Put a window in the middle of the screen, like every normal program does (also when it is shown again)."""
    try:
        win.update_idletasks()
        ww, wh = max(win.winfo_width(), win.winfo_reqwidth()), max(win.winfo_height(), win.winfo_reqheight())
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        win.wm_geometry("+%d+%d" % (max(0, (sw - ww) // 2), max(0, (sh - wh) // 2 - 20)))
    except tk.TclError:
        pass


class TextWindow:
    """A long text that is written once and then left alone (a faction's description, its icon's tooltip): it lives
    in a window of its own, opened by a button, so it takes no room on the page. .text is the tk.Text itself (read
    and filled like any other); Done keeps what was typed, Cancel / Escape puts back the text as it was."""

    def __init__(self, app, what, about, width=84, height=22):
        self.app, self.what = app, what
        self.win = tk.Toplevel(app)
        self.win.withdraw()
        self.win.title(what)
        self.win.transient(app)
        self.win.protocol("WM_DELETE_WINDOW", self.done)
        self.win.bind("<Escape>", lambda e: self.cancel())
        # its own coloured head and a dark frame: the window stands out from the main window behind it (the user:
        # 'the window blends into the background')
        pal = theme.palette()
        self.win.configure(highlightthickness=2, highlightbackground=pal.get("select", "#3874d8"),
                           highlightcolor=pal.get("select", "#3874d8"))
        band = tk.Frame(self.win, background=pal.get("select", "#3874d8"))
        band.pack(fill="x")
        self.head = tk.Label(band, text=what, font=("", 13, "bold"), background=band["background"],
                             foreground="#ffffff", anchor="w")
        self.head.pack(side="left", padx=(12, 0), pady=10)
        # what the text is for and where it is written: on a '?' beside the title, not read every time (the user)
        self.about = tk.Label(band, text=" ? ", font=("", 11, "bold"), background=band["background"],
                              foreground="#ffffff", cursor="question_arrow")
        self.about.pack(side="left", pady=10)
        from .gui_util import Tip
        Tip(self.about, about, width=520)
        frm = ttk.Frame(self.win, padding=12)
        frm.pack(fill="both", expand=True)
        box = ttk.Frame(frm)
        box.pack(fill="both", expand=True)
        self.text = tk.Text(box, width=width, height=height, wrap="word", font=("", 11), undo=True,
                            padx=8, pady=6)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        bar = ttk.Frame(frm)
        bar.pack(fill="x", pady=(8, 0))
        self.count = ttk.Label(bar, foreground=theme.palette().get("muted", "#555"))
        self.count.pack(side="left")
        ttk.Button(bar, text="Done", command=self.done).pack(side="right")
        ttk.Button(bar, text="Cancel", command=self.cancel).pack(side="right", padx=(0, GAP))
        self.text.bind("<KeyRelease>", lambda e: self._count(), add="+")
        self._before = None

    def _count(self):
        t = self.text.get("1.0", "end-1c")
        self.count.configure(text="%d words, %d characters" % (len(t.split()), len(t)))

    def open(self, title=None):
        if str(self.text.cget("state")) == "disabled":
            return
        if title:
            self.win.title(title)
            self.head.configure(text=title)
        self._before = self.text.get("1.0", "end-1c")
        self._count()
        self.win.deiconify()
        centre_on_screen(self.win)
        self.win.lift()
        self.text.focus_set()

    def done(self):
        self.win.withdraw()

    def cancel(self):
        if self._before is not None and self._before != self.text.get("1.0", "end-1c"):
            self.text.delete("1.0", "end")
            self.text.insert("1.0", self._before)
        self.win.withdraw()


class TextPreview(ttk.Frame):
    """The page's side of a TextWindow: a button that opens it and the text's first lines, read only, so the page
    shows what is written without holding the whole text. A click on the lines opens the window too."""

    def __init__(self, parent, window, button, lines=3, wrap=420, title=None, **kw):
        super().__init__(parent, **kw)
        self.window, self.title_of = window, title
        self.button = ttk.Button(self, text=button, command=self.open)
        self.button.pack(anchor="w")
        self.lines = ttk.Label(self, wraplength=wrap, justify="left", cursor="hand2",
                               foreground=theme.palette().get("muted", "#555"))
        self.lines.pack(anchor="w", fill="x", pady=(3, 0))
        self.lines.bind("<Button-1>", lambda e: self.open())
        self.most = lines * max(40, wrap // 7)
        t = window.text
        t.bind("<<Modified>>", self._changed, add="+")
        self.refresh()

    def open(self):
        self.window.open(self.title_of() if self.title_of else None)

    def _changed(self, _e=None):
        t = self.window.text
        if t.edit_modified():
            t.edit_modified(False)
            self.refresh()

    def refresh(self):
        words = " ".join(self.window.text.get("1.0", "end-1c").split())
        if not words:
            self.lines.configure(text="(empty)")
        else:
            self.lines.configure(text=words if len(words) <= self.most else words[:self.most].rsplit(" ", 1)[0]
                                 + " …")
