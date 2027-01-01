# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The buildings panel: every building chain the faction may build, with the
game's picture of the chosen level, for one settlement at a time."""

import tkinter as tk
from tkinter import ttk

from .buildings import SETTLEMENT_LEVELS, available, core_level_for, core_settlement, ranks_ok

PICTURE = (78, 62)                    # half the game's 156 x 124 building pictures
NONE = "-"


class BuildingsEditor(ttk.Frame):
    def __init__(self, master, pictures):
        super().__init__(master)
        self.pics = pictures
        self.rows = []
        self.on_change = None
        top = ttk.Frame(self, padding=(0, 0, 0, 4))
        top.pack(fill="x")
        self.title = ttk.Label(top, text="Pick a town on the left", font=("", 10, "bold"))
        self.title.pack(side="left")
        self.v_all = tk.BooleanVar(value=False)
        # on a line of its own under the town's row: beside the name it was cut in a narrow window
        under = ttk.Frame(self)
        ttk.Checkbutton(under, text="show levels too big for the settlement", variable=self.v_all,
                        command=self.redraw).pack(side="left")
        self.b_keep = ttk.Button(top, text="Keep the town's own", command=self.reset)
        self.b_keep.pack(side="right")
        from .gui_util import first
        first(self.b_keep)
        # Medieval II: a city or a castle (shown only where the game has castles)
        self.kind_box = ttk.Frame(top)
        ttk.Label(self.kind_box, text="Settlement is a").pack(side="left")
        self.v_kind = tk.StringVar(value="city")
        self.cb_kind = ttk.Combobox(self.kind_box, textvariable=self.v_kind, values=("city", "castle"),
                                    state="readonly", width=9)
        self.cb_kind.pack(side="left", padx=4)
        self.cb_kind.bind("<<ComboboxSelected>>", lambda e: self.on_kind and self.on_kind(self.v_kind.get()))
        self.kind = None
        self.on_kind = None
        under.pack(fill="x")
        self.info = ttk.Label(self, text="", anchor="w", foreground="#444")
        self.info.pack(fill="x")

        canvas = tk.Canvas(self, highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        self.inner = ttk.Frame(canvas)
        self.inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        self._win = canvas.create_window((0, 0), window=self.inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        from .gui_util import scroll_y, wheel
        wheel(canvas, scroll_y(canvas))
        self.canvas = canvas
        self._rows, self._cols, self._cell = [], 0, 300
        canvas.bind("<Configure>", self._resized, add="+")
        self.bpics = None
        self.roster = {}                  # {(chain, level): give?} from the Roster tab
        # nothing picked yet: the buttons and the check box above work on an empty editor (a click before a town
        # was picked raised AttributeError 'own' / 'buildings' - a report from 0.25.0)
        self.buildings, self.own, self.current, self.edited = None, [], {}, False
        self.region = self.town_level = self.culture = self.faction = self.template = None

    def _resized(self, e):
        if getattr(self, "buildings", None) is not None:
            self._regrid(e.width)

    def load(self, region, town_level, buildings, own, picked, culture, faction, template, bpics, on_change,
             kind=None, on_kind=None):
        """buildings: [Building]; own: the town's buildings now [(chain, level)];
        picked: the hand-set list or None; on_change(list or None); kind: Medieval II 'city' / 'castle' (None
        in Rome) - the chains offer only that kind's levels; on_kind(kind) when it is switched."""
        self.kind, self.on_kind = kind, on_kind
        if kind:
            self.v_kind.set(kind)
            self.kind_box.pack(side="right", padx=12, after=self.b_keep)
        else:
            self.kind_box.pack_forget()
        self.region, self.town_level = region, town_level
        self.buildings, self.own = buildings, list(own)
        self.culture, self.faction, self.template, self.bpics = culture, faction, template, bpics
        self.on_change = on_change
        self.current = dict(picked if picked is not None else own)
        self.edited = picked is not None
        self.set_level(town_level)

    def set_level(self, level):
        """The settlement level the chains offer their levels for: the one picked or
        grown in the window, not only the one in the file."""
        self.town_level = level
        self.title.configure(text="%s - a %s%s" % (self.region, level, " castle" if self.kind == "castle" else ""))
        self.redraw()

    def core_for(self, level):
        """(chain, level) of the governor's building that fits a settlement level:
        the biggest level of the core chain (the one the town has, else the first
        the faction may build) that the settlement allows; or None."""
        cores = [(b, lv) for b, lv in self.chains() if b.name.lower().startswith("core") and lv]
        if not cores:
            return None
        b, levels = next(((b, lv) for b, lv in cores if b.name in self.current), cores[0])
        lv = core_level_for(b, level)          # the game wants exactly this one (none in a village)
        return (b.name, lv.name if lv else None)

    def chains(self):
        """(building, [levels this faction may build]) for every chain it may build,
        plus chains the town already has. A level its towns can never grow big enough for is left out (the user,
        'if it can never reach them, why draw them') - one the town has stays; how many were left out
        is said under the title."""
        from .buildings import out_of_reach, top_settlement
        top = top_settlement(self.buildings, self.faction, self.culture, self.template, castle=self.kind == "castle")
        out, self.hidden = [], 0
        for b in self.buildings or ():
            # a level given or taken on the Roster tab counts as the faction's list will be
            lv = [l for l in b.levels if self.roster.get((b.name, l.name),
                                                         available(l, self.faction, self.culture, self.template))
                  and (self.kind is None or l.kind in (None, self.kind))]     # a castle offers castle levels
            far = [l for l in lv if out_of_reach(l, top) and self.current.get(b.name) != l.name]
            self.hidden += len(far)
            lv = [l for l in lv if l not in far]
            if lv or b.name in self.current:
                out.append((b, lv))
        self.top = top
        return out

    def redraw(self):
        if getattr(self, "_drawing", False):
            return                      # a resize while drawing: this draw already fits the new width
        self._drawing = True
        try:
            self._redraw()
        finally:
            self._drawing = False

    def _redraw(self):
        for w in self.inner.winfo_children():
            w.destroy()
        rows = [self._row(b, levels) for b, levels in self.chains()]
        if self.hidden_note():
            self.info.configure(text=self.hidden_note())
        self.update_idletasks()
        self._cell = max((r.winfo_reqwidth() for r in rows), default=300) + 8
        self._rows, self._cols = rows, 0
        self._regrid(self.canvas.winfo_width())
        # the width the canvas really gets is known once the window is laid out (a town window's first draw saw a
        # narrower one and kept 2 columns in a wide window): laid out again then, and on every resize
        self.after_idle(lambda: self.canvas.winfo_exists() and self._regrid(self.canvas.winfo_width()))
        self._summary()

    def _regrid(self, width):
        """The chains in as many columns as the width holds - only moved, never built again."""
        rows = [r for r in getattr(self, "_rows", []) if r.winfo_exists()]
        if width > 1:                                       # the chains fill the width: no empty strip at the right
            self.canvas.itemconfigure(self._win, width=width)
        cols = max(1, (width - 4) // getattr(self, "_cell", 300)) if width > 1 else 1
        if not rows or cols == self._cols:
            return
        for c in range(max(cols, self._cols)):
            self.inner.columnconfigure(c, weight=1 if c < cols else 0, uniform="chain" if c < cols else "")
        self._cols = cols
        for i, r in enumerate(rows):
            r.grid(row=i // cols, column=i % cols, sticky="nwe", padx=4, pady=3)

    def _row(self, b, levels):
        f = ttk.Frame(self.inner, relief="groove", padding=3)
        now = self.current.get(b.name)
        # the governor's chain shows every level: picking a bigger one grows the settlement
        core = b.name.lower().startswith("core")
        shown = [l for l in levels if core or self.v_all.get() or ranks_ok(l, self.town_level) or l.name == now]
        names = [NONE] + [l.name for l in shown]
        if now and now not in names:
            names.append(now)
        shown_path = self.bpics.find(self.culture, now) if now else None
        img = self.pics.get(shown_path, PICTURE) if now else None
        missing = bool(now) and img is None
        if img is None:                   # an empty slot the picture's size (a Label's width is in characters otherwise)
            if not hasattr(self, "_blank"):
                self._blank = tk.PhotoImage(width=PICTURE[0], height=PICTURE[1])
            img = self._blank
        pic = tk.Label(f, image=img, relief="sunken" if img is getattr(self, "_blank", None) else "flat")
        pic.image = img
        if not missing and img is not getattr(self, "_blank", None):
            from .gui_picview import zoomable       # a click: the picture big in a window of its own
            zoomable(pic, shown_path)
        pic.grid(row=0, column=0, rowspan=2)
        ttk.Label(f, text=b.name, font=("", 9, "bold")).grid(row=0, column=1, sticky="w", padx=4)
        v = tk.StringVar(value=now or NONE)
        cb = ttk.Combobox(f, textvariable=v, values=names, state="readonly", width=22)
        cb.grid(row=1, column=1, sticky="we", padx=4)
        f.columnconfigure(1, weight=1)                      # a wider column gives the level's box the room
        cb.bind("<<ComboboxSelected>>", lambda e: self.pick(b.name, v.get()))
        lv = b.level(now) if now else None
        need = ("the governor's building of a %s" % core_settlement(b, lv.name)) if lv and core else \
            ("needs a %s" % lv.settlement_min if lv else "")
        tip = ("%s: %s, cost %d, %d turn(s), %s%s" % (b.name, lv.name, lv.cost, lv.turns, need,
               ("; also " + lv.conditional()) if lv.conditional() else "")) if lv else b.name
        if missing:
            tip += "\nno picture for the %s culture (ui/%s/buildings) (nor in the cultures descr_ui_buildings.txt sends it to)" % (
                self.culture, self.culture)
        for w in (f, pic, cb):
            w.bind("<Enter>", lambda e, t=tip: self.info.configure(text=t))
        return f

    def hidden_note(self):
        """The words for the levels left out (chains), or ''."""
        if not getattr(self, "hidden", 0):
            return ""
        return "%d building level(s) not shown: %s's towns never grow past a %s, too small for them" % (
            self.hidden, self.faction or self.culture, (getattr(self, "top", None) or "").replace("_", " "))

    def _summary(self):
        if not self.edited:
            note = self.hidden_note()
            self.info.configure(text="the town keeps its own buildings (%d) - change any to set them by hand%s"
                                % (len(self.own), ("; " + note) if note else ""))

    def fit_down(self, level):
        """Every picked building too big for a settlement of this level drops to the
        biggest level of its chain that fits (or goes). [(chain, old, new or None)]."""
        done = []
        levels = dict((b.name, lv) for b, lv in self.chains())
        for chain, name in list(self.current.items()):
            if chain.lower().startswith("core"):
                continue
            b = next((x for x in self.buildings if x.name == chain), None)
            lv = b.level(name) if b else None
            if lv is None or ranks_ok(lv, level):
                continue
            fit = [l for l in levels.get(chain, []) if ranks_ok(l, level)]
            if fit:
                self.current[chain] = fit[-1].name
                done.append((chain, name, fit[-1].name))
            else:
                del self.current[chain]
                done.append((chain, name, None))
        if done:
            self.edited = True
            self.last_pick = None
            self.on_change(sorted(self.current.items(), key=lambda x: self._order(x[0])))
        return done

    def pick(self, chain, level):
        self.last_pick = (chain, level)
        if level == NONE:
            self.current.pop(chain, None)
        else:
            from .buildings import other_temple
            old = other_temple(self.current, chain)
            if old:                                  # one temple per town (the games' rule): the new one replaces it
                self.current.pop(old, None)
            self.current[chain] = level
            if old:
                self.after_idle(lambda: self.info.configure(text="%s replaces %s - a town holds one temple only "
                                                                  "(as in the game)" % (chain, old)))
        self.edited = True
        self.on_change(sorted(self.current.items(), key=lambda x: self._order(x[0])))
        self.redraw()

    def _order(self, chain):
        return next((i for i, b in enumerate(self.buildings) if b.name == chain), 999)

    def reset(self):
        if self.buildings is None:
            return                      # no town picked yet
        self.current = dict(self.own)
        self.edited = False
        if self.on_change:
            self.on_change(None)
        self.redraw()


__all__ = ["BuildingsEditor", "SETTLEMENT_LEVELS"]
