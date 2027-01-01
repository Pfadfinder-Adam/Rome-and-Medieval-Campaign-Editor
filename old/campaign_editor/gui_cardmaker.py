# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Make a card... / Make a picture... of View in 3D (a unit's battle model): the view as it stands - turned, zoomed, in
the animation's frame picked - framed as the game's own (cardmaker.py), on the ground picked (see-through as the
game's cards, a colour, or a picture of one's own - kept for next time), seen at its size and bigger, then given to
the unit: it waits for Preview / Apply in the Units editor like an imported picture (a backup first)."""

import os
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

from . import cardmaker as CM
from . import settings

GROUNDS = (("clear", "see-through (as the game's own)"), ("colour", "a colour"), ("picture", "a picture of mine"))


class CardMaker(tk.Toplevel):
    def __init__(self, viewer, info):
        super().__init__(viewer)
        self.viewer, self.info = viewer, info
        what = "description picture" if info else "card"
        self.what = what
        make = viewer.make
        self.title("Make a %s - %s" % (what, make.get("unit", viewer.info.name)))
        self.transient(viewer)
        from .models import game_kind
        self.base_size = CM.picture_size(game_kind(viewer.mod), (make.get("need") or {}).get(info), info)
        # bigger cards / pictures for mods with sharper ones (a Stainless Steel modder's wish): x1 = the mod's own size
        self._scale_key = "picture_scale" if info else "card_scale"
        try:
            self.v_times = tk.IntVar(value=max(1, min(4, int(settings.get(self._scale_key, 1) or 1))))
        except (TypeError, ValueError):
            self.v_times = tk.IntVar(value=1)
        self.size = tuple(d * self.v_times.get() for d in self.base_size)
        self.figure, self.box = None, None
        self.area = None                # my own frame (x, y, w, h on the figure), dragged on the man; None: the preset
        self._fit, self._grab = None, None
        self._photos = []
        # how much of him and the sliders kept for the next unit (a modder: 'so I do not have to change it each
        # time I switch to another unit') - for cards and pictures apart
        self._key = "picture" if info else "card"
        kept = settings.get("card_framing", {}) or {}
        kept = kept.get(self._key, {}) if isinstance(kept, dict) else {}
        part = kept.get("part")
        self.v_part = tk.StringVar(value=part if part in [k for k, _, _ in CM.PARTS] else
                                   (CM.PICTURE_PART if info else CM.CARD_PART))
        self.v_scale = tk.DoubleVar(value=float(kept.get("scale", 100.0)))
        self.v_up = tk.DoubleVar(value=float(kept.get("up", 0.0)))
        self.v_side = tk.DoubleVar(value=float(kept.get("side", 0.0)))
        # the ground kept for cards and pictures apart (a card's 'battle card ground' does not exist for a picture:
        # Make a picture then drew none at all)
        self._ground_key = "picture_ground" if info else "card_ground"
        self.v_ground = tk.StringVar(value=settings.get(self._ground_key, "clear"))
        self.colour = tuple(settings.get("card_colour", [58, 64, 52]))[:3]
        self.ground_pic = None
        # the game's own pieces (the user): its card grounds for a card, Medieval II's frame round a
        # unit's picture - from the faction's culture's interface pages
        fac = viewer.v_fac.get() if hasattr(viewer, "v_fac") else ""
        self.culture = dict(viewer.mod.factions()).get(fac) if fac else None
        self.game_grounds = {"SCROLL_MID": CM.paper(viewer.mod, self.size, self.culture)} if info else {
            key: CM.game_sprite(viewer.mod, key, self.culture) for key, _ in CM.CARD_GROUNDS}
        g = self.v_ground.get()
        if g.startswith("game:") and self.game_grounds.get(g[5:]) is None:      # this game / kind has not that one
            self.v_ground.set(next(("game:" + k for k, v in self.game_grounds.items() if v is not None), "clear"))
        self.frame_pic = CM.game_sprite(viewer.mod, CM.PICTURE_FRAME, self.culture) \
            if info and game_kind(viewer.mod) == "medieval2" else None
        inner = CM.game_sprite(viewer.mod, CM.PICTURE_FRAME + "_INT", self.culture) if self.frame_pic else None
        self.frame_inner = inner.size if inner is not None else None
        self.v_frame = tk.BooleanVar(value=bool(settings.get("picture_frame", False)))

        frm = ttk.Frame(self, padding=10)
        frm.pack(fill="both", expand=True)
        from .gui_util import ShortHint
        ShortHint(frm, text=(
            "The man as the 3D view shows him now. Turn him, zoom, pick an animation and stop it on the frame you like "
            "in the 3D view, then 'Take the 3D view again'. What the lit frame (left) holds becomes the picture: "
            "pick how much of him, or drag him under it and bring him nearer with the wheel, as a photo is cut. The game's own cards are the man alone on a see-through "
            "ground (the game draws the card's frame and ground behind him) - from his head to his thighs, a "
            "horseman with the front of his horse; the description pictures show the whole man. Use it gives it to "
            "the unit: Preview, then Apply writes it into every faction folder the unit's card goes to (a backup "
            "first).")).pack(anchor="w")
        body = ttk.Frame(frm)
        body.pack(fill="both", expand=True, pady=(6, 0))
        self.canvas = tk.Canvas(body, highlightthickness=0, background="#2e3036")
        self.canvas.pack(side="left", fill="both", expand=True)
        side = ttk.Frame(body, padding=(10, 0))
        side.pack(side="left", fill="y")
        size_row = ttk.Frame(side)
        size_row.pack(anchor="w", fill="x")
        ttk.Label(size_row, text=what.capitalize(), font=("", 10, "bold")).pack(side="left")
        self._sizes = ["%d x %d%s" % (self.base_size[0] * k, self.base_size[1] * k,
                                      "  (as the mod's)" if k == 1 else "  (x%d)" % k) for k in (1, 2, 3, 4)]
        self.v_size = tk.StringVar(value=self._sizes[self.v_times.get() - 1])
        box = ttk.Combobox(size_row, textvariable=self.v_size, values=self._sizes, state="readonly", width=20)
        box.pack(side="left", padx=(6, 0))
        box.bind("<<ComboboxSelected>>", lambda e: self._resized())
        from .gui_util import hint
        hint(size_row, "The size the %s is made in. 'As the mod's' is the size of the mod's own %ss (the game's when "
                       "it has none). A bigger one is sharper where the game or the engine draws it big - the game "
                       "fits it into its slot; look at it in the game." % (what, what)).pack(side="left")
        ttk.Button(side, text="Take the 3D view again", command=self.take).pack(anchor="w", pady=(6, 0))
        # what was taken and when: a press always shows that it worked (a tester: 'I press it and see nothing change')
        self.lbl_taken = ttk.Label(side, foreground="#555")
        self.lbl_taken.pack(anchor="w")
        ttk.Label(side, text="How much of him").pack(anchor="w", pady=(8, 0))
        for key, words, _ in CM.PARTS + (("own", "my own (drag the man under the frame)", None),):
            ttk.Radiobutton(side, text=words, value=key, variable=self.v_part, command=self._part_picked).pack(
                anchor="w")
        for label, var, lo, hi in (("Nearer / farther", self.v_scale, 50, 200), ("Up / down", self.v_up, -50, 50),
                                   ("Right / left", self.v_side, -50, 50)):
            ttk.Label(side, text=label).pack(anchor="w", pady=(6, 0))
            ttk.Scale(side, from_=lo, to=hi, variable=var, orient="horizontal", length=200,
                      command=lambda v: self._slid()).pack(anchor="w")
        ttk.Button(side, text="Back to the start", command=self.reset).pack(anchor="w", pady=(4, 0))
        # a painted look over the 3D view (a modder wished for card art that does not look 3D)
        self.v_paint = tk.BooleanVar(value=bool(settings.get("card_painted", False)))
        self._painted = (None, None)                    # (the figure it was made from, the painted figure)
        from .gui_util import tip
        tip(ttk.Checkbutton(side, text="Painted look", variable=self.v_paint, command=self.show),
            "Flat brush areas with the edges kept, a little warmer light, a canvas grain and a thin dark line round the "
            "man - so the card looks painted, not 3D. A filter over the 3D view: it paints nothing new.").pack(
            anchor="w", pady=(8, 0))
        ttk.Label(side, text="Ground").pack(anchor="w", pady=(8, 0))
        grounds = list(GROUNDS) + [("game:" + key, words) for key, words in (
                                   CM.PICTURE_GROUNDS if self.info else CM.CARD_GROUNDS)
                                   if self.game_grounds.get(key) is not None]
        for key, words in grounds:
            row = ttk.Frame(side)
            row.pack(anchor="w", fill="x")
            ttk.Radiobutton(row, text=words, value=key, variable=self.v_ground, command=self.show).pack(side="left")
            if key == "colour":
                ttk.Button(row, text="Colour...", command=self.pick_colour).pack(side="left", padx=4)
            elif key == "picture":
                ttk.Button(row, text="Pick...", command=self.pick_ground).pack(side="left", padx=4)
        self.lbl_ground = ttk.Label(side, foreground="#555")
        self.lbl_ground.pack(anchor="w")
        if self.frame_pic is not None:              # Medieval II's own frame round a unit's picture
            ttk.Checkbutton(side, text="The game's frame round it", variable=self.v_frame,
                            command=self.show).pack(anchor="w", pady=(6, 0))
        bar = ttk.Frame(frm)
        bar.pack(fill="x", pady=(8, 0))
        ttk.Button(bar, text="Use it for %s" % make.get("unit", "the unit"), command=self.use).pack(side="left")
        ttk.Button(bar, text="Save a copy...", command=self.save_copy).pack(side="left", padx=4)
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="right")
        self.canvas.bind("<Configure>", lambda e: self.show())
        # the frame on the man (left): drag inside it to move it, its corner to size it, the wheel too - any part of
        # him (the user: 'let us choose which part becomes the card ourselves - that freedom')
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", lambda e: (setattr(self, "_grab", None), self.show()))
        self.canvas.bind("<MouseWheel>", lambda e: self._wheel(1 if e.delta > 0 else -1))
        self.canvas.bind("<Button-4>", lambda e: self._wheel(1))
        self.canvas.bind("<Button-5>", lambda e: self._wheel(-1))
        self._place_beside(viewer)
        self._load_ground()
        self._follow_id = None
        viewer.__dict__.setdefault("_makers", []).append(self)   # the 3D view turned: this follows it (follow)
        self.bind("<Destroy>", lambda e: self._gone() if e.widget is self else None, add="+")
        self.take()

    def _place_beside(self, viewer):
        """Beside the 3D window, not over it: the man is turned there while this stays open (a tester could not
        reach the 3D view under it, so 'Take the 3D view again' took the same view)."""
        try:
            viewer.update_idletasks()
            x = viewer.winfo_rootx() + viewer.winfo_width() + 8
            y = max(0, viewer.winfo_rooty() - 30)
            w = max(620, min(900, self.winfo_screenwidth() - x - 10))
            if x + w > self.winfo_screenwidth():            # no room on its right: at the screen's right edge
                x = max(0, self.winfo_screenwidth() - w)
            self.geometry("%dx620+%d+%d" % (w, x, y))
        except tk.TclError:
            self.geometry("900x620")

    def _gone(self):
        lst = self.viewer.__dict__.get("_makers", [])
        if self in lst:
            lst.remove(self)

    def follow(self):
        """The 3D view drawn anew (turned, zoomed, another frame): taken again a moment later."""
        if self._follow_id is not None:
            try:
                self.after_cancel(self._follow_id)
            except tk.TclError:
                pass
        self._follow_id = self.after(350, self.take)

    # ---- the figure, the ground ----
    def take(self):
        """The 3D view as it stands, drawn big and cut out."""
        try:
            self.config(cursor="watch")
            self.update_idletasks()
            self.figure, self.box = self.viewer.snapshot()
            import time
            v = self.viewer
            anim = getattr(v, "anim", None)
            self.lbl_taken.configure(text="taken %s: turned %d\u00b0%s" % (
                time.strftime("%H:%M:%S"), round(v.yaw) % 360, (", %s frame %d" % (
                    v.anim_key or "", int(v.frame) + 1)) if anim is not None else ""))
        except Exception as e:
            messagebox.showerror("Make a %s" % self.what, "The 3D view could not be drawn: %s" % e, parent=self)
            self.figure, self.box = None, None
        finally:
            self.config(cursor="")
        self.show()

    def _keep(self):
        """How much of him and the sliders kept for the next unit."""
        kept = settings.get("card_framing", {}) or {}
        kept = dict(kept) if isinstance(kept, dict) else {}
        part = self.v_part.get()
        kept[self._key] = {"part": part if part != "own" else (kept.get(self._key) or {}).get("part"),
                           "scale": round(self.v_scale.get(), 1), "up": round(self.v_up.get(), 1),
                           "side": round(self.v_side.get(), 1)}
        settings.put("card_framing", kept)

    def reset(self):
        self.v_scale.set(100.0)
        self.v_up.set(0.0)
        self.v_side.set(0.0)
        self.area = None
        if self.v_part.get() == "own":
            self.v_part.set(CM.PICTURE_PART if self.info else CM.CARD_PART)
        self._keep()
        self.show()

    # ---- the frame: a preset with its sliders, or my own dragged on the man ----
    def current(self):
        """The frame on the figure now (x, y, w, h), or None."""
        if self.figure is None:
            return None
        if self.v_part.get() == "own" and self.area:
            return self.area
        part = self.v_part.get() if self.v_part.get() != "own" else (CM.PICTURE_PART if self.info else CM.CARD_PART)
        return CM.region(self.figure, self.size, part, self.v_scale.get() / 100.0, self.v_up.get() / 100.0,
                         self.v_side.get() / 100.0, box=self.box if part != "whole" else None)   # the whole man: his spear too

    def _part_picked(self):
        if self.v_part.get() == "own":
            if not self.area:                       # my own starts where the preset stands
                self.v_part.set(CM.PICTURE_PART if self.info else CM.CARD_PART)
                self.area = self.current()
                self.v_part.set("own")
        else:
            self.area = None
        self._keep()
        self.show()

    def _slid(self):
        if self.v_part.get() == "own":              # the sliders work on the presets: back to the last one
            self.v_part.set(CM.PICTURE_PART if self.info else CM.CARD_PART)
            self.area = None
        self._keep()
        self.show()

    def _own(self, area, quick=False):
        self.area = area
        self.v_part.set("own")
        self.show(quick)

    def _press(self, e):
        """A press on the man's side: he follows the mouse under the frame (the frame stays where it is)."""
        a, view = self.current(), self._fit
        if not a or not view or e.x > view[3]:
            return
        self._grab = (e.x, e.y, a)

    def _drag(self, e):
        if not self._grab or not self._fit:
            return
        sx, sy, a = self._grab
        k = self._fit[0]
        self._own((a[0] - (e.x - sx) / k, a[1] - (e.y - sy) / k, a[2], a[3]), quick=True)

    def _wheel(self, step):
        a = self.current()
        if not a:
            return
        f = 1 / 1.1 if step > 0 else 1.1             # the wheel up: nearer (a smaller frame)
        w, h = a[2] * f, a[3] * f
        self._own((a[0] + (a[2] - w) / 2, a[1] + (a[3] - h) / 2, w, h))

    def _load_ground(self):
        path = settings.get("card_picture", "")
        self.ground_pic = None
        if path and os.path.isfile(path):
            try:
                from PIL import Image
                with Image.open(path) as im:
                    self.ground_pic = im.convert("RGBA")
            except Exception:
                self.ground_pic = None
        self.lbl_ground.configure(text=os.path.basename(path) if self.ground_pic is not None else "")

    def pick_colour(self):
        got = colorchooser.askcolor(color="#%02x%02x%02x" % self.colour, parent=self, title="The ground's colour")
        if got and got[0]:
            self.colour = tuple(int(c) for c in got[0])[:3]
            settings.put("card_colour", list(self.colour))
            self.v_ground.set("colour")
            self.show()

    def pick_ground(self):
        path = filedialog.askopenfilename(parent=self, title="A picture for the ground", filetypes=[
            ("Pictures", "*.png *.jpg *.jpeg *.tga *.bmp *.dds"), ("All files", "*.*")])
        if not path:
            return
        settings.put("card_picture", path)
        self._load_ground()
        if self.ground_pic is None:
            messagebox.showerror("Make a %s" % self.what, "Cannot read %s as a picture." % path, parent=self)
            return
        self.v_ground.set("picture")
        self.show()

    def _resized(self):
        """Another size picked: the picture made in it from now on (kept for the next unit)."""
        k = self._sizes.index(self.v_size.get()) + 1 if self.v_size.get() in self._sizes else 1
        self.v_times.set(k)
        settings.put(self._scale_key, k)
        self.size = tuple(d * k for d in self.base_size)
        if self.info and "SCROLL_MID" in self.game_grounds:
            self.game_grounds["SCROLL_MID"] = CM.paper(self.viewer.mod, self.size, self.culture)
        self.show()

    def picture(self):
        """The picture as it will be given (RGBA, the mod's own size), or None."""
        if self.figure is None:
            return None
        fig = self.figure
        settings.put("card_painted", bool(self.v_paint.get()))
        if self.v_paint.get():
            if self._painted[0] is not self.figure:
                self._painted = (self.figure, CM.painted(self.figure))
            fig = self._painted[1]
        pic = CM.cut(fig, self.current(), self.size)
        g = self.v_ground.get()
        settings.put(self._ground_key, g)
        if g == "colour":
            pic = CM.on_ground(pic, self.colour)
        if g == "picture" and self.ground_pic is not None:
            pic = CM.on_ground(pic, self.ground_pic)
        elif g.startswith("game:") and self.game_grounds.get(g[5:]) is not None:
            pic = CM.on_ground(pic, self.game_grounds[g[5:]])
        if self.frame_pic is not None and self.v_frame.get():
            settings.put("picture_frame", True)
            pic = CM.framed(pic, self.frame_pic, self.frame_inner, scale=max(1, pic.width // 128))
        elif self.frame_pic is not None:
            settings.put("picture_frame", False)
        return pic

    # ---- seeing it ----
    def show(self, quick=False):
        """Left: the frame, standing still and lit, the man under it - dragged and zoomed (the wheel) as a photo is
        cut on a phone (the user: 'the frame lit, and we move the unit, not the frame'); right: the
        picture at its size and bigger."""
        from PIL import Image, ImageTk
        c = self.canvas
        c.delete("all")
        self._photos = []
        pic = self.picture()
        if pic is None:
            c.create_text(20, 20, anchor="nw", fill="#ddd", text="nothing drawn in the 3D view")
            return
        W, H = max(50, c.winfo_width()), max(50, c.winfo_height())
        PW, PH = max(60, int(W * 0.42)), max(60, H - 34)
        aspect = self.size[0] / self.size[1]
        fh = PH * 0.82
        fw = fh * aspect
        if fw > PW * 0.86:
            fw = PW * 0.86
            fh = fw / aspect
        fx0, fy0 = 10 + (PW - fw) / 2, 24 + (PH - fh) / 2
        a = self.current()
        k = fw / a[2]                                   # screen pixels a figure pixel
        self._fit = (k, fx0, fy0, 10 + PW)
        seen = CM.cut(self.figure, (a[0] - (fx0 - 10) / k, a[1] - (fy0 - 24) / k, PW / k, PH / k), (PW, PH)) \
            if not quick else self._quick_cut(a, k, fx0, fy0, PW, PH)
        ground = Image.new("RGBA", (PW, PH), (46, 48, 54, 255))
        ground.alpha_composite(seen)
        ph = ImageTk.PhotoImage(ground)
        self._photos.append(ph)
        c.create_image(10, 24, anchor="nw", image=ph)
        x1, y1 = fx0 + fw, fy0 + fh
        for box in ((10, 24, 10 + PW, fy0), (10, y1, 10 + PW, 24 + PH), (10, fy0, fx0, y1), (x1, fy0, 10 + PW, y1)):
            c.create_rectangle(*box, fill="#000000", stipple="gray50", outline="")    # outside the frame: dimmed
        c.create_rectangle(fx0, fy0, x1, y1, outline="#ffd24a", width=2)
        c.create_text(10, 6, anchor="nw", fill="#ddd", text="drag him, wheel: nearer")
        left = PW + 20
        room = min((W - left - pic.width - 40) / pic.width, (H - 34) / pic.height)
        big = max(1, int(room))                         # pixel by pixel, sharp
        if big < 2 and room >= 1.2:                     # a big picture (Rome 160 x 210): as big as the room gives
            big = round(room, 1)
        x = left
        for k, label in [(1, "its size")] + ([(big, ("x %d" if big == int(big) else "x %.1f") % big)]
                                            if big > 1 else []):
            im = pic.resize((int(pic.width * k), int(pic.height * k)),
                            Image.NEAREST if k == int(k) else Image.LANCZOS) if k > 1 else pic
            board = self._board(im.size)
            board.alpha_composite(im)
            ph = ImageTk.PhotoImage(board)
            self._photos.append(ph)
            c.create_image(x, 24, anchor="nw", image=ph)
            c.create_text(x, 6, anchor="nw", fill="#ddd", text=label)
            x += im.width + 20

    def _quick_cut(self, a, k, fx0, fy0, PW, PH):
        """cut() while dragging: the same picture, a quicker resize."""
        from PIL import Image
        rx, ry, rw, rh = a[0] - (fx0 - 10) / k, a[1] - (fy0 - 24) / k, PW / k, PH / k
        left, upper, right, lower = int(rx), int(ry), int(rx + rw), int(ry + rh)
        canvas = Image.new("RGBA", (max(1, right - left), max(1, lower - upper)), (0, 0, 0, 0))
        f = self.figure
        canvas.paste(f.crop((max(0, left), max(0, upper), min(f.width, right), min(f.height, lower))),
                     (max(0, -left), max(0, -upper)))
        return canvas.resize((PW, PH), Image.BILINEAR)

    def _board(self, size):
        """A checkerboard: where the picture is see-through."""
        from PIL import Image
        board = Image.new("RGBA", size, (200, 200, 200, 255))
        dark = Image.new("RGBA", (6, 6), (150, 150, 150, 255))
        for y in range(0, size[1], 6):
            for x in range((y // 6) % 2 * 6, size[0], 12):
                board.paste(dark, (x, y))
        return board

    # ---- giving it ----
    def use(self):
        pic = self.picture()
        if pic is None:
            return
        try:
            self.viewer.make["write"](self.info, pic)
        except Exception as e:
            messagebox.showerror("Make a %s" % self.what, str(e), parent=self)
            return
        self.destroy()

    def save_copy(self):
        pic = self.picture()
        if pic is None:
            return
        out = filedialog.asksaveasfilename(parent=self, title="Save the %s" % self.what, defaultextension=".png",
                                           filetypes=[("PNG", "*.png"), ("TGA", "*.tga")])
        if out:
            try:
                pic.save(out)
            except (OSError, ValueError, KeyError) as e:    # a folder that refuses it, a kind Pillow cannot write
                messagebox.showerror("Make a %s" % self.what, "%s could not be saved: %s" % (out, e), parent=self)
