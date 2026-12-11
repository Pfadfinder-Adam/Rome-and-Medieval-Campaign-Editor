# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""The Art tab: every picture of the faction (for a new one: the template's, under
the names they get), each with what it needs and Replace...; and, as an optional part
that opens and closes (closed and off by default: the original stays), a new
campaign-select map drawn from the faction's towns in a colour you pick."""

import os
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

from .gui_util import ask
from .gui_util import ShortHint
from . import factionart as FA
from . import theme

# The campaign-select map part is put away for now (the user): the code stays for a later release;
# True shows it again. While False the originals stay and nothing is drawn (gui.App.select_map_opts).
MAP_PART = False


class ArtEditor(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=4)
        self.app = app
        self._photos = []
        from . import settings
        head = ttk.Frame(self)
        if MAP_PART:
            head.pack(fill="x")
        self.v_open = tk.BooleanVar(value=MAP_PART and bool(settings.get("art_map_open")))
        self.b_open = ttk.Checkbutton(head, variable=self.v_open, command=self.toggle, style="Toolbutton")
        self.b_open.pack(side="left")
        self.lbl_state = ttk.Label(head, text="", foreground="#555")
        self.lbl_state.pack(side="left", padx=8)
        top = ttk.LabelFrame(self, text="Campaign-select map (the faction's land lit, as on the start screen)",
                             padding=6)
        self.top = top
        # the map as big as half the window allows (1x to 2x), its controls to the right
        self.map_pic = tk.Label(top, relief="sunken", width=48, height=15)
        self.map_pic.grid(row=0, column=0, rowspan=4, sticky="nw")
        self.v_draw = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="Draw a new one from the faction's towns",
                        variable=self.v_draw, command=self.changed).grid(row=0, column=1, sticky="w", padx=10)
        ttk.Label(top, foreground="#555", justify="left", wraplength=420, text=(
            "It replaces the faction's map_<faction>.tga, and the maps of the factions whose land changes "
            "follow. Off (the default): every map stays the original.")).grid(row=1, column=1, sticky="w", padx=10)
        self.b_colour = ttk.Button(top, text="Colour of its land...", command=self.pick_colour, width=22)
        self.b_colour.grid(row=2, column=1, sticky="w", padx=10, pady=4)
        self.lbl_map = ttk.Label(top, text="", foreground="#555", justify="left", wraplength=420)
        self.lbl_map.grid(row=3, column=1, sticky="nw", padx=10)
        top.columnconfigure(1, weight=1)
        self._map_im, self._map_scale = None, 0
        top.bind("<Configure>", lambda e: self._fit_map(), add="+")
        self.bind("<Configure>", lambda e: self._fit_map(), add="+")        # the tab's height counts too
        # the faction's figures on the campaign map (who is shown by which model, their textures, 3D) are on the
        # Models tab (gui_models) - here only the pictures
        self.pics_note = ttk.Label(self, text="Every picture of the faction. Replace... takes a PNG, JPG, TGA or DDS and makes it the "
                             "size and format the game's own has (a DDS stays a DDS); Preview, then Apply writes it (with a backup).",
                  foreground="#555", justify="left")
        self.pics_note.pack(fill="x", anchor="w", pady=(8, 2))
        self.pics_note.bind("<Configure>", lambda e: self.pics_note.configure(wraplength=max(120, e.width - 4)),
                            add="+")
        from .gui_util import tip
        btns = ttk.Frame(self)
        btns.pack(anchor="w", pady=(0, 4))
        tip(ttk.Button(btns, text="Faction emblem - one picture everywhere...", command=self.emblem_window),
            "The faction's emblem is shown in many places and sizes: the campaign-menu buttons (normal, mouse over, "
            "selected, greyed out), the loading screen, the faction screen, the faction logo and small logo in the "
            "game's panels. Pick one picture: every one of them is made from it in its own size; the button states "
            "the way the mod's own are made (brighter, the glow, grey).").pack(side="left", padx=(0, 6))
        tip(ttk.Button(btns, text="Recolour all its pictures...", command=lambda: self.app.recolour_window()),
            "Unit cards, battle textures, symbols, banners, captain cards: moved from the colours they carry now "
            "(a template's, for a cloned faction) to the faction's own - light and shade kept, faces and metal "
            "untouched. Before / after shown; written with a backup.").pack(side="left")
        tip(ttk.Button(btns, text="Banner...", command=self.banner_window),
            "The faction's battle banners made new from a white banner: the cloth dyed in a pattern of your "
            "colours (plain, stripes, a cross, quarters...), a symbol on it if you like, or your own drawing on the "
            "saved template. Rome: the game's blank white banners; Medieval II: a white template taken from the "
            "mod's own banner pictures, seen in 3D. Written on Apply with a backup.").pack(side="left", padx=(6, 0))
        # the pictures sorted into tabs (the user: 'everything sorted, nothing mixed'), each a grid of
        # cards flowing into as many columns as the width takes; the tab last looked at opens again
        self.sub = ttk.Notebook(self)
        self.sub.pack(fill="both", expand=True)
        self.grids = {}
        for key, title in FA.ART_GROUPS:
            self.grids[key] = CardGrid(self.sub, self.CELL)
            self.sub.add(self.grids[key], text="  %s  " % title)
        from . import settings
        last = settings.get("art_tab", "icons")
        keys = [k for k, _ in FA.ART_GROUPS]
        self.sub.select(keys.index(last) if last in keys else 0)
        self.sub.bind("<<NotebookTabChanged>>", lambda e: settings.put("art_tab", keys[self.sub.index("current")]),
                      add="+")
        self.toggle(save=False)

    def toggle(self, save=True):
        """Open or close the campaign-select map part; closed, the pictures take the whole tab."""
        from . import settings
        on = self.v_open.get()
        self.b_open.configure(text=("\u25be" if on else "\u25b8") + "  Campaign-select map - optional: draw a new one")
        if on:
            self.top.pack(fill="x", before=self.pics_note)
            self.draw_map()
        else:
            self.top.pack_forget()
        self._state_text()
        if save and MAP_PART:
            settings.put("art_map_open", on)

    def _state_text(self):
        on = bool(self.app.sel_map.get("on"))
        self.lbl_state.configure(text="a new one is drawn on Apply" if on else "off - the original map stays",
                                 foreground="#1c6b1c" if on else "#555")

    CELL = 400                  # a picture card's width in the grid

    # ---- what the window keeps: app.art_replace {rel: src}, app.sel_map {colour, off} ----
    def _names(self):
        """(faction the pictures belong to now, the name they will have)."""
        a = self.app
        if a.editing():
            f = a.v["template"].get().strip()
            return f, f
        return a.v["template"].get().strip(), (a.v["name"].get().strip().lower() or None)

    def _thumb(self, parent, path, box=(72, 72), crop=None, slot=None, grow=False):
        try:
            from PIL import ImageTk                  # (no Pillow, no picture: '(none)', the card still there)
            from .recolour import read_picture       # .tga, .dds, Medieval II's .texture
            im = read_picture(path).convert("RGBA")
            if slot:                                     # the select map as the screen shows it, in its box
                im = FA.in_game_look(FA.fit_slot(im, slot), slot)
            if crop:                                     # a symbol on a shared sheet
                x, y, w, h = crop
                im = im.crop((x, y, x + w, y + h))
            if grow and im.width and im.height:      # the leader's face: the game stretches it to its box
                k = min(box[0] / im.width, box[1] / im.height)
                if k > 1:
                    from PIL import Image
                    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
            im.thumbnail(box)
            ph = ImageTk.PhotoImage(im)
        except Exception:
            return ttk.Label(parent, text="(none)", width=10, relief="sunken")
        self._photos.append(ph)
        lbl = tk.Label(parent, image=ph, relief="sunken")
        lbl.photo = ph                               # kept while the label lives (the faction tab's cards too)
        from .gui_picview import zoomable           # a click: the picture big in a window of its own
        return zoomable(lbl, path, crop=crop)

    def load_start(self):
        """The campaign-select screen's own pictures - the map with the faction's land lit, the leader's face - on
        the faction tab beside the description, as the game shows them there (app.start_pics); the Art list leaves
        them out. Replace... there waits for Apply like every picture."""
        host = getattr(self.app, "start_pics", None)
        if host is None:
            return
        face = getattr(self.app, "start_face", None)
        for w in host.winfo_children() + (face.winfo_children() if face is not None else []):
            w.destroy()
        a = self.app
        src_faction, new = self._names() if a.mod else (None, None)
        if not src_faction:
            ttk.Label(host, foreground="#666", wraplength=300, justify="left", text=(
                "The faction's campaign-select map and leader's face show here once it is picked.")).pack(anchor="w")
            return
        kinds = set()
        row = ttk.Frame(host)                  # the map and the leader's face side by side, as the screen shows them
        row.pack(anchor="w", fill="x")         # (the user: 'the leader's portrait beside the map')
        # a faction brought from another mod shows ITS pictures there, never the frame's (a tester: the
        # leader's face was still the template's); the frame's copies its mod has none of are emptied on Apply
        from .factionbring import select_screen_source
        look_mod, look_camp, src_faction, frame_face = select_screen_source(
            a.mod, a.v_campaign.get(), src_faction, None if a.editing() else getattr(a, "bring", None))
        for p in FA.start_pictures(look_mod, look_camp, src_faction):
            kind = FA.start_kind(p)
            kinds.add(kind)
            leader = kind == FA.START_KINDS[1]
            own = None if leader else [("Draw from the map", lambda t=FA.picture_target(p, src_faction, new or
                                                                                       src_faction), s=p["size"]:
                                        self.draw_start_map(t, s))]
            face_host = getattr(a, "start_face", None) or row
            self.tile(face_host if leader else row, p, src_faction, new, leader, own).pack(
                side="left", anchor="nw", padx=(0, 8))
        missing = []
        if FA.START_KINDS[0] not in kinds:
            missing.append("no campaign-select map of its own in this campaign (map_%s.tga)" % src_faction)
        if FA.START_KINDS[1] not in kinds:
            # no leader_pic of its own: the screen shows its faction leader's portrait (all three games) - shown the
            # same way as a picture of its own: the face, its title, a right click (or the arrow) replaces it
            got = None if frame_face else FA.leader_portrait(look_mod, look_camp, src_faction)
            box = ttk.Frame(getattr(a, "start_face", None) or row)
            box.pack(side="left", anchor="nw", padx=(0, 8))
            # a picture of its own for the screen (the user: 'Replace - any picture'; Medieval II had no
            # button): leader_pic_<faction>.tga in the campaign folder, which every game's select screen reads first
            target = os.path.relpath(os.path.join(a.mod.campaign_dir(a.v_campaign.get()), "leader_pic_%s.tga" % (
                new or src_faction)), a.mod.data).replace("\\", "/")
            waiting = a.art_replace.get(target)
            src = FA.art_source(waiting) if waiting else (got[0] if got else None)
            if src:
                pic = self._thumb(box, src, box=(120, 168), grow=True)
                try:
                    pic.configure(relief="flat", borderwidth=0)
                except tk.TclError:
                    pass
            else:
                pic = ttk.Label(box, width=16, anchor="center", relief="groove", padding=(0, 60), text=(
                    "left empty on Apply" if frame_face else "no faction leader\non the map"),
                    foreground="#666", justify="center")
            pic.pack(anchor="w")
            menu = tk.Menu(box, tearoff=0)
            menu.add_command(label="Replace...", command=lambda t=target: self.replace(
                t, FA.leader_pic_size(a.mod, a.v_campaign.get()), "Leader's face"))
            if waiting:
                menu.add_command(label="Keep the Current One", command=lambda t=target: self.unreplace(t))

            def popup(e, m=menu):
                m.tk_popup(e.x_root, e.y_root)
            pic.bind("<Button-3>", popup, add="+")
            from .gui_util import hint as _hint
            line = ttk.Frame(box)
            line.pack(anchor="w", pady=(3, 0))
            ttk.Label(line, text="Leader's face", foreground="#666").pack(side="left")
            _hint(line, ((got[1] + ". ") if got else "") + "No picture of its own (%s): the faction-select screen "
                  "shows its faction leader's portrait - change that in Characters, or Replace... gives the screen "
                  "a picture of its own.\nRight click: Replace..." % target, width=420).pack(side="left")
            more = ttk.Label(line, text="\u25be", cursor="hand2", foreground="#2050c0")
            more.pack(side="left")
            more.bind("<Button-1>", popup)
            if waiting:
                ttk.Label(box, text="new: %s (waits for Apply)" % os.path.basename(
                    waiting if isinstance(waiting, str) else waiting.get("src", "")), foreground="#b05a00",
                    wraplength=180).pack(anchor="w")
        from .gui_util import flow
        flow(row, top=True)        # the face under the map when the form is narrow (its Replace... was past the edge)
        for m in missing:
            ttk.Label(host, text=m, foreground="#666", wraplength=330, justify="left").pack(anchor="w")
        if FA.START_KINDS[0] not in kinds:
            rel = os.path.relpath(FA.map_name(a.mod.campaign_dir(a.v_campaign.get()), new or src_faction),
                                  a.mod.data).replace("\\", "/")
            ttk.Button(host, text="Draw one from the map", command=lambda: self.draw_start_map(rel, None)).pack(
                anchor="w", pady=(4, 0))

    def tile(self, parent, p, src_faction, new, leader, own=None):
        """One picture of the faction-select screen on the faction's Main page, as the game shows it: the map at the
        screen's own size in its box, the leader's face beside the description. Only the picture and a short title -
        a click shows it big, a right click (or the title's menu) replaces it, draws it from the map, saves a copy or
        puts back what it was; what waits for Apply is said under it."""
        a = self.app
        target = FA.picture_target(p, src_faction, new or src_faction)
        pick = a.art_replace.get(target)
        pending = FA.art_source(pick) if pick else None
        slot = FA.select_slot(a.mod) if a.mod and FA.is_select_map(target) else None
        box = (120, 168) if leader else (slot or (384, 274))
        frm = ttk.Frame(parent)
        pic = self._thumb(frm, pending or p["path"], box=box, crop=None if pending else p.get("crop"), slot=slot,
                          grow=leader)
        try:
            pic.configure(relief="flat", borderwidth=0)
        except tk.TclError:
            pass
        pic.pack(anchor="w")
        menu = tk.Menu(frm, tearoff=0)
        link = p.get("link") if target != p["rel"] else None
        if not p.get("locked") or (p.get("extra") and (not new or new == src_faction)):
            menu.add_command(label="Replace...", command=lambda: self.replace(target, p["size"], p["label"], link))
        for text, cmd in own or ():
            menu.add_command(label=text, command=cmd)
        now = a.mod.find(target) if not target.startswith("symbol:") else p.get("path")
        if now and os.path.isfile(now):
            from .gui_util import save_copy
            menu.add_command(label="Save a Copy...", command=lambda: save_copy(self, now, p["label"]))
        if pick:
            menu.add_command(label="Keep the Current One", command=lambda: self.unreplace(target))
        else:
            orig = FA.original_picture(a.mod, target) if os.path.exists(os.path.join(a.mod.data, target)) else None
            if orig and not _same(orig, os.path.join(a.mod.data, target)):
                menu.add_command(label="Back to the Original", command=lambda: self.revert(target, orig, link))

        def popup(e):
            menu.tk_popup(e.x_root, e.y_root)
        for w in (pic, frm):
            w.bind("<Button-3>", popup, add="+")
        line = ttk.Frame(frm)
        line.pack(anchor="w", pady=(3, 0))
        ttk.Label(line, text="Leader's face" if leader else "Faction map, as large as in the game",
                  foreground="#666").pack(side="left")
        need = self._need(p["size"], target)
        if slot:
            need = ("the screen's box: %d x %d (the mod's menu layout); the game shows the picture at its own size "
                    "in the box's middle - a bigger one is fitted in whole with black bars on Replace, nothing cut"
                    % slot)
        from .gui_util import hint
        hint(line, "%s\n%s\nRight click: Replace..., Save a Copy..., Back to the Original." % (
            target, need), width=480).pack(side="left")
        more = ttk.Label(line, text="\u25be", cursor="hand2", foreground="#2050c0")
        more.pack(side="left")
        more.bind("<Button-1>", popup)
        if pick:
            ttk.Label(frm, foreground="#b05a00", wraplength=box[0] + 60, justify="left", text="new: %s (waits for "
                      "Apply)" % ("the original, as it was" if isinstance(pick, dict) and pick.get("exact") else
                                  os.path.basename(pending))).pack(anchor="w")
        return frm

    def _map_button(self, p, src_faction, new):
        """'Draw from the map' on the faction screen's units picture too: Stainless Steel and the mods made on it
        show the faction's map there (menu/symbols/fe_faction_units - a tester, Discord: the drawn campaign-select
        map did not show in his SS mod)."""
        if "fe_faction_units" not in p["rel"].replace("\\", "/").lower():
            return None
        t = FA.picture_target(p, src_faction, new or src_faction)
        return [("Draw from the map", lambda t=t, s=p["size"]: self.draw_start_map(t, s))]

    def draw_start_map(self, target, size):
        """'Draw from the map' (the user): the faction-select map made from the campaign map itself -
        relief and rivers, no signs - the faction's land one solid patch in its primary colour (factionart.
        map_drawing); kept like a replaced picture (Preview, Apply)."""
        a = self.app
        src_faction, new = self._names()
        camp = a.v_campaign.get()
        regions = list(a.chosen) if getattr(a, "chosen", None) else []
        if not regions and a.strat and a.strat.faction(src_faction):
            regions = [st.region for st in a.strat.faction(src_faction).settlements]
        colour = a.colours.get("primary") or self._template_primary() or (200, 200, 200)
        outline = a.colours.get("secondary") or self._template_primary("secondary_colour")   # the line round its land
        from . import log
        folder = os.path.join(log.home(), "drawn")
        stem = "map" if os.path.basename(target).lower().startswith("map_") else \
            os.path.basename(os.path.dirname(target)) or "map"
        path = os.path.join(folder, "%s_%s.png" % (stem, new or src_faction))
        mod = a.mod

        def work(report):                   # the drawing takes seconds on a big map: off the window's thread
            report("the map seen from above")
            im = FA.map_drawing(mod, camp, regions, tuple(colour), tuple(size[:2]) if size else None, outline)
            if im is not None:
                os.makedirs(folder, exist_ok=True)
                im.save(path)
            return im is not None

        def done(made, error):
            if a.mod is not mod:
                return                      # another mod loaded meanwhile: the drawing is not its
            if error is not None:
                a.status.set("")
                messagebox.showerror("Draw from the map", "Could not draw it: %s" % error, parent=self)
                return
            if not made:
                a.status.set("")
                messagebox.showerror("Draw from the map", "Drawing needs Pillow (the exe has it).", parent=self)
                return
            a.remember()
            a.art_replace[target] = path
            a.status.set("%s drawn from the map: %d region(s) in its colour - Preview, then Apply (Keep the current "
                         "one takes it back)." % (os.path.basename(target), len(regions)))
            self.load()
        a.run_long("Drawing %s from the map" % os.path.basename(target), work, done)

    def load(self):
        a = self.app
        self.load_start()
        for g in self.grids.values():
            g.clear()
        self._photos = []
        if getattr(a, "models_editor", None) is not None and a.tab_name() == "Models":
            a.models_editor.load()                       # a picture replaced there: its cards anew
        if not a.mod:
            return
        src_faction, new = self._names()
        if not src_faction:
            for g in self.grids.values():
                g.say("Pick the %s on the Faction tab first." % ("faction" if a.editing() else "template"))
            self.draw_map()
            return
        groups = {k: [] for k in self.grids}
        for p in FA.faction_pictures(a.mod, a.v_campaign.get(), src_faction):
            k = FA.art_group(p)
            if not FA.is_start_picture(p) and k in groups:          # the figures' textures: on the Models tab
                groups[k].append(p)
        keys = [k for k, _ in FA.ART_GROUPS]
        for k, title in FA.ART_GROUPS:
            g = self.grids[k]
            self.sub.tab(keys.index(k), text="  %s (%d)  " % (title, len(groups[k])))
            if not groups[k]:
                g.say("No %s named after %s were found.%s" % (title.lower(), src_faction, (
                    " The campaign-select map is on the faction tab, beside the description." if k == "maps" else "")))
                continue
            g.fill([self.card(g.inner, p, src_faction, new, buttons=self._map_button(p, src_faction, new))
                    for p in groups[k]])
        self.draw_map()

    def card(self, parent, p, src_faction, new, box=(72, 72), wrap=None, short=False, buttons=None, slim=False,
             bare=False):
        """One picture's card: its picture (the one picked to replace it, if any), what it is, where the game shows
        it, what it needs, and Replace... / Save a copy... / Keep the current one / Back to the original. short:
        the file's name without its folders (a narrow card); buttons: [(text, command)] of its own first (3D);
        slim: only its title and 'in the game: ...' in sight, the file, what it needs and where it is named on a '?'
        beside the title (the Models tab - the user); bare: slim, and where the game shows it on the '?' too (a place
        whose own title already says where: the campaign-select pictures)."""
        slim = slim or bare
        a = self.app
        wrap = wrap or self.CELL - 110
        target = FA.picture_target(p, src_faction, new or src_faction)
        row = ttk.Frame(parent, padding=3, relief="groove")
        pick = a.art_replace.get(target)
        pending = FA.art_source(pick) if pick else None
        slot = FA.select_slot(a.mod) if a.mod and FA.is_select_map(target) else None
        self._thumb(row, pending or p["path"], box=box, crop=None if pending else p.get("crop"), slot=slot).grid(
            row=0, column=0, rowspan=4, sticky="n")
        title = ttk.Label(row, text=p["label"], font=("", 9, "bold"), wraplength=wrap)
        if slim:
            head = ttk.Frame(row)
            head.grid(row=0, column=1, sticky="w", padx=6)
            title = ttk.Label(head, text=p["label"], font=("", 9, "bold"), wraplength=wrap - 30)
            title.pack(side="left")
        else:
            title.grid(row=0, column=1, sticky="w", padx=6)
        if p.get("where") and not bare:
            ttk.Label(row, text="in the game: " + p["where"], wraplength=wrap, justify="left").grid(
                row=1, column=1, sticky="w", padx=6)
        note = p.get("note") or ""
        if p.get("symbol") and new and new != src_faction:
            note = note.split(" - ")[0]              # the template's sheet; the new faction's own is below
        need = self._need(p["size"], target)
        if slot:
            need = ("the screen's box: %d x %d (the mod's menu layout); the game shows the picture at its own size "
                    "in the box's middle - a bigger one is fitted in whole with black bars on Replace, nothing cut"
                    % slot)
        text = "%s\n%s" % (note if p.get("symbol") else os.path.basename(target) if short else target, need)
        if p.get("symbol") and new and new != src_faction:
            text += "\n%s gets a copy of its own (%s's until you replace it)" % (new, src_faction)
        if note and not p.get("symbol"):
            text += "\n" + note
        if p.get("link"):
            text += "\nnamed in %s (%s)" % (os.path.basename(a.mod.file(p["link"][0]) or ""), p["link"][1])
            if target != p["rel"]:
                text += "\n" + ("shared with %s - Replace gives %s a copy of its own under this name" % (
                    ", ".join(p["shared"]), new or src_faction) if p.get("shared") else
                    "%s's own copy, made from %s" % (new, p["rel"]))
        waiting = "new: %s (not written yet)" % (
            "the original, as it was" if isinstance(pick, dict) and pick.get("exact") else
            os.path.basename(pending)) if pick else ""
        if slim:
            from .gui_util import hint
            hint(head, ("in the game: %s\n" % p["where"] if bare and p.get("where") else "") + text,
                 width=480).pack(side="left")
            if waiting:                                  # what waits for Apply stays in sight
                ttk.Label(row, foreground="#b05a00", justify="left", wraplength=wrap, text=waiting).grid(
                    row=2, column=1, sticky="w", padx=6)
        else:
            ttk.Label(row, foreground="#555", justify="left", wraplength=wrap, text=text + (
                "\n" + waiting if waiting else "")).grid(row=2, column=1, sticky="w", padx=6)
        bar = ttk.Frame(row)
        bar.grid(row=3, column=1, sticky="w", padx=6)
        for text, cmd in buttons or ():
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=(0, 4))
        link = p.get("link") if target != p["rel"] else None
        if p.get("locked"):
            # shared with other factions: Replace gives this faction a copy of its own (Edit faction - a new
            # faction's lines are not written yet); Save a copy always (a tester: no buttons on some)
            if p.get("extra") and (not new or new == src_faction):
                ttk.Button(bar, text="Replace (its own copy)...", command=lambda t=target, s=p["size"],
                           l=p["label"], x=p["extra"]: self.replace(t, s, l, extra=[x["kind"], x["ref"]])).pack(
                    side="left")
            if p.get("switch"):
                # the mod reads the binary sheets (a tester's SSHIP): one press lets each faction have logos of its own
                ttk.Button(bar, text="Own logos for this mod...", command=self.use_xml).pack(side="left", padx=(0, 4))
            if p["path"] and os.path.isfile(p["path"]):
                from .gui_util import save_copy
                ttk.Button(bar, text="Save a copy...", command=lambda n=p["path"], l=p["label"]:
                           save_copy(self, n, l)).pack(side="left", padx=4)
            if pick:
                ttk.Button(bar, text="Keep the current one", command=lambda t=target: self.unreplace(t)).pack(
                    side="left", padx=4)
            return row
        ttk.Button(bar, text="Replace...", command=lambda t=target, s=p["size"], l=p["label"], k=link:
                   self.replace(t, s, l, k)).pack(side="left")
        if p.get("switch"):
            # a logo on the binary sheets: Replace paints into its place; this gives it a page of its own instead
            ttk.Button(bar, text="Own logos for this mod...", command=self.use_xml).pack(side="left", padx=4)
        # the mod's, else the game's (a symbol: the page it sits on)
        now = a.mod.find(target) if not target.startswith("symbol:") else p.get("path")
        if not pick and now and os.path.isfile(now):
            from .gui_util import save_copy
            ttk.Button(bar, text="Save a copy...", command=lambda n=now, l=p["label"]: save_copy(self, n, l)).pack(
                side="left", padx=4)
        if pick:
            ttk.Button(bar, text="Keep the current one", command=lambda t=target: self.unreplace(t)).pack(
                side="left", padx=4)
        else:
            orig = FA.original_picture(a.mod, target) if os.path.exists(os.path.join(a.mod.data, target)) \
                else None
            if orig and not _same(orig, os.path.join(a.mod.data, target)):
                ttk.Button(bar, text="Back to the original", command=lambda t=target, o=orig, k=link:
                           self.revert(t, o, k)).pack(side="left", padx=4)
        return row

    def use_xml(self):
        """'sprite_format xml' written into the mod's own descr_caps_ex.txt after a yes (a backup first): the engine
        reads the .sd.xml sheets then, and each faction's logos can be its own (symbols.use_xml)."""
        from . import log, symbols as SY
        from .plan import Plan
        a = self.app
        eng = SY.ENGINE[SY.rome(a.mod)]
        if not ask("Own logos for this mod", (
                "This mod has no 'sprite_format xml' line, so %s reads the old binary sprite sheets (ui/*.sd): a new "
                "faction cannot have a logo of its own there and shows another faction's.\n\n"
                "The editor writes 'sprite_format  xml' into the mod's own descr_caps_ex.txt now (a backup first; "
                "Undo this write puts it back). %s then reads the .sd.xml sheets beside them, and Replace on the logo "
                "cards gives each faction its own picture.\n\n"
                "Look the game's panels over once afterwards: every sprite of the interface comes from the .sd.xml "
                "sheets then - if the mod's .sd.xml are older than its .sd, a picture may be off; Undo this write "
                "brings the old way back.") % (eng, eng),
                yes="Switch it", no="Not now", parent=self):
            return
        plan = Plan(a.mod, "sprites", "sprite_format", {})
        SY.use_xml(plan)
        try:
            bdir = plan.apply()
        except Exception as e:
            messagebox.showerror("Own logos for this mod", "Not written: %s" % e, parent=self)
            return
        log.write("sprite_format xml written (backup %s)\n%s" % (bdir, plan.report()))
        a.status.set("The mod reads the .sd.xml sprite sheets now - Replace on the logo cards gives the faction its "
                     "own; Undo this write puts it back.")
        self.load()

    @staticmethod
    def _need(size, target):
        if not size:
            return "as the file it replaces"
        if target.startswith("symbol:") and isinstance(size[2], str):
            return "needs %d x %d (kept in the sheet's DDS %s)" % size
        if target.lower().endswith(".texture"):
            return "needs %d x %d, Medieval II texture (DDS %s inside)" % size
        if target.lower().endswith(".dds"):
            return "needs %d x %d, DDS %s (with its mipmaps)" % size
        return "needs %d x %d, %d-bit TGA" % size

    def replace(self, target, size, label, link=None, extra=None):
        src = filedialog.askopenfilename(title=label, filetypes=[
            ("Pictures", "*.tga *.png *.jpg *.jpeg *.bmp *.dds"), ("All files", "*.*")])
        if not src:
            return
        try:
            from PIL import Image
            with Image.open(src) as im:
                got = im.size
        except Exception as e:
            # a .zip picked in the box: said in plain words
            why = ("it is a .zip archive, not a picture - unpack it first and pick the picture inside"
                   if src.lower().endswith((".zip", ".7z", ".rar")) else str(e))
            messagebox.showerror("Replace", "Cannot read %s: %s" % (os.path.basename(src), why))
            return
        slot = FA.select_slot(self.app.mod) if FA.is_select_map(target) else None
        if FA.is_select_map(target):
            size = None                                  # the game shows it at its own size: nothing resized here
        if size and tuple(got) != tuple(size[:2]):
            if not ask("Replace", "%s is %d x %d; the game's picture is %d x %d.\n\n"
                                                  "Resize it to %d x %d?" % ((os.path.basename(src),) + tuple(got) +
                                                                             tuple(size[:2]) + tuple(size[:2])), yes='Resize it', no='Cancel'):
                return
        self.app.remember()
        self.app.art_replace[target] = {"src": src, "extra": extra} if extra else \
            {"src": src, "link": link} if link else src
        how = ""
        if slot:
            how = (" - bigger than the screen's box (%d x %d): fitted in whole with black bars, nothing cut" % slot
                   if got[0] > slot[0] or got[1] > slot[1] else
                   " - kept %d x %d, the game shows it in the middle of its %d x %d box" % (tuple(got) + tuple(slot)))
        self.app.status.set("%s: %s%s - Preview, then Apply." % (label, os.path.basename(src), how))
        self.load()

    def emblem_window(self):
        """One picture -> every emblem picture of the faction (emblem.py), shown before / after, then put in as
        the Art picks (written on Apply with the rest, a backup first)."""
        from . import emblem as E
        a = self.app
        src_faction, new = self._names()
        if not a.mod or not src_faction:
            messagebox.showinfo("Faction emblem", "Load a mod and pick the faction first.")
            return
        pics = E.emblem_pictures(FA.faction_pictures(a.mod, a.v_campaign.get(), src_faction))
        if not pics:
            messagebox.showinfo("Faction emblem", "No emblem pictures of %s were found." % src_faction)
            return
        src = filedialog.askopenfilename(title="The faction's emblem (best: a square PNG with a clear background)",
                                         filetypes=[("Pictures", "*.png *.tga *.dds *.jpg *.jpeg *.bmp"),
                                                    ("All files", "*.*")])
        if not src:
            return
        try:
            from .recolour import read_picture
            picture = read_picture(src)
        except Exception as e:
            messagebox.showerror("Faction emblem", "Cannot read %s: %s" % (src, e))
            return
        # first fitted by hand (place, size, turn, the shape, the ground, magic wand, paint bucket), then made
        # into every emblem picture (a tester: the emblem needs an editor of its own)
        from . import emblem_edit as EE
        from .gui_emblem import EmblemFitter
        from .recolour import faction_colours
        olds = {p["rel"]: E._old(p) for p in pics}
        cols = faction_colours(a.mod).get(src_faction, (None, None))
        EmblemFitter(self, picture, EE.frame_mask(pics, olds), cols,
                     lambda master, sym: self._emblem_made(master, pics, src, src_faction, new, sym))

    def _banner_settings(self, pics, src_faction):
        """The battle banners' first look: the blank banner nearest the old one's shape, the faction's primary."""
        from . import banners as B
        from . import emblem as E
        from .recolour import faction_colours
        a = self.app
        blanks = B.templates(a.mod)
        if not blanks:
            return blanks, None
        own = next((p for p in pics if E.is_banner(p) and p["link"][1] == "standard_texture"), None)
        fc = faction_colours(a.mod).get(src_faction, (None, None))
        first = a.colours.get("primary") or fc[0] or (200, 200, 200)
        second = a.colours.get("secondary") or fc[1] or (240, 240, 240)
        kind = B.best_template(blanks, E._old(own) if own else None)
        return blanks, {"kind": kind, "colours": [tuple(first[:3]), tuple(second[:3]), (240, 240, 240)],
                        "pattern": "plain", "boxes": None}

    def _emblem_made(self, master, pics, src, src_faction, new, symbol=None, banner=None):
        from . import emblem as E
        from .limits import game_kind
        a = self.app
        # Medieval II: the banner sheet (every banner shape of its units) from the white template of the mod's sheets;
        # shared with other factions while the new faction is not written yet: left as it is (said in its cell)
        m2 = [p for p in pics if E.is_m2_banner(p)]
        waiting = bool(new and new != src_faction)
        kit = self._m2_kit() if m2 and not all(p.get("locked") and waiting for p in m2) else None
        if kit is not None:
            blanks = None
            banner = banner or self._m2_first(src_faction)
            use_pics = [p for p in pics if not (E.is_m2_banner(p) and p.get("locked") and waiting)]
            made = E.build(master, use_pics, symbol, dict(banner, kit=kit))
        else:
            blanks, first = self._banner_settings(pics, src_faction)
            banner = banner or first
            made = E.build(master, pics, symbol, dict(banner, blank=blanks[banner["kind"]]) if banner else None)
        import tempfile
        paths = E.save_all(made, tempfile.mkdtemp(prefix="emblem_"))
        w = tk.Toplevel(self)
        w.title("Faction emblem - %s" % (new or src_faction))
        w.transient(self.winfo_toplevel())
        ShortHint(w, text=(
            "Every place the game shows the emblem, now and after - the flag on the campaign map and the battle "
            "banners carry the symbol alone - the banners made from a white banner dyed in the faction's colours (Rome: the "
            "game's blank routing banner; Medieval II: a white template of the mod's banner sheets, the symbol on "
            "every banner shape). Each picture keeps "
            "its size and format; the button states are made like the mod's own. Nothing is written yet: 'Use it' puts them on the Art tab, "
            "Preview and Apply write them with a backup (Restore gives them back). " + E.game_made(game_kind(a.mod))
        ).strip()).pack(anchor="w", padx=8, pady=6)
        grid = ttk.Frame(w, padding=8)
        grid.pack()
        photos = []
        from PIL import Image, ImageTk
        for k, p in enumerate(pics):
            cell = ttk.Frame(grid, padding=4)
            cell.grid(row=k // 6, column=k % 6, sticky="n")
            for j, im in enumerate((E._old(p), made.get(p["rel"]))):
                if im is None:
                    continue
                x = im.copy()
                if max(x.size) < 48:
                    x = x.resize((x.size[0] * 2, x.size[1] * 2), Image.NEAREST)
                x.thumbnail((96, 96))
                bg = Image.new("RGBA", x.size, (110, 110, 110, 255))
                bg.alpha_composite(x)
                ph = ImageTk.PhotoImage(bg)
                photos.append(ph)
                tk.Label(cell, image=ph).grid(row=0, column=j, padx=1)
            ttk.Label(cell, text=picture_words(p, made), wraplength=200,
                      justify="center", foreground="#444").grid(row=1, column=0, columnspan=2)
            if E.is_banner(p) or E.is_m2_banner(p):
                if p["rel"] not in made:
                    why = ("shared with other factions - Apply the new faction first, then Emblem everywhere "
                           "gives it a banner of its own" if E.is_m2_banner(p) and kit is None and m2 and waiting
                           else "no faction banner pictures to make the white banner from" if E.is_m2_banner(p)
                           else "no blank banner (standard_routing) in the mod")
                    ttk.Label(cell, text=why + " - left as it is",
                              foreground="#a60", wraplength=200).grid(row=2, column=0, columnspan=2)
                else:
                    ttk.Button(cell, text="Banner...", command=lambda: fix()).grid(row=3, column=0, columnspan=2)
        w._photos = photos

        def fix():
            from .gui_banners import BannerWindow

            def done(got):
                w.destroy()
                self._emblem_made(master, pics, src, src_faction, new, symbol, got)
            BannerWindow(w, kit if kit is not None else blanks, symbol or master, banner, done)

        def use():
            a.remember()
            for p in pics:
                if p["rel"] not in paths:
                    continue
                x = p.get("extra")
                if E.is_m2_banner(p) and p.get("locked") and x:      # a shared sheet: the faction's own copy
                    a.art_replace[FA.picture_target(p, src_faction, src_faction)] = {
                        "src": paths[p["rel"]], "extra": [x["kind"], x["ref"]]}
                else:
                    a.art_replace[FA.picture_target(p, src_faction, new or src_faction)] = paths[p["rel"]]
            w.destroy()
            a.status.set("Faction emblem: %d pictures made from %s - Preview, then Apply." % (
                len(paths), os.path.basename(src)))
            self.load()
        bar = ttk.Frame(w, padding=8)
        bar.pack(fill="x")
        ttk.Button(bar, text="Use it (%d pictures)" % len(paths), command=use).pack(side="left")
        ttk.Button(bar, text="Cancel", command=w.destroy).pack(side="right")

    def banner_window(self):
        """The faction's battle banners from a white banner (gui_banners.BannerWindow), both games: Rome's own and
        allies' banners (descr_banners.txt) from the blank routing banners; Medieval II's banner sheet
        (descr_banners_new.xml) from the white template of the mod's sheets - a sheet shared with other factions
        becomes the faction's own copy (Replace (its own copy))."""
        a = self.app
        src_faction, new = self._names()
        if not a.mod or not src_faction:
            messagebox.showinfo("Banner", "Load a mod and pick the faction first.")
            return
        pics = FA.faction_pictures(a.mod, a.v_campaign.get(), src_faction)
        from . import banners_m2 as M
        m2 = [p for p in pics if (p.get("extra") or {}).get("kind") == "banner" and M.faction_sheet(p["path"])]
        if m2:
            return self._banner_m2(m2, src_faction, new)
        from . import emblem as E
        rome = [p for p in pics if E.is_banner(p) and not p.get("locked")]
        if not rome:
            messagebox.showinfo("Banner", "%s has no battle banner pictures of its own in this mod "
                                          "(descr_banners.txt / descr_banners_new.xml)." % src_faction)
            return
        blanks, first = self._banner_settings(rome, src_faction)
        if not blanks:
            messagebox.showinfo("Banner", "The mod has no blank white banner (models/textures/standard_routing*"
                                          ".tga.dds) to make the banners from.")
            return
        from . import banners as B
        from .gui_banners import BannerWindow

        def done(got):
            out = {p["rel"]: B.make(blanks[got.get("kind") or first["kind"]], got, got.get("symbol"),
                                    B.ALLY_STRENGTH if p["link"][1] == "ally_texture" else 1.0) for p in rome}
            self._banners_made(rome, out, src_faction, new)
        BannerWindow(self, blanks, None, first, done, title="Battle banners - %s" % (new or src_faction))

    def _m2_kit(self):
        """Medieval II's white banner template of the mod's sheets (banners_m2.Kit), or None without sheets."""
        from . import banners_m2 as M
        a = self.app
        a.status.set("Making the white banner from the mod's banner pictures...")
        self.update_idletasks()
        sheet = M.sheet_blank(a.mod)
        a.status.set("")
        return M.Kit(sheet, M.meshes(a.mod)) if sheet is not None else None

    def _m2_first(self, src_faction, no_symbol=False):
        """Medieval II's banner settings to start from: the faction's colours, plain."""
        from .recolour import faction_colours
        a = self.app
        fc = faction_colours(a.mod).get(src_faction, (None, None))
        first = a.colours.get("primary") or fc[0] or (200, 200, 200)
        second = a.colours.get("secondary") or fc[1] or (240, 240, 240)
        out = {"colours": [tuple(first[:3]), tuple(second[:3]), (240, 240, 240)], "pattern": "plain"}
        if no_symbol:
            out["no_symbol"] = True
        return out

    def _banner_m2(self, pics, src_faction, new):
        kit = self._m2_kit()
        if kit is None:
            messagebox.showinfo("Banner", "No faction banner pictures (banners/textures/faction_banner_*) were "
                                          "found to make the white banner from.")
            return
        if any(p.get("locked") for p in pics) and new and new != src_faction:
            messagebox.showinfo("Banner", "%s's banner picture is shared with other factions. Apply the new "
                                          "faction first, then Edit faction > Art > Banner... gives it a banner "
                                          "of its own." % src_faction)
            return
        from .gui_banners import BannerWindow

        def done(got):
            im = kit.make(got, got.get("symbol"))
            self._banners_made(pics, {p["rel"]: im for p in pics}, src_faction, new)
        BannerWindow(self, kit, None, self._m2_first(src_faction, no_symbol=True),
                     done, title="Battle banners - %s" % (new or src_faction))

    def _banners_made(self, pics, made, src_faction, new):
        """The made banner pictures put on the Art tab as picks (written on Apply): a shared Medieval II sheet as
        'its own copy' (factionart.share_out), the rest under the faction's name."""
        import tempfile
        from . import emblem as E
        a = self.app
        paths = E.save_all(made, tempfile.mkdtemp(prefix="banner_"))
        a.remember()
        for p in pics:
            if p["rel"] not in paths:
                continue
            x = p.get("extra")
            if p.get("locked") and x:
                a.art_replace[FA.picture_target(p, src_faction, src_faction)] = {
                    "src": paths[p["rel"]], "extra": [x["kind"], x["ref"]]}
            else:
                a.art_replace[FA.picture_target(p, src_faction, new or src_faction)] = paths[p["rel"]]
        a.status.set("Battle banners: %d picture(s) made - Preview, then Apply." % len(paths))
        self.load()

    def revert(self, target, orig, link=None):
        """The picture as it was before the tool first changed it (a pending change, written on Apply)."""
        self.app.remember()
        pick = {"src": orig, "exact": True}
        if link:
            pick["link"] = link
        self.app.art_replace[target] = pick
        self.app.status.set("%s goes back to the original on Apply." % target)
        self.load()

    def unreplace(self, target):
        self.app.remember()
        self.app.art_replace.pop(target, None)
        self.load()

    # ---- the campaign-select map ----
    def colour(self):
        a = self.app
        c = a.sel_map.get("colour")
        if c:
            return tuple(c)
        if not a.colours.get("primary"):             # as its (template's) own map has it
            t = a.v["template"].get().strip()
            fb = a.strat.faction(t) if a.strat and t else None
            got = FA.colour_on_map(a.mod, a.v_campaign.get(), t, [st.region for st in fb.settlements]) if fb else None
            if got:
                return got
        return FA.default_map_colour(a.colours.get("primary") or self._template_primary())

    def _template_primary(self, key="primary_colour"):
        a = self.app
        t = a.v["template"].get().strip()
        try:
            from .edit import read_faction
            return read_faction(a.mod, a.v_campaign.get(), t).get(key) if t else None
        except Exception:
            return None

    def pick_colour(self):
        c = colorchooser.askcolor(color="#%02x%02x%02x" % self.colour(), title="Colour of the faction's land")
        if c and c[0]:
            self.app.remember()
            self.app.sel_map["colour"] = [int(v) for v in c[0]]
            self.draw_map()

    def changed(self):
        a = self.app
        a.remember()
        if self.v_draw.get():
            a.sel_map["on"] = True
        else:
            a.sel_map.pop("on", None)
        self._state_text()
        self.draw_map()

    def draw_map(self):
        a = self.app
        self.v_draw.set(bool(a.sel_map.get("on")))
        self._state_text()
        if not self.v_open.get():
            return                                  # closed: nothing drawn (on Medieval II the first draw takes a while)
        col = self.colour()
        theme.paint(self.b_colour, col)
        if not a.mod:
            return
        mod, camp, chosen = a.mod, a.v_campaign.get(), list(a.chosen)
        self._map_turn = getattr(self, "_map_turn", 0) + 1
        turn = self._map_turn
        finding = ("select_frame", camp) not in mod._cache
        title = ("Finding where the map lies in the campaign-select pictures (once per mod)" if finding
                 else "Drawing the campaign-select map")

        def work(report):                   # the first time for a mod (Medieval II) it takes seconds: off the thread
            return FA.draw_select_map(mod, camp, chosen, col)

        def done(im, error):
            if a.status.get().startswith(title):
                a.status.set("")
            if turn != self._map_turn or a.mod is not mod:
                return                      # drawn again meanwhile (another colour, other towns): the newer one counts
            try:
                self._show_select_map(im, error)
            except tk.TclError:
                pass                        # the tab closed meanwhile
        a.run_long(title, work, done)

    def _show_select_map(self, im, error):
        a = self.app
        if error is not None:
            self.lbl_map.configure(text="cannot draw it: %s" % error)
        if im is None:
            self._map_im = None
            self.map_pic.configure(image="", text="(this campaign has fewer than three\ncampaign-select maps "
                                                   "to learn from)", width=48, height=15)
            return
        self._map_im, self._map_scale = im, 0
        self._fit_map()
        self.lbl_map.configure(text="%d town(s) lit - the faction's towns (given on the Map) (written with the "
                                    "borders as painted on the Map tab).\n%s" % (
            len(a.chosen), "Written on Apply / Create." if self.v_draw.get() else
            "Only a preview: the file stays the original (for a new faction: the template's copy)."))

    def _fit_map(self):
        """The select map shown as big as the tab allows: half its width, 40 % of its height (0.5x to 2x)."""
        im = self._map_im
        if im is None:
            return
        room = max(1, self.top.winfo_width() - 460)
        # and no taller than about 40 % of the tab: the picture list below keeps its room (the map
        # blown up to 2x once squeezed the list to a strip)
        tall = self.winfo_height()
        high = (tall * 0.40 / float(im.height)) if tall > 50 else 1.0
        scale = max(0.5, min(2.0, room / float(im.width), high))
        scale = round(scale * 4) / 4.0                 # steps of a quarter: no redraw per pixel of resize
        if scale == self._map_scale:
            return
        self._map_scale = scale
        from PIL import Image, ImageTk
        big = im if scale == 1 else im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))),
                                              Image.LANCZOS)
        self._map_photo = ImageTk.PhotoImage(big)
        self.map_pic.configure(image=self._map_photo, text="", width=big.width, height=big.height)


class CardGrid(ttk.Frame):
    """Picture cards in as many columns as the width takes, scrolling up and down (no scrollbar: the wheel, a drag)
    - one per Art sub-tab and the Models tab's textures."""

    def __init__(self, master, cell):
        super().__init__(master)
        from .gui_util import ScrollFrame
        self.cell, self.cells, self._cols = cell, [], 0
        self.sf = ScrollFrame(self)
        self.sf.pack(fill="both", expand=True)
        self.inner = self.sf.inner
        self.sf.canvas.bind("<Configure>", lambda e: self.reflow(), add="+")

    def clear(self):
        for w in self.inner.winfo_children():
            w.destroy()
        self.cells, self._cols = [], 0

    def say(self, text):
        ttk.Label(self.inner, text=text, foreground="#555").grid(row=0, column=0, sticky="w", padx=4, pady=4)

    def fill(self, cells):
        self.cells = cells
        self.reflow(force=True)

    def reflow(self, force=False):
        cols = max(1, (self.sf.canvas.winfo_width() - 8) // self.cell)
        if cols == self._cols and not force:
            return
        self._cols = cols
        for c in range(8):
            self.inner.columnconfigure(c, weight=0, minsize=0)
        for c in range(cols):
            self.inner.columnconfigure(c, weight=1, minsize=self.cell - 8)
        for i, w in enumerate(self.cells):
            w.grid(row=i // cols, column=i % cols, sticky="nwe", padx=3, pady=3)
        self.sf.yview_moveto(0) if hasattr(self.sf, "yview_moveto") else None


def _same(a, b):
    """Whether two files hold the same bytes."""
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, "rb") as x, open(b, "rb") as y:
            return x.read() == y.read()
    except OSError:
        return False


def picture_words(p, made=None):
    """A picture's label and size for its card - the made picture's size when the file's own could not be read
    (a report: the emblem window stopped on a picture of no known size)."""
    size = p.get("size") or (made.get(p["rel"]).size if made and made.get(p["rel"]) is not None else None)
    return "%s\n%s" % (p.get("label") or p.get("rel", ""), "%d x %d" % tuple(size[:2]) if size else "size unknown")
