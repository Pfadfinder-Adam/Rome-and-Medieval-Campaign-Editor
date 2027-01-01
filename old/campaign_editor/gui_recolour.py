# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The window 'Recolour the faction's pictures': every picture of a faction that carries its colours (unit cards,
battle textures, symbols, banners, captain cards...) moved from the colours they carry now (the template's, for a
cloned faction - guessed, can be changed) to the faction's own colours (descr_sm_factions.txt, can be changed).
Before / after of the picked picture. What is picked waits for Apply changes by itself as a RECIPE (gui_util.AutoKeep;
as Lightroom keeps its edits): the pictures are recoloured only by Preview changes / Apply changes, the window staying
hidden until then (one backup; Undo this write puts them back); Undo / Redo step its picks and touch-ups."""

import os
import tkinter as tk
from tkinter import colorchooser, messagebox, ttk

from . import recolour as R
from . import theme
from .gui_util import Page, AutoKeep, ShortHint, hint

TITLE = "Recolour the faction's pictures"
SIDE = 360
CUSTOM = "(colours picked here)"


def _hex(c):
    return "#%02x%02x%02x" % c if c else "#ffffff"


_OPEN = {}                                     # (faction, picture) -> its one-picture window (one window a thing)


def open_one(app, faction, path, parent=None):
    """The window for ONE picture of the faction (a texture card's Recolour...): the same window, its list only
    that picture. Said in words when the picture is none of the faction's coloured ones."""
    key = (faction, os.path.normcase(os.path.abspath(path)))
    w = _OPEN.get(key)
    if w is not None and w.winfo_exists():
        w.deiconify()
        w.lift()
        return w
    if not R.targets_of(app.mod, app.v_campaign.get(), faction, path):
        messagebox.showinfo(TITLE, "%s is not one of %s's pictures that carry the faction's colours (the faction "
                                   "wears no texture line naming it, or it is no picture of the faction) - nothing "
                                   "to recolour here for %s." % (os.path.basename(path), faction, faction),
                            parent=parent or app)
        return None
    w = _OPEN[key] = RecolourWindow(app, faction, only=path)
    return w


class _Recolour(AutoKeep):
    """The recolour tool itself: a window for one picture (open_one: RecolourWindow), the top row's work for a
    faction's pictures (RecolourPage, a work of the main window - the user)."""
    _ak_fields = ("ticked", "source", "target", "edits")

    def __init__(self, app, faction, only=None, pending=None, to=None):
        super().__init__(app)
        self.app, self.mod, self.faction = app, app.mod, faction
        self.only = only                       # one picture's path: the list holds only it (open_one)
        # a new faction not created yet (#224): faction = its template, whose pictures it gets as copies; the
        # recolour is made on its own copies at the write, after the faction is created (one Apply)
        self.pending, self.pending_to = pending, to
        self.camp = app.v_campaign.get()
        self.title("%s - %s" % (TITLE, faction))
        self.transient(app)
        self.minsize(820, 520)
        # the 'now' and 'after' pictures fit the screen (a tester: 'after' went past the window's edge)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.side = max(180, min(SIDE, (min(sw, 1400) - 620) // 2, sh - 470))
        self.geometry("%dx%d" % (min(sw - 40, 600 + 2 * self.side + 60), min(sh - 80, 720)))
        self.colours = R.faction_colours(self.mod)
        self._cache, self._photos, self._by = {}, [], {}
        self._ak_busy = True
        self._take(faction)
        self._build()
        self.fill()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.ak_start()

    def _take(self, faction):
        """Read the faction's pictures and guess the colours they carry now."""
        self.faction = faction
        self.title("%s - %s" % (TITLE, faction) if not self.only else "Recolour %s - %s" % (
            os.path.basename(self.only), faction))
        def read(mod, camp, only, colours):
            # every picture of the faction read (a minute on Medieval II): beside the window, which keeps answering
            items = R.targets_of(mod, camp, faction, only)
            paths = [it for it in items if it["group"] != "symbols and banners" and not it["skip"]] or \
                [it for it in items if not it["skip"]]
            return items, (R.guess_source(mod, faction, paths, colours) if paths else
                           (colours.get(faction, ((200, 0, 0), None)), faction))
        from .gui_util import run_pumped
        self.items, (self.source, self.source_of) = run_pumped(self, read, self.mod, self.camp, self.only,
                                                               self.colours)
        self.target = list(self.colours.get(faction, ((200, 0, 0), None)))
        if self.pending:
            self.title("%s - %s (made from %s's pictures, written when it is created)" % (
                TITLE, self.pending, faction))
            if self.pending_to and self.pending_to[0]:
                self.target = [tuple(self.pending_to[0]), tuple(self.pending_to[1]) if self.pending_to[1] else None]
        self.source = list(self.source)

    def _targets(self):
        return R.targets_of(self.mod, self.camp, self.faction, self.only)

    def _faction_picked(self):
        """Another faction picked in the window: its pictures and colours, the unwritten changes asked about first."""
        want = self._faction_of.get(self.v_faction.get(), self.v_faction.get())
        if want == self.faction:
            return
        self.ak_close()                                  # what waits for the faction shown stays kept
        self._ak_busy = True
        self._cache, self.edits, self.zoom = {}, {}, {}
        self._take(want)
        self.v_from.set(self.source_of)
        self._paint_swatches()
        self.fill()
        self.ak_start()

    # ---- the window ----
    def _build(self):
        outer = ttk.Frame(self, padding=8)
        outer.pack(fill="both", expand=True)
        ShortHint(outer, text=(
            "Moves the faction's pictures from the colours they carry now to new ones. A part counts as the "
            "faction's colour when it is coloured and its hue is near the 'from' colour; where the same picture "
            "exists for other factions (a unit card, a battle texture), only what differs between them changes - "
            "faces, horses, metal and leather stay. Light and shade are kept. White, grey and black 'from' colours "
            "have no hue and are left as they are. A picture other factions use too is left alone (said in the "
            "list). Only the ticked pictures are written, with a backup; Restore gives them back.")).pack(
            anchor="w", pady=(0, 6))
        bar = ttk.Frame(outer)
        bar.pack(fill="x")
        ttk.Label(bar, text="Faction").pack(side="left")
        shown = self.app.shown_names() if hasattr(self.app, "shown_names") else {}
        self._faction_of = {}
        for tag in sorted(self.colours, key=lambda t: (shown.get(t) or t).lower()):
            self._faction_of["%s (%s)" % (shown[tag], tag) if shown.get(tag) and shown[tag] != tag else tag] = tag
        self._shown_of = lambda tag: next((k for k, v in self._faction_of.items() if v == tag), tag)
        self.v_faction = tk.StringVar(value=self._shown_of(self.faction))
        fcb = ttk.Combobox(bar, textvariable=self.v_faction, values=list(self._faction_of),
                           state="disabled" if self.only or self.pending else "readonly",   # one picture / new
                           width=min(26, max(12, max((len(k) for k in self._faction_of), default=12))))
        fcb.pack(side="left", padx=(4, 14))
        fcb.bind("<<ComboboxSelected>>", lambda e: self._faction_picked())
        # no 'from the colours of' list (the user: 'why - in the end it is the faction's colours'): the
        # colours each picture carries now are found by themselves - its own (a template's copy, a brought unit),
        # else the colours most of the faction's pictures show (guess_source); the swatches only to correct them
        ttk.Label(bar, text="now").pack(side="left")
        self.v_from = tk.StringVar(value=self.source_of)        # the faction the 'now' colours are (no list)
        self.sw_from = [self._swatch(bar, "from", 0), self._swatch(bar, "from", 1)]
        hint(bar, "The colours the pictures carry now - found by themselves for each picture (a copy of a "
                  "template's picture or a unit brought from another mod keeps its own). Click one only if it "
                  "is wrong.").pack(side="left")
        ttk.Label(bar, text="    to").pack(side="left")
        self.sw_to = [self._swatch(bar, "to", 0), self._swatch(bar, "to", 1)]
        hint(bar, "The faction's own primary and secondary colour (descr_sm_factions.txt). Click to pick others; "
                  "with the box beside ticked they become the faction's colours too (the flags on the campaign "
                  "map, the political map, the Faction tab follow).").pack(side="left")
        self.v_set = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="make them the faction's colours", variable=self.v_set).pack(side="left", padx=8)
        panes = ttk.PanedWindow(outer, orient="horizontal")
        panes.pack(fill="both", expand=True, pady=(8, 0))
        left = ttk.Frame(panes)
        self.tree = ttk.Treeview(left, columns=("what", "note"), show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="Recolour it?")
        self.tree.heading("what", text="Picture")
        self.tree.heading("note", text="Note")
        self.tree.column("#0", width=260, stretch=False)
        self.tree.column("what", width=260)
        self.tree.column("note", width=200)
        sb = ttk.Scrollbar(left, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show())
        self.tree.bind("<Button-1>", self._click, add="+")
        self.tree.bind("<space>", lambda e: self._toggle_selected())     # Space ticks / unticks the picked row(s)
        ShortHint(left, foreground="#555", justify="left", wraplength=420, text=(
            "\u2611 = recoloured and written, \u2610 = kept as it is, \u2014 = left alone (why: the Note). Click the "
            "box (or Space) to change one; click a group's box to change the whole group.")).pack(
            side="bottom", anchor="w", before=self.tree)       # under the list, the whole width
        self.tree.tag_configure("skip", foreground=theme.ink("#888", "field"))
        panes.add(left, weight=1)
        right = ttk.Frame(panes, padding=(8, 0, 0, 0))
        from .gui_modbuilder import wrapping           # a long path wraps at the panel's width, never cut
        self.lbl_pic = wrapping(ttk.Label(right, text="", foreground="#333", justify="left"))
        pics = ttk.Frame(right)
        pics.pack(anchor="w", pady=6)
        self.before = tk.Label(pics, relief="sunken")
        self.after_pic = tk.Canvas(pics, width=self.side, height=self.side, highlightthickness=1, highlightbackground="#999",
                               cursor="crosshair")
        ttk.Label(pics, text="now").grid(row=0, column=0)
        ttk.Label(pics, text="after").grid(row=0, column=1)
        self.before.grid(row=1, column=0, padx=4)
        self.after_pic.grid(row=1, column=1, padx=4)
        # touch-ups by hand on the 'after' picture: what the colour test missed (or took wrongly)
        tools = ttk.LabelFrame(right, text="Touch up by hand - paint on the 'after' picture", padding=6)
        tools.pack(anchor="w", fill="x", pady=(4, 0))
        self.v_brush = tk.StringVar(value="p")
        for text, val in (("new primary colour", "p"), ("new secondary colour", "s"), ("keep as it was", "keep")):
            ttk.Radiobutton(tools, text=text, value=val, variable=self.v_brush).pack(side="left", padx=(0, 8))
        row2 = ttk.Frame(right)
        row2.pack(anchor="w", pady=(4, 0))
        # the tool: a brush, or the quick select of every picture editor - a click takes the whole area of like
        # colour (a hood, a shield's field) and paints it at once (the user: 'an auto-pick of the area')
        self.v_tool = tk.StringVar(value="brush")
        ttk.Radiobutton(row2, text="brush", value="brush", variable=self.v_tool).pack(side="left")
        self.v_size = tk.IntVar(value=2)
        ttk.Spinbox(row2, from_=1, to=40, textvariable=self.v_size, width=4).pack(side="left", padx=2)
        ttk.Label(row2, text="px").pack(side="left", padx=(0, 10))
        ttk.Radiobutton(row2, text="area of like colour (a click)", value="area", variable=self.v_tool).pack(
            side="left")
        self.v_tol = tk.IntVar(value=24)
        ttk.Spinbox(row2, from_=0, to=120, textvariable=self.v_tol, width=4).pack(side="left", padx=2)
        ttk.Label(row2, text="alike").pack(side="left")
        row3 = ttk.Frame(right)                     # on a line of its own: beside the buttons it was cut at the edge
        row3.pack(anchor="w", pady=(2, 0))
        ttk.Button(row3, text="Clear my touch-ups", command=self.clear_edits).pack(side="left", padx=(0, 8))
        ttk.Label(row3, text="wheel: zoom, right drag: move", foreground="#666").pack(side="left")
        hint(row3, "Left drag on the 'after' picture paints: 'new primary' / 'new secondary' recolours what you "
                    "paint (a red line the test missed), 'keep as it was' gives the old pixels back (a face or a "
                    "horse it took). The brush size is in the picture's own pixels. 'Area of like colour': a click "
                    "takes the whole patch of the picture's own colour joined to that point (a hood, a shield's "
                    "field) and paints it at once - 'alike' is how far a colour may differ and still belong (bigger "
                    "= a bigger area); click again to add more, 'keep as it was' + a click gives an area back. Mouse "
                    "wheel: zoom. The touch-ups are kept for that picture until Apply changes writes them, or Clear.").pack(
            side="left")
        self.edits, self.zoom = {}, {}
        a = self.after_pic
        a.bind("<ButtonPress-1>", self._paint)
        a.bind("<B1-Motion>", self._paint)
        a.bind("<ButtonRelease-1>", lambda e: self._painted())
        for seq, step in (("<MouseWheel>", None), ("<Button-4>", 1), ("<Button-5>", -1)):
            a.bind(seq, lambda e, st=step: self._wheel(e, st))
        a.bind("<ButtonPress-3>", lambda e: a.scan_mark(e.x, e.y))
        a.bind("<B3-Motion>", lambda e: a.scan_dragto(e.x, e.y, gain=1))
        panes.add(right, weight=1)
        bot = ttk.Frame(outer)
        bot.pack(fill="x", pady=(8, 0))
        ttk.Button(bot, text="Tick all", command=lambda: self._tick_all(True)).pack(side="left")
        ttk.Button(bot, text="Untick all", command=lambda: self._tick_all(False)).pack(side="left", padx=4)
        self.status = ttk.Label(bot, foreground="#555")
        self.status.pack(side="left", padx=8)
        ttk.Button(bot, text="Close", command=self.close).pack(side="right")

    def _swatch(self, parent, side, k):
        b = ttk.Button(parent, width=3, command=lambda: self._pick(side, k))
        b.pack(side="left", padx=2)
        return b

    def _paint_swatches(self):
        for b, c in zip(self.sw_from, self.source):
            theme.paint(b, _hex(c), text="" if c and R.coloured(c) else "-")
        for b, c in zip(self.sw_to, self.target):
            theme.paint(b, _hex(c), text="")

    def _pick(self, side, k):
        cols = self.source if side == "from" else self.target
        got = colorchooser.askcolor(color=_hex(cols[k]), parent=self,
                                    title="%s colour (%s)" % ("Primary" if k == 0 else "Secondary", side))
        if got and got[0]:
            cols[k] = tuple(int(v) for v in got[0])
            if side == "from":
                self.v_from.set(CUSTOM)
            self._changed()

    def _from_of(self):
        """The faction the 'from' colours are ('*' when picked by hand: they count for every picture)."""
        f = self.v_from.get()
        return "*" if f == CUSTOM else f

    def _changed(self):
        self._cache = {}
        self._paint_swatches()
        self.show()
        self.ak_changed()

    # ---- the list ----
    def fill(self):
        self._paint_swatches()
        t = self.tree
        t.delete(*t.get_children(""))
        self.ticked = {}
        groups = {}
        for i, it in enumerate(self.items):
            g = groups.get(it["group"])
            if g is None:
                g = groups[it["group"]] = t.insert("", "end", text=it["group"], open=it["group"] != "unit cards")
            iid = "i%d" % i
            self.ticked[iid] = not it["skip"]
            t.insert(g, "end", iid=iid, text=self._mark(iid), values=(it["label"], it["skip"] or ""),
                     tags=("skip",) if it["skip"] else ())
        for g, gid in groups.items():
            n = sum(1 for it in self.items if it["group"] == g)
            t.item(gid, text="%s (%d)" % (g, n))
            self._group_mark(gid)
        if not self.items:
            self.status.configure(text="no picture of %s carries a faction colour" % self.faction)
        kids = [c for g in t.get_children("") for c in t.get_children(g)]
        if kids:
            t.selection_set(kids[0])

    def _mark(self, iid):
        it = self.items[int(iid[1:])]
        return "\u2014  left alone" if it["skip"] else ("\u2611  recolour" if self.ticked.get(iid) else
                                                        "\u2610  keep as it is")

    def _group_mark(self, gid):
        """A group's own box: ticked when all of its pictures are, empty when none, half (\u25a3) between."""
        kids = [k for k in self.tree.get_children(gid) if k in self.ticked and not self.items[int(k[1:])]["skip"]]
        on = sum(1 for k in kids if self.ticked[k])
        box = "\u2611" if kids and on == len(kids) else ("\u2610" if not on else "\u25a3")
        name = self.tree.item(gid, "text").split("  ", 1)[-1] if self.tree.item(gid, "text")[:1] in "\u2611\u2610\u25a3" \
            else self.tree.item(gid, "text")
        self.tree.item(gid, text="%s  %s" % (box, name))

    def _set(self, iid, on):
        if iid in self.ticked and not self.items[int(iid[1:])]["skip"]:
            self.ticked[iid] = on
            self.tree.item(iid, text=self._mark(iid))
            self.ak_changed()

    def _click(self, e):
        iid = self.tree.identify_row(e.y)
        if self.tree.identify_column(e.x) != "#0" or not iid:
            return
        if iid in self.ticked:
            self._set(iid, not self.ticked[iid])
            self._group_mark(self.tree.parent(iid))
        else:                                              # a group's box: the whole group at once
            kids = [k for k in self.tree.get_children(iid) if k in self.ticked]
            on = not all(self.ticked[k] for k in kids if not self.items[int(k[1:])]["skip"])
            for k in kids:
                self._set(k, on)
            self._group_mark(iid)

    def _toggle_selected(self):
        for iid in self.tree.selection():
            if iid in self.ticked:
                self._set(iid, not self.ticked[iid])
                self._group_mark(self.tree.parent(iid))
        return "break"

    def _tick_all(self, on):
        for iid in self.ticked:
            self._set(iid, on)
        for gid in self.tree.get_children(""):
            self._group_mark(gid)

    # ---- before / after ----
    def _key(self, it):
        return it["path"], it.get("crop")

    def _pair(self, it):
        key = self._key(it)
        if key not in self._cache:
            by = None
            if it.get("crop"):
                x, y, w, h = it["crop"]
                im = R.read_picture(it["path"]).crop((x, y, x + w, y + h))
                src, others = R.item_source(it, self.source, self._from_of()), []
            else:                                  # maybe another faction's texture as the start (nearest colours)
                im, src, others, by = R.start_of(it, self.source, self.target, self._from_of())
            new, share = R.recolour(im, src, self.target, others, edits=self.edits.get(key),
                                    plain=it.get("alike", True))
            self._cache[key] = (im, new, share)
            self._by[key] = by
        return self._cache[key]

    def show(self):
        sel = self.tree.selection()
        if not sel or sel[0] not in self.ticked:
            self._shown = None                     # a group line: no picture to touch up
            return
        it = self.items[int(sel[0][1:])]
        try:
            im, new, share = self._pair(it)
        except Exception as e:
            self.lbl_pic.configure(text="%s - cannot be read (%s)" % (it["rel"], e))
            return
        from PIL import Image, ImageTk
        self._shown = it
        fit = min(self.side / im.size[0], self.side / im.size[1], 6.0)
        k = self.k = fit * self.zoom.get(self._key(it), 1.0)
        size = (max(1, int(im.size[0] * fit)), max(1, int(im.size[1] * fit)))
        big = (max(1, int(im.size[0] * k)), max(1, int(im.size[1] * k)))
        self._photos = [ImageTk.PhotoImage(im.resize(size, Image.NEAREST)),
                        ImageTk.PhotoImage(new.resize(big, Image.NEAREST))]
        self.before.configure(image=self._photos[0])
        a = self.after_pic
        a.delete("all")
        a.create_image(0, 0, image=self._photos[1], anchor="nw")
        a.configure(scrollregion=(0, 0, big[0], big[1]))
        by = self._by.get(self._key(it))
        how = ("made from %s's texture of the model (shown as 'now'): its colours are nearest; %.0f%% of it "
               "recoloured on top" % (by, 100 * share)) if by else "%.0f%% of it is the faction's colour" % (100 * share)
        self.lbl_pic.configure(text="%s\n%s - %s%s" % (
            it["label"], it["rel"], how, ("\nleft as it is: " + it["skip"]) if it["skip"] else ""))

    # ---- touch-ups ----
    def _paint(self, e):
        it = getattr(self, "_shown", None)
        if it is None or it.get("skip"):
            return
        a = self.after_pic
        x, y = a.canvasx(e.x), a.canvasy(e.y)
        if self.v_tool.get() == "area":
            if str(e.type) in ("ButtonPress", "4"):             # one click = one area (a drag adds nothing)
                self._area(it, (x / self.k, y / self.k))
            return
        r = max(1, self.v_size.get()) * self.k / 2.0
        colour = {"p": _hex(self.target[0]), "s": _hex(self.target[1] or (255, 255, 255))}.get(
            self.v_brush.get(), "#ff00ff")
        a.create_oval(x - r, y - r, x + r, y + r, outline=colour, fill=colour, tags="stroke")
        self._stroke = getattr(self, "_stroke", []) + [(x / self.k, y / self.k)]

    def _area(self, it, xy):
        """The quick select: the area of like colour of the picture joined to xy painted with the tool's colour."""
        from PIL import Image
        from .emblem_edit import like_area
        try:
            im = self._pair(it)[0]
        except Exception:
            return
        got = like_area(im, xy, max(0, int(self.v_tol.get() or 0)))
        if not got:
            return
        key = self._key(it)
        ed = self.edits.setdefault(key, {})
        which = self.v_brush.get()
        for name in ("p", "s", "keep"):
            m = ed.get(name) or Image.new("L", im.size, 0)
            px = m.load()
            v = 255 if name == which else 0
            for p in got:
                px[p] = v
            ed[name] = m
        it["edits"] = ed
        self.status.configure(text="%d pixel(s) of like colour taken%s" % (
            len(got), "" if which != "keep" else " back as they were"))
        iid = "i%d" % self.items.index(it)
        if iid in self.ticked and not self.ticked[iid]:
            self.ticked[iid] = True
            self.tree.item(iid, text=self._mark(iid))
        self._cache.pop(key, None)
        self.show()
        self.ak_changed()

    def _painted(self):
        pts = getattr(self, "_stroke", [])
        self._stroke = []
        it = getattr(self, "_shown", None)
        if not pts or it is None:
            return
        from PIL import Image, ImageDraw
        key = self._key(it)
        try:
            im = self._pair(it)[0]                 # read again when the colours changed since it was shown
        except Exception:
            return
        ed = self.edits.setdefault(key, {})
        which = self.v_brush.get()
        from .recolour import dab
        size = self.v_size.get()
        for name in ("p", "s", "keep"):
            m = ed.get(name) or Image.new("L", im.size, 0)
            d = ImageDraw.Draw(m)
            for x, y in pts:
                d.ellipse(dab(x, y, size), fill=255 if name == which else 0)
            ed[name] = m
        it["edits"] = ed
        iid = "i%d" % self.items.index(it)
        if iid in self.ticked and not self.ticked[iid]:
            self.ticked[iid] = True
            self.tree.item(iid, text=self._mark(iid))
        self._cache.pop(key, None)
        self.show()
        self.ak_changed()

    def clear_edits(self):
        it = getattr(self, "_shown", None)
        if it is None:
            return
        self.edits.pop(self._key(it), None)
        it.pop("edits", None)
        self._cache.pop(self._key(it), None)
        self.show()
        self.ak_changed()

    def _wheel(self, e, step):
        it = getattr(self, "_shown", None)
        if it is None:
            return
        up = (step or (1 if e.delta > 0 else -1)) > 0
        key = self._key(it)
        z = self.zoom.get(key, 1.0)
        self.zoom[key] = min(8.0, z * 1.5) if up else max(1.0, z / 1.5)
        self.show()

    # ---- writing ----
    def picked(self):
        return [self.items[int(i[1:])] for i, on in self.ticked.items() if on]

    def _plan(self):
        from .plan import Plan
        items = self.picked()
        if not items:
            raise ValueError("Tick at least one picture.")
        plan = Plan(self.mod, "recolour", "recolour_%s" % self.faction, {})
        try:
            self.status.configure(text="recolouring %d picture(s)..." % len(items))
            self.update_idletasks()
        except tk.TclError:     # a kept part of a page made again since (the mod loaded again): its words only
            pass
        from .gui_util import run_pumped           # the pictures beside the window: it keeps answering
        done = run_pumped(self, R.plan_recolour, plan, items, self.source, self.target, self._from_of())
        now = R.colour_pair(self.colours.get(self.faction, (None, None)))
        if self.v_set.get() and not self.pending and R.colour_pair(self.target) != now:
            # the pictures and the faction's own colour lines move together (our rule: a change pulls along
            # what is tied to it - a tester found the colours unchanged after a recolour)
            from .edit import set_faction_colours
            set_faction_colours(plan, self.faction, tuple(self.target[0]),
                                tuple(self.target[1]) if self.target[1] else None)
        for it, how in done:
            if not isinstance(how, float):
                plan.warn(None, "%s: %s" % (it["rel"], how))
            elif how == 0:
                plan.note(None, "%s: no part in the 'from' colours - unchanged" % it["rel"])
        return plan

    # ---- kept by itself, as a recipe (gui_util.AutoKeep) ----
    def _ak_key(self):
        return "recolour:%s" % (self.pending or self.faction) + (":%s" % os.path.normcase(self.only) if self.only
                                                                 else "")

    def _ak_label(self):
        n = len(self.picked())
        return "%s: %d picture(s) of %s" % (TITLE, n, self.pending or self.faction)

    def _ak_set(self, st):
        import pickle
        for a, v in zip(self._ak_fields, pickle.loads(st)):
            setattr(self, a, v)
        for it in self.items:                          # the touch-ups ride on the pictures too (plan_recolour)
            ed = self.edits.get(self._key(it))
            if ed:
                it["edits"] = ed
            else:
                it.pop("edits", None)
        for iid in self.ticked:
            self.tree.item(iid, text=self._mark(iid))
        for gid in self.tree.get_children(""):
            self._group_mark(gid)
        self._cache = {}
        self._paint_swatches()
        self.show()

    def ak_keep(self):
        """The recipe into Apply changes' list - the pictures are recoloured when Preview / Apply builds it (heavy:
        never at every click); nothing ticked takes it out."""
        self._ak_job = None
        app, key = self.app, self._ak_key()
        if not self.picked():
            app.session_drop(key)
            self._ak_saw(None)
            return
        windows = app.__dict__.setdefault("_ak_windows", {})
        old = windows.get(key)
        try:
            if old is not None and old is not self and old.winfo_exists() and not old.winfo_viewable():
                old.destroy()                          # an older hidden window of the same recipe
        except tk.TclError:
            pass
        if self.pending:
            self._keep_pending()
        else:
            app.session_add(key, self._ak_label(), None, self._ak_after, build=self._plan, quiet=True)
        windows[key] = self
        self._ak_saw(self._ak_last)

    @property
    def _ak_after(self):
        faction, target = self.faction, list(self.target)

        def after(bdir):
            from . import log
            log.write("%s %s (backup %s)" % (TITLE, faction, bdir))
            if not self.winfo_exists():
                return
            if not self.winfo_viewable():                 # closed: it only held the recipe
                self.destroy()
                return
            if self.faction != faction:
                return
            self.mod = self.app.mod
            self._cache, self.edits = {}, {}
            self.colours = R.faction_colours(self.mod)
            from .gui_util import run_pumped
            self.items = run_pumped(self, R.targets_of, self.mod, self.camp, self.faction, self.only)
            self.source = list(target)
            self.v_from.set(self.faction if tuple(target) == tuple(self.colours.get(self.faction, ())) else CUSTOM)
            self._ak_busy = True
            self.fill()
            self.ak_start()
            self.status.configure(text="written (backup %s)" % bdir)
        return after

    def ak_dropped(self):
        self._ak_saw(None)
        if self.winfo_exists() and not self.winfo_viewable():
            self.destroy()
            return
        self._ak_busy = True
        self._cache, self.edits = {}, {}
        for it in self.items:
            it.pop("edits", None)
        self._take(self.faction)
        self.fill()
        self.ak_start()

    def close(self):
        """Closing: what is picked stays waiting for Apply changes - the window only hides then (it holds the
        recipe the write builds)."""
        self.ak_close()
        if self._ak_key() in (self.app.session_parts() if hasattr(self.app, "session_parts") else {}):
            self.withdraw()
        else:
            self.destroy()

    def _keep_pending(self):
        """A new faction not created yet: what is ticked here (the template's pictures) is recoloured on the new
        faction's own copies at the write - built after the faction part has written them (App.session_add
        build=), so one Apply creates the faction and recolours it."""
        items = self.picked()
        if not items:
            messagebox.showinfo(TITLE, "Tick at least one picture.", parent=self)
            return False
        new, template, camp = self.pending, self.faction, self.camp
        # its copy (named after it) - or the same file, where the new faction wears the template's own picture (a
        # battle texture: the recolour makes it a copy of its own then)
        want = {w.lower() for w in set().union(*(R.renamed_rels(it["rel"], template, new) for it in items))}
        n = len(items)
        source, target, frm = list(self.source), list(self.target), self._from_of()
        if any(self.edits.values()):
            self.status.configure(text="the brush touch-ups are not carried over to %s's own copies - touch them up "
                                       "again once it is created" % new)
        app = self.app

        def build():
            from .moddata import ModData
            from .plan import Plan
            mod = ModData(app.mod.data)                 # the files as the faction part left them
            plan = Plan(mod, "recolour", "recolour_%s" % new, {})
            if new not in [n for n, _ in mod.factions()]:
                plan.note(None, "%d picture(s) of %s recoloured once it is created (it is written first)" % (n, new))
                return plan
            # any case: the copies are written under the editor's own folder names (ui/units/<new>/), a game's folder
            # may be spelled UI/Units/ - Windows sees one file (as From zero's recolour compares them)
            got = [it for it in R.targets(mod, camp, new) if R.plain_rel(it["rel"]).replace("\\", "/").lower() in want]
            done = R.plan_recolour(plan, got, source, target, frm)
            for it, how in done:
                if not isinstance(how, float):
                    plan.warn(None, "%s: %s" % (it["rel"], how))
            return plan
        app.session_add("recolour:%s" % new, "%s: %d picture(s) of the new faction %s" % (TITLE, n, new),
                        None, build=build, quiet=True)
        self.status.configure(text="%d picture(s) waiting - Apply changes creates %s and recolours them" % (n, new))
        return True


__all__ = ["RecolourWindow", "open_one"]


class RecolourWindow(_Recolour, tk.Toplevel):
    """One picture's recolour (a texture card's Recolour...) in a window of its own."""


class RecolourPage(_Recolour, Page):
    """The faction's pictures recoloured: the top row's Recolour work."""
    page_heading = True


def make_page(app, want=None):
    """The Recolour work for want = (faction, pending new faction or None, its colours) (App.recolour_wish)."""
    if not app.mod:
        return None
    want = want or app.recolour_wish()
    if isinstance(want, str):
        return want
    faction, pending, to = want
    return RecolourPage(app, faction, pending=pending, to=to)
