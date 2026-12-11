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
