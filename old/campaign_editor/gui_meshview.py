# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Units' 3D view of a battle model (meshview.py draws it) - Medieval II's .mesh and Rome's .cas: turn it
with the mouse, zoom with the wheel, see it in each faction's texture, one man after another (Medieval II mixes the
model's heads, arms, legs ...), and in any of its skeleton's animations from the game's packs (animations.py):
Play / Pause, a frame at a time."""

import os
import tkinter as tk
from tkinter import ttk

from . import animations as AN
from . import engines as EN
from . import meshview as MV
from . import models as MO

SIZE = (420, 520)
POSE_WORDS = ("T pose (arms out)", "standing (the file's first frame)")
NO_ANIM = "(none)"


def _viewer_key(mod, info, mount=None, title="", make=None):
    """What makes two View in 3D windows the same: the model (its name and files), its mount, the window's kind and
    the unit a card would be made for - pressed again, that window comes forward instead of a copy (the user,
    'a second press opens a second window just the same - duplicates again'); another model opens beside
    it (to compare)."""
    return (getattr(mod, "data", None), title, info.name, tuple(info.meshes),
            mount[1] if mount and len(mount) > 1 else None, (make or {}).get("unit") if isinstance(make, dict) else None)


class ModelViewer(tk.Toplevel):
    _open = {}                                # _viewer_key -> its open window

    def __new__(cls, parent, mod, info, factions=(), mount=None, title="Battle model in 3D", make=None, engine=None,
                upgrades=None):
        w = cls._open.get(_viewer_key(mod, info, mount, title, make))
        try:
            if w is not None and w.winfo_exists():
                w._reused = True
                return w
        except tk.TclError:
            pass
        return tk.Toplevel.__new__(cls)

    def __init__(self, parent, mod, info, factions=(), mount=None, title="Battle model in 3D", make=None, engine=None,
                 upgrades=None):
        """mount: (its ModelInfo, mount type[, chariot]) - the unit's horse, camel ...: shown standing beside the
        rider; a Rome chariot (models.chariot_of, with 'horse_info'): the car, its horses and the crew put together
        as the game sets them. engine: (engines.Engine, the crew's ModelInfo or None) - a Medieval II siege engine
        playing its moves (standing, moving, loading, shooting) with its crew at their places, each man playing his
        moves (engines.py). upgrades: [(words, ModelInfo)] - Medieval II's armour upgrades of the unit, picked in
        the window (each its own model). The same model's window open already: it comes forward (_viewer_key)."""
        if self.__dict__.pop("_reused", False):
            try:
                self.deiconify()
                self.lift()
                self.focus_force()
            except tk.TclError:
                pass
            return
        super().__init__(parent)
        key = _viewer_key(mod, info, mount, title, make)
        ModelViewer._open[key] = self
        self.bind("<Destroy>", lambda e: ModelViewer._open.pop(key, None) if e.widget is self else None, add="+")
        self.mod, self.info, self.mount = mod, info, mount
        self.make = make                # a unit's: make(info picture?, RGBA picture) - the card / picture it gets
        self.mount_mesh = self.horse_mesh = None
        self.chariot = mount[2] if mount and len(mount) > 2 else None
        # an elephant carries its whole crew: one man at each rider_offset place (descr_mount.txt)
        self.crew_places = (MO.rider_offsets(mod, mount[1]) if mount and not self.chariot and
                            MO.mount_classes(mod).get(mount[1].lower()) == "elephant" else [])
        self.title("%s - %s" % (title, info.name))
        self.yaw, self.pitch, self.zoom, self.look = 35.0, 8.0, 1.0, 0
        self._frame, self.pan = None, [0.0, 0.0]   # the view's middle + size kept while it plays; the right drag
        self._drag, self._tex, self._photo, self.mesh = None, {}, None, None
        self.path, self.anim, self.frame, self._play, self._base = None, None, 0, None, {}
        self.anim_key, self._moves = None, {}      # the animation's name ('run'); a mount's moves read once
        self.mount_path = None
        self.engine, self.crew_mesh = self._engine_set(mod, engine), None
        facs = [f for f in info.textures if f] or [""]
        first = next((f for f in factions if f in info.textures), facs[0])
        frm = ttk.Frame(self, padding=8)
        frm.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(frm, width=SIZE[0], height=SIZE[1], highlightthickness=0,
                                background="#2e3036")
        self.canvas.grid(row=0, column=0, rowspan=8, sticky="nsew")
        # the view grows with the window (#308: 'the 3D window never widens'), drawn again once the size settles
        self.view_size = SIZE
        frm.columnconfigure(0, weight=1)
        frm.rowconfigure(7, weight=1)
        self.canvas.bind("<Configure>", self._resized, add="+")
        side = ttk.Frame(frm, padding=(10, 0))
        side.grid(row=0, column=1, sticky="nw")
        ttk.Label(side, text=info.name, font=("", 10, "bold")).pack(anchor="w")
        ttk.Label(side, text="Texture of").pack(anchor="w", pady=(8, 0))
        self.v_fac = tk.StringVar(value=first)
        cb = ttk.Combobox(side, textvariable=self.v_fac, values=facs, state="readonly", width=22)
        cb.pack(anchor="w")
        cb.bind("<<ComboboxSelected>>", lambda e: self.draw())
        self.cb_fac = cb
        # Medieval II: the armour upgrades - each level its own model (armour_ug_models)
        self.upgrades = [(w, i) for w, i in (upgrades or []) if i is not None]
        if len(self.upgrades) > 1:
            ttk.Label(side, text="Armour").pack(anchor="w", pady=(8, 0))
            self.v_armour = tk.StringVar(value=next((w for w, i in self.upgrades if i is info), self.upgrades[0][0]))
            ca = ttk.Combobox(side, textvariable=self.v_armour, values=[w for w, _ in self.upgrades],
                              state="readonly", width=22)
            ca.pack(anchor="w")
            ca.bind("<<ComboboxSelected>>", lambda e: self._armour_picked())
        ttk.Label(side, text="Detail (the game's distances)").pack(anchor="w", pady=(8, 0))
        self.lods = list(info.meshes)
        self.v_lod = tk.StringVar(value=self._lod_name(0))
        cl = ttk.Combobox(side, textvariable=self.v_lod, state="readonly", width=22,
                          values=[self._lod_name(i) for i in range(len(self.lods))])
        cl.pack(anchor="w")
        cl.bind("<<ComboboxSelected>>", lambda e: self.load())
        self.v_pose = tk.StringVar(value=POSE_WORDS[0])
        if any(m.lower().endswith(".cas") for m in self.lods):        # Rome: the T pose, or as the file stands
            ttk.Label(side, text="Pose").pack(anchor="w", pady=(8, 0))
            cp = ttk.Combobox(side, textvariable=self.v_pose, values=POSE_WORDS, state="readonly", width=22)
            cp.pack(anchor="w")
            cp.bind("<<ComboboxSelected>>", lambda e: self.load())
        self._skeletons_shown = list(info.skeletons)
        self._anim_box(side)
        self.v_weapons = tk.BooleanVar(value=True)
        ttk.Checkbutton(side, text="Weapons and shield", variable=self.v_weapons,
                        command=self.reframe).pack(anchor="w", pady=(8, 0))
        self.v_mount = tk.BooleanVar(value=bool(mount))
        self.v_crew = tk.BooleanVar(value=True)
        if self.engine and self.engine["crew"] is not None:
            ttk.Checkbutton(side, text="Its crew (%s)" % self.engine["crew"].name, variable=self.v_crew,
                            command=self.reframe).pack(anchor="w")
        if mount:
            ttk.Checkbutton(side, text=("On its chariot (%s)" if self.chariot else
                                        "On its elephant, the whole crew (%s)" if self.crew_places else "Its mount (%s)")
                            % mount[1], variable=self.v_mount,
                            command=self.reframe).pack(anchor="w")
        self.b_look = ttk.Button(side, text="Another man", command=self.next_look)
        self.b_look.pack(anchor="w", pady=(8, 0))
        # Face and parts, the mount's colour (a modder: 'a face tab to change between the head
        # models; a mount tab to change the colour of the horse'); Front / Back gone - the model turns with the mouse
        # (the user)
        self.picks, self.mount_pick = {}, None
        self.parts_box = ttk.Frame(side)
        self.parts_box.pack(anchor="w", fill="x")
        self.mount_box = ttk.Frame(side)
        self.mount_box.pack(anchor="w", fill="x")
        self._mount_colours()
        if make is not None:             # the unit's own card and description picture from this view
            mk = ttk.Frame(side)
            mk.pack(anchor="w", pady=(8, 0))
            ttk.Button(mk, text="Make a card...", command=lambda: self.make_picture(False)).pack(side="left")
            ttk.Button(mk, text="Make a picture...", command=lambda: self.make_picture(True)).pack(
                side="left", padx=4)
        # short lines, the long words on their '?' (the user: the grey text stretched the window), and
        # only this game's words (a Medieval II model's window spoke of Rome)
        from .gui_util import ShortHint
        self.info_lbl = ShortHint(side)
        self.info_lbl.pack(anchor="w", pady=(10, 0))
        m2 = MO.game_kind(mod) == "medieval2"
        ShortHint(side, text="Drag to turn it, the right button held moves it, the wheel zooms. " + (
            "The model as it stands in the files (arms out). The game gives each man one of the model's heads, "
            "arms, bodies ... - 'Another man' shows the next mix; the weapons and shield take the attachment "
            "texture." if m2 else
            "Pose: the T pose (arms out), or as the file stands - a chariot with its horses and crew, a siege engine "
            "whole. One texture for the man and his weapons.") + (
            " Animation: any of its skeleton's moves from the game's animation packs - Play / Pause, then the "
            "frame line (drag it, or the < > buttons / the arrow keys) to go a frame back or on, like a video. "
            "A rider in an animation sits on his mount and it plays the same move, as in the game (with none he "
            "stands beside it in the T pose)." if self.anims and not self.engine else "") + (
            " A siege engine plays its own moves (standing, moving, loading, shooting - descr_engine_skeleton.txt) "
            "with its crew at their places (the engine's reference points), each man playing his moves for that "
            "state (descr_engines.txt's crew_animations), as the game sets them." if self.engine else "") + (
            " Make a card... / Make a picture...: the unit's own card and description picture from this view - "
            "framed as the game's own, on the ground you pick." if make is not None else "")).pack(
            anchor="w", pady=(6, 0))
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._move)
        self.canvas.bind("<ButtonRelease-1>", lambda e: self.draw())
        # the right button held moves the view (the left turns it round its point) - to pick an angle (the user)
        self.canvas.bind("<ButtonPress-3>", self._press)
        self.canvas.bind("<B3-Motion>", self._pan)
        self.canvas.bind("<ButtonRelease-3>", lambda e: self.draw())
        self.canvas.bind("<MouseWheel>", lambda e: self._wheel(1 if e.delta > 0 else -1))
        self.canvas.bind("<Button-4>", lambda e: self._wheel(1))
        self.canvas.bind("<Button-5>", lambda e: self._wheel(-1))
        self.bind("<Destroy>", lambda e: self._stop() if e.widget is self else None)
        self.load()

    # -- animations ---------------------------------------------------------------------------------------------
    def _anim_box(self, side):
        """Skeleton + Animation pickers, Play / Pause and the frame - when the packs hold the model's skeleton's
        animations; else one grey line saying why there are none (the user: 'the editor sometimes hides
        the animation' - the box went away without a word). Built in its own frame, built again when another armour
        level brings other skeletons (_armour_picked)."""
        if getattr(self, "anim_frame", None) is None:
            self.anim_frame = ttk.Frame(side)
            self.anim_frame.pack(anchor="w", fill="x")
        for w in self.anim_frame.winfo_children():
            w.destroy()
        side = self.anim_frame
        self.anims, why = {}, []                             # skeleton -> [(what, file)]
        if self.engine:                             # a siege engine: its states (engines.STATES), loose .cas files
            mv = self.engine["moves"]
            self.anims[self.engine["eng"].skeleton] = [(words, est) for words, est, _, _ in EN.STATES
                                                       if mv.get(est)]
        for sk in ([] if self.engine else self.info.skeletons):
            try:
                got = AN.of_skeleton(self.mod, sk)
                if not got:
                    why.append(AN.why_none(self.mod, sk))
            except (OSError, ValueError) as e:
                got = []
                why.append("%s: %s" % (sk, e))
            if got and sk not in self.anims:
                self.anims[sk] = got
        self.v_skel = tk.StringVar(value=next(iter(self.anims), ""))
        self.v_anim = tk.StringVar(value=NO_ANIM)
        self.v_frame = tk.IntVar(value=0)
        if not self.anims:
            if self.engine:
                why = ["the engine's moves (descr_engine_skeleton.txt) are not found"]
            if why:                                 # a battle model with skeletons: say why it stands still
                ttk.Label(side, text="Animation").pack(anchor="w", pady=(8, 0))
                ttk.Label(side, text="none - " + "; ".join(dict.fromkeys(why)), foreground="#555",
                          wraplength=230, justify="left").pack(anchor="w")
            return
        ttk.Label(side, text="Animation").pack(anchor="w", pady=(8, 0))
        if len(self.anims) > 1:                     # Rome's spearmen: the spear's skeleton and the sword's
            cs = ttk.Combobox(side, textvariable=self.v_skel, values=list(self.anims), state="readonly", width=22)
            cs.pack(anchor="w")
            cs.bind("<<ComboboxSelected>>", lambda e: self._skel_changed())
        self.cb_anim = ttk.Combobox(side, textvariable=self.v_anim, state="readonly", width=22, height=24)
        self.cb_anim.pack(anchor="w")
        self.cb_anim.bind("<<ComboboxSelected>>", lambda e: self._anim_changed())
        self.lbl_file = ttk.Label(side, foreground="#555")
        self.lbl_file.pack(anchor="w")
        row = ttk.Frame(side)
        row.pack(anchor="w", pady=(4, 0), fill="x")
        self.b_play = ttk.Button(row, text="Play", command=self._toggle, state="disabled")
        self.b_play.pack(side="left")
        self.lbl_frame = ttk.Label(row, foreground="#555")
        self.lbl_frame.pack(side="left", padx=6)
        # the frame line: drag it back and on like a video's (it pauses the play), < > a frame at a time
        line = ttk.Frame(side)
        line.pack(anchor="w")
        self.b_back = ttk.Button(line, text="<", width=2, command=lambda: self._step(-1))
        self.b_back.pack(side="left")
        self.sc_frame = ttk.Scale(line, from_=0, to=1, orient="horizontal", length=190,
                                  command=lambda v: self._seek(int(round(float(v)))))
        self.sc_frame.pack(side="left", padx=2)
        self.b_on = ttk.Button(line, text=">", width=2, command=lambda: self._step(1))
        self.b_on.pack(side="left")
        for w in (self.sc_frame, self.b_back, self.b_on):
            w.state(["disabled"])
        self.bind("<Left>", lambda e: self._step(-1))
        self.bind("<Right>", lambda e: self._step(1))
        self.bind("<space>", lambda e: self._toggle())
        self._skel_changed()

    def _labels(self):
        return [NO_ANIM] + [what for what, _ in self.anims.get(self.v_skel.get(), [])]

    def _skel_changed(self):
        self.cb_anim.configure(values=self._labels())
        self.v_anim.set(NO_ANIM)
        self._anim_changed()

    def reframe(self):
        """The view sized and centred again on what it shows (a mount, the weapons, another animation or detail)."""
        self._frame = None
        self.draw()

    def _anim_changed(self):
        self._stop()
        self._frame = None
        labels = self._labels()
        i = labels.index(self.v_anim.get()) if self.v_anim.get() in labels else 0
        self.anim, self.frame, self.anim_key = None, 0, None
        self.lbl_file.configure(text="")
        if i:
            what, f = self.anims[self.v_skel.get()][i - 1]
            self.anim_key = what
            try:
                self.anim = EN.anim(self.mod, self.engine["moves"][f]) if self.engine else \
                    AN.find(self.mod, f, self._scale(self.v_skel.get()))
            except (OSError, ValueError):
                self.anim = None
            if self.engine:
                f = self.engine["moves"][f]
            self.lbl_file.configure(text=f.replace("\\", "/").rsplit("/", 1)[-1])
        on = self.anim is not None and self.anim.frames > 1
        self.b_play.state(["!disabled"] if on else ["disabled"])
        for w in (self.sc_frame, self.b_back, self.b_on):
            w.state(["!disabled"] if on else ["disabled"])
        self.sc_frame.configure(to=max(1, (self.anim.frames - 1) if self.anim else 1))
        self.sc_frame.set(0)
        self._frame_words()
        self.draw()

    def _frame_words(self):
        self.lbl_frame.configure(text="frame %d of %d (%d a second)" % (int(self.frame) + 1, self.anim.frames, AN.FPS)
                                 if self.anim else "")

    def _seek(self, k):
        if self.anim is None or k == int(self.frame):        # the line set by the play itself
            return
        if self._play is not None:                 # the line dragged while it plays: it stops on that frame
            self._stop()
        self.frame = max(0, min(self.anim.frames - 1, k))
        self._frame_words()
        self.draw()

    def _step(self, d):
        """A frame back or on (the < > buttons, the arrow keys) - paused there."""
        if self.anim is None or self.anim.frames < 2:
            return
        self._stop()
        self.frame = (int(round(self.frame)) + d) % self.anim.frames
        self.sc_frame.set(self.frame)
        self._frame_words()
        self.draw()

    def _toggle(self):
        if self._play is not None:
            self._stop()
            self.draw()
        elif self.anim is not None:
            self.b_play.configure(text="Pause")
            import time
            self._clock = (time.monotonic(), self.frame)
            self._tick()

    def _tick(self):
        """The move at the clock's time: a moment between two frames is drawn between them (meshview.Pose.of
        blends them), so it plays smoothly at the game's speed however quickly the view draws (drawn whole frames
        only, a slow drawing jumped frames - it looked hurried and jerky)."""
        if self.anim is None or not self.winfo_exists():
            self._play = None
            return
        import time
        t0, f0 = self._clock
        self.frame = (f0 + (time.monotonic() - t0) * AN.FPS) % self.anim.frames
        self.sc_frame.set(int(self.frame))
        self._frame_words()
        self.draw(quick="play")                     # the texture's colours per triangle: quick
        self._play = self.after(5, self._tick)

    def _stop(self):
        if self._play is not None:
            try:
                self.after_cancel(self._play)
            except tk.TclError:
                pass
            self._play = None
        if getattr(self, "b_play", None) is not None and self.b_play.winfo_exists():
            self.b_play.configure(text="Play")

    def _posed(self):
        """The man in the animation's frame (None: as loaded); a reason when the animation does not fit. An animal
        (a horse's mesh) with no animation picked stands as in its idle move - its file's own pose has the legs
        stiff and the tail out (the user: 'the horse's legs stand oddly')."""
        if self.mesh is None:
            return None, None
        if self.engine:                                  # a siege engine on its own bones
            return (EN.pose(self.mesh, self.anim, self.engine["base"], self.frame)
                    if self.anim is not None and self.engine["base"] is not None else None), None
        anim, frame = self.anim, self.frame
        if anim is None and MV.is_animal(self.mesh):
            anim, frame = self._idle(self.v_skel.get()), 0
        if anim is None:
            return None, None
        pose = MV.Pose.of(anim, frame)
        if self.path and self.path.lower().endswith(".cas"):
            try:
                return MV.read_posed(self.path, pose), None
            except Exception as e:
                return None, "the animation could not be put on the model: %s" % e
        sk = self.v_skel.get()
        skel = self._skel(sk)
        if skel is None:
            return None, "its skeleton %s could not be read (not in the animation set the game loads, no .cas file of " \
                         "it) - the model stays as it is" % sk
        got = MV.pose_mesh(self.mesh, pose, skel, self._attached(sk, frame))
        return (got, None) if got is not None else (
            None, "the animation has %d bones, its skeleton %d - the model stays as it is" % (len(pose.rotations),
                                                                                              len(skel)))

    def _skel(self, sk):
        """The skeleton of this name as the game has it (animations.skeleton), read once."""
        if sk not in self._base:
            try:
                self._base[sk] = AN.skeleton(self.mod, sk) if sk else None
            except (OSError, ValueError):
                self._base[sk] = None
        return self._base[sk]

    def _scale(self, sk):
        """The scale its skeleton's animations are kept at (Rome keeps several of one animation)."""
        got = self._skel(sk) if sk and not self.engine else None
        return got.scale if got is not None else None

    def _attached(self, skeleton, frame):
        """[(Skeleton, Pose or None)] - the weapons' and the shield's own skeletons (the modeldb / descr_model_battle
        names them per man's skeleton) in their frame of the man's move, as the game plays them: the animation of
        the same name, else their 'default' one (a skirmisher's javelin turns point first for the throw)."""
        held = (getattr(self.info, "weapons", {}) or {}).get((skeleton or "").lower()) or []
        key = (self.anim_key or "stand_a_idle").lower() if self.anim is not None else "stand_a_idle"
        out = []
        for wsk in held:
            a = self._skel(wsk)
            if a is None:
                continue
            moves = self._moves_of(wsk)
            own = moves.get(key)                    # its 'default' plays its first frame (SKELETON_STATE pose)
            f = own or moves.get("default")
            try:
                wa = AN.find(self.mod, f, a.scale) if f else None
            except (OSError, ValueError):
                wa = None
            out.append((a, MV.Pose.of(wa, min(frame, wa.frames - 1) if own else 0) if wa is not None else None))
        return out

    def _secondary(self):
        """Whether the skeleton picked is the model's second (its second weapon in hand: a knight's sword)."""
        sks = [k.lower() for k in self.info.skeletons]
        sk = (self.v_skel.get() or "").lower()
        return bool(sk) and sk in sks[1:] and sk != sks[0]

    def _moves_of(self, skeleton):
        """{animation name: file} of a skeleton, read once."""
        if skeleton not in self._moves:
            try:
                self._moves[skeleton] = {w.lower(): f for w, f in AN.of_skeleton(self.mod, skeleton)}
            except (OSError, ValueError):
                self._moves[skeleton] = {}
        return self._moves[skeleton]

    def _idle(self, skeleton):
        moves = self._moves_of(skeleton) if skeleton else {}
        f = moves.get("stand_a_idle") or moves.get("stand")          # Medieval II's / Rome's standing move
        try:
            return AN.find(self.mod, f, self._scale(skeleton)) if f else None
        except (OSError, ValueError):
            return None

    def _mount_posed(self):
        """The mount in the same move and moment as the rider (the games make them as pairs: the same names, the
        same frame count - a knight's 'run' and his horse's; Rome's riders have their own few moves, the horse plays
        the same name when it has it, at the same speed), in its standing move when the rider has none or the mount
        lacks it; as the file stands when it cannot be posed (no animations)."""
        mm = self.mount_mesh
        cas = bool(self.mount_path) and self.mount_path.lower().endswith(".cas")
        if mm is None or not (mm.skin or cas):
            return mm
        sk = next((k for k in self.mount[0].skeletons if self._moves_of(k)), None)
        if sk is None:
            return mm
        base = None if cas else self._skel(sk)
        anim, frame = None, 0
        f = self._moves_of(sk).get((self.anim_key or "").lower()) if self.anim is not None else None
        if f:
            try:
                anim = AN.find(self.mod, f, self._scale(sk))
            except (OSError, ValueError):
                anim = None
            if anim is not None:
                frame = self.frame * anim.frames / max(1, self.anim.frames) if anim.frames == self.anim.frames or \
                    not cas else self.frame % anim.frames          # Rome: its own length, the same clock
        if anim is None:
            anim = self._idle(sk)
            frame = self.frame % anim.frames if anim is not None and self.anim is not None and cas else 0
        if anim is None:
            return mm
        if cas:                                         # Rome: the .cas posed on its own bones
            try:
                return MV.read_posed(self.mount_path, MV.Pose.of(anim, frame))
            except Exception:
                return mm
        if base is None:
            return mm
        return MV.pose_mesh(mm, MV.Pose.of(anim, frame), base) or mm

    # -- siege engines (Medieval II) ------------------------------------------------------------------------------
    @staticmethod
    def _engine_set(mod, engine):
        """{'eng', 'crew', 'moves', 'base', 'points', 'crew_moves', 'crew_base'} of a siege engine that has its moves
        (descr_engine_skeleton.txt), else None (shown as the file stands)."""
        if not engine or engine[0] is None:
            return None
        eng, crew = engine[0], engine[1] if len(engine) > 1 else None
        if eng.stations and not eng.points:         # Rome: the crew stands at the engine_station places, no moves
            return {"eng": eng, "crew": crew, "moves": {}, "base": None, "points": EN.station_points(eng),
                    "crew_moves": {}, "crew_base": None, "crew_anims": {}}
        mv = EN.moves(mod, eng.skeleton)
        base = EN.anim(mod, mv.get("default")) if mv else None
        if base is None:
            return None
        sk = crew.skeletons[0] if crew is not None and crew.skeletons else None
        try:
            known = {w.lower(): f for w, f in AN.of_skeleton(mod, sk)} if sk else {}
        except (OSError, ValueError):
            known = {}
        return {"eng": eng, "crew": crew if known else None, "moves": mv, "base": base,
                "points": EN.points_of(mod, eng), "crew_moves": known,
                "crew_base": AN.skeleton(mod, sk) if known else None, "crew_anims": {}}

    def _state(self):
        """(engine state, crew state, where the crew stands) of the move picked (standing when none)."""
        words = self.anim_key if self.anim is not None else None
        st = next((x for x in EN.STATES if x[0] == words), EN.STATES[0])
        return st[1], st[2], st[3]

    def _crew_anim(self, name):
        e = self.engine
        if name not in e["crew_anims"]:
            f = e["crew_moves"].get(name.lower())
            try:
                e["crew_anims"][name] = AN.find(self.mod, f) if f else None
            except (OSError, ValueError):
                e["crew_anims"][name] = None
        return e["crew_anims"][name]

    def _crew_man(self, names):
        """The crew man in his moves `names` one after another, at the engine's clock (the frame playing now)."""
        cm = self.crew_mesh
        anims = [a for a in (self._crew_anim(n) for n in names) if a is not None]
        if not anims or self.engine["crew_base"] is None:
            return cm
        t = self.frame if self.anim is not None else 0.0
        t %= max(1, sum(a.frames for a in anims))
        for a in anims:
            if t < a.frames:
                break
            t -= a.frames
        return MV.pose_mesh(cm, MV.Pose.of(a, min(t, a.frames - 1)), self.engine["crew_base"]) or cm

    def _crew_ready(self):
        e = self.engine
        if e["crew"] is None or not self.v_crew.get():
            return False
        if self.crew_mesh is None:
            p = MV.mesh_path(self.mod, e["crew"].meshes[0]) if e["crew"].meshes else None
            try:
                self.crew_mesh = MV.read_file(p) if p else None
            except Exception:
                self.crew_mesh = None
        return self.crew_mesh is not None

    def _engine_scene(self, engine_mesh, groups, why):
        """The engine (its own texture, picture 2) and, ticked, its crew at their places playing their moves."""
        e = self.engine
        etex = self._texture({"": self.mesh.texture_ref}) if self.mesh.texture_ref else None
        men = []
        if self._crew_ready():
            _, cst, where = self._state()
            cg = self.crew_mesh.shown(self.look, self.v_weapons.get())
            for place, at in EN.crew_places(e["eng"], e["points"], where):
                names = EN.crew_moves(e["eng"], cst, place, e["crew_moves"])
                men.append((self._crew_man(names), cg, at))
        if not men:
            return engine_mesh, groups, etex, None, None, why, False
        mesh = EN.scene(engine_mesh, groups, men)
        ci = e["crew"]
        return mesh, mesh.groups, self._texture(ci.textures), self._texture(ci.attach) if ci.attach else None, \
            {2: etex}, why, False

    def _engine_frame(self):
        """The view's frame on the engine and its crew standing (as loaded, no move)."""
        groups = self.mesh.shown(0, True)
        men = []
        if self._crew_ready():
            cg = self.crew_mesh.shown(0, True)
            men = [(self.crew_mesh, cg, at) for _, at in EN.crew_places(
                self.engine["eng"], self.engine["points"], "Engine StationPoint")]
        mesh = EN.scene(self.mesh, groups, men) if men else self.mesh
        return MV.frame_of(mesh, mesh.groups if men else groups)

    def _armour_picked(self):
        """Another armour level: its model shown in the same view (turn, frame, faction kept where it has it)."""
        info = next((i for w, i in self.upgrades if w == self.v_armour.get()), None)
        if info is None or info is self.info:
            return
        self.info = info
        self.title("%s - %s" % (self.title().split(" - ")[0], info.name))
        self.lods = list(info.meshes)
        facs = [f for f in info.textures if f] or [""]
        self.cb_fac.configure(values=facs)
        if self.v_fac.get() not in facs:
            self.v_fac.set(facs[0])
        self._tex = {}
        if [k.lower() for k in info.skeletons] != [k.lower() for k in self._skeletons_shown]:
            self._stop()                            # other skeletons: their own animations (the box built again)
            self.anim, self.anim_key, self.frame = None, None, 0
            self._skeletons_shown = list(info.skeletons)
            self._anim_box(None)
        self.load()

    def _lod_name(self, i):
        return "%d - %s" % (i, "closest" if i == 0 else "farther") if i < len(self.info.meshes) else "-"

    def load(self):
        self._frame = None
        i = int((self.v_lod.get() or "0").split()[0]) if self.lods else 0
        rel = self.lods[i] if i < len(self.lods) else None
        self.mesh = None
        path = MV.mesh_path(self.mod, rel) if rel else None
        self.path = path
        if not rel:
            msg = "the model names no mesh"
        elif not rel.lower().endswith((".mesh", ".cas")):
            msg = "this kind of model file cannot be shown: %s" % rel
        elif not path:
            msg = "the mesh file is not in this mod or the game: %s" % rel
        else:
            try:
                self.mesh = MV.read_file(path, self._pose())
                if getattr(self.info, "one_texture", False):
                    # a siege engine: its texture covers the whole model - read as a man's (the right half the
                    # weapons'), its wheels and frame were drawn grey (the user)
                    self.mesh.one_texture = True
                msg = None
            except Exception as e:
                msg = "cannot read %s: %s" % (rel, e)
        if self.mesh is not None:
            self.b_look.state(["!disabled"] if self.mesh.looks() > 1 else ["disabled"])
        self._parts_choice()
        self.mount_mesh = None
        if self.mount:                                  # the mount's mesh at the same detail (or its closest)
            ms = self.mount[0].meshes
            mp = MV.mesh_path(self.mod, ms[min(i, len(ms) - 1)]) if ms else None
            self.mount_path = mp
            try:
                self.mount_mesh = MV.read_file(mp, self._pose()) if mp else None
            except Exception:
                self.mount_mesh = None
            self.horse_mesh = None
            hi = (self.chariot or {}).get("horse_info")
            if hi is not None and hi.meshes:
                hp = MV.mesh_path(self.mod, hi.meshes[min(i, len(hi.meshes) - 1)])
                try:
                    self.horse_mesh = MV.read_file(hp, self._pose()) if hp else None
                except Exception:
                    self.horse_mesh = None
        if msg:
            self.canvas.delete("all")
            self._shown = None
            w, h = self.view_size
            self.canvas.create_text(w // 2, h // 2, text=msg, fill="#ddd", width=w - 40)
            self.info_lbl.configure(text="")
            return
        self.draw()

    # ---- Face and parts, the mount's colour ----
    ANY = "as 'Another man' shows"

    def _parts_choice(self):
        """A list for each part a man wears one of several of (his head, his body...): pick one by hand, or leave it
        to 'Another man'. Medieval II models (Rome's have none)."""
        for w in self.parts_box.winfo_children():
            w.destroy()
        choices = self.mesh.choices() if self.mesh is not None else []
        self.picks = {k: v for k, v in self.picks.items() if k in dict(choices)}
        if not choices:
            return
        ttk.Label(self.parts_box, text="Face and parts").pack(anchor="w", pady=(8, 0))
        for name, n in choices:
            row = ttk.Frame(self.parts_box)
            row.pack(anchor="w", fill="x")
            ttk.Label(row, text=name.strip()[:16], width=12).pack(side="left")
            values = [self.ANY] + ["%d of %d" % (k + 1, n) for k in range(n)]
            var = tk.StringVar(value=values[self.picks[name] + 1] if name in self.picks else self.ANY)
            cb = ttk.Combobox(row, textvariable=var, values=values, state="readonly", width=20)
            cb.pack(side="left")
            cb.bind("<<ComboboxSelected>>", lambda e, nm=name, v=var, vals=values: self._part_picked(nm, v, vals))

    def _part_picked(self, name, var, values):
        k = values.index(var.get())
        if k == 0:
            self.picks.pop(name, None)
        else:
            self.picks[name] = k - 1
        self.draw()

    def mount_textures(self):
        """[(label, texture)] of the mount's own textures (one a colour: the game gives each faction one), the
        same file once."""
        if not self.mount or not self.mount[0].textures:
            return []
        seen = {}
        for fac, rel in self.mount[0].textures.items():
            if rel:
                seen.setdefault(rel, []).append(fac or "everyone")
        return [("%s (%s)" % (os.path.splitext(os.path.basename(rel))[0], ", ".join(f[:12] for f in facs[:3]) +
                                ("..." if len(facs) > 3 else "")), rel) for rel, facs in seen.items()]

    def _mount_colours(self):
        """The mount's colour: one of its own textures, else the one of the faction picked above."""
        for w in self.mount_box.winfo_children():
            w.destroy()
        texs = self.mount_textures()
        if len(texs) < 2:
            return
        ttk.Label(self.mount_box, text="Mount's colour").pack(anchor="w", pady=(8, 0))
        values = ["as the faction above"] + [label for label, _ in texs]
        var = tk.StringVar(value=values[0])
        cb = ttk.Combobox(self.mount_box, textvariable=var, values=values, state="readonly", width=26)
        cb.pack(anchor="w")

        def picked(e=None):
            k = values.index(var.get())
            self.mount_pick = None if k == 0 else texs[k - 1][1]
            self.draw()
        cb.bind("<<ComboboxSelected>>", picked)

    def _mount_texture(self, mi):
        if self.mount_pick and mi is (self.mount[0] if self.mount else None):
            return self._texture({"": self.mount_pick})
        return self._texture(mi.textures)

    def _pose(self):
        return MV.POSES[POSE_WORDS.index(self.v_pose.get())] if self.v_pose.get() in POSE_WORDS else "t"

    def _texture(self, table):
        rel = table.get(self.v_fac.get()) or table.get("") or next(iter(table.values()), None)
        if rel not in self._tex:
            self._tex[rel] = MO.texture_image(self.mod, rel) if rel else None
        return self._tex[rel]

    def _scene(self, weapons=None):
        """What the view draws now: (mesh, groups, texture, attachment texture, more pictures, why, whole) - the
        man posed in the animation's frame, on his mount when that is ticked; weapons False: without his weapons and
        shield whatever the tick says."""
        groups = self.mesh.shown(self.look, self.v_weapons.get() if weapons is None else weapons,
                                 secondary=self._secondary(), picks=self.picks)
        tex, att = self._texture(self.info.textures), self._texture(self.info.attach)
        if tex is None and self.mesh.texture_ref:       # Rome: no texture line - the one the .cas names
            tex = self._texture({"": self.mesh.texture_ref})
        man, why = self._posed()
        man = man or self.mesh
        mesh, more = man, None
        if self.engine:
            return self._engine_scene(man, groups, why)
        riding = self.mount and self.v_mount.get() and self.mount_mesh is not None
        if riding and self.chariot:                     # Rome: the car, its horses and the crew in their places
            ch = self.chariot
            mesh = MV.chariot(man, groups, self.mount_mesh, self.horse_mesh, ch["horses"], ch["riders"])
            groups = mesh.groups
            hi = ch.get("horse_info")
            more = {2: self._texture({"": self.mount_mesh.texture_ref}) if self.mount_mesh.texture_ref else None,
                    4: (self._texture(hi.textures) if hi is not None and hi.textures else
                        self._texture({"": self.horse_mesh.texture_ref})
                        if self.horse_mesh is not None and self.horse_mesh.texture_ref else None)}
        elif riding and self.crew_places:               # an elephant: its WHOLE crew, one man at each place
            mi = self.mount[0]
            beast = self._mount_posed()
            seats, turn = None, 0.0
            if self.anim is not None and man.joints and beast.joints:
                seats = [MV.seat_of(man, beast, off) for off in self.crew_places]
                turn = MV.seat_turn(beast)
            mesh = MV.crewed(man, groups, beast, beast.shown(0, True), self.crew_places,
                             MO.root_node_height(self.mod, self.mount[1]), seats, turn,
                             mount_one=True if not mi.attach else None)
            groups = mesh.groups
            more = {2: self._mount_texture(mi) if mi.textures else None,
                    3: self._texture(mi.attach) if mi.attach else None}
            if more[2] is None and self.mount_mesh.texture_ref:
                more[2] = self._texture({"": self.mount_mesh.texture_ref})
        elif riding:
            mi = self.mount[0]
            horse = self._mount_posed()
            seat, turn = None, 0.0
            if self.anim is not None and man.joints:          # riding: seated on the saddle, as the game does
                seat = MV.seat_of(man, horse, MO.rider_offset(self.mod, self.mount[1]))
                turn = MV.seat_turn(horse) if seat is not None else 0.0
            if seat is None and self.anim is not None and man.joints:
                # the horse has no moves to stand in (its skeleton's animations not found - #346, a mod's horse):
                # the rider still on its back, where descr_mount puts him - its root node + rider_offset
                mesh = MV.crewed(man, groups, horse, horse.shown(0, True), [MO.rider_offset(self.mod, self.mount[1])],
                                 MO.root_node_height(self.mod, self.mount[1]),
                                 mount_one=True if not mi.attach else None)
            else:
                mesh = MV.combine(man, groups, horse, horse.shown(0, True),
                                  mount_one=True if not mi.attach else None, seat=seat, turn=turn)
            groups = mesh.groups
            more = {2: self._mount_texture(mi) if mi.textures else None,
                    3: self._texture(mi.attach) if mi.attach else None}
            if more[2] is None and self.mount_mesh.texture_ref:
                more[2] = self._texture({"": self.mount_mesh.texture_ref})
        whole = not riding and not self.info.attach and MV.whole_picture(man)
        if whole:
            groups = MV.one_picture(groups)          # a mount alone: its whole texture (half was drawn white)
        return mesh, groups, tex, att, more, why, whole

    def snapshot(self, size=(640, 800)):
        """The view as it stands (turn, zoom, frame, mount), drawn big and cut out of its ground: (an RGBA picture
        (cardmaker.cut_out), the box of his body alone) - what Make a card... / Make a picture... frame: by the body
        (and the mount), so a spear held high does not make the man small (the games' cards cut it)."""
        from . import cardmaker as CM
        mesh, groups, tex, att, more, _, _ = self._scene()
        shots = [MV.render(mesh, size, self.yaw, self.pitch, self.zoom, tex, att, groups, quality=2,
                           background=bg, more=more) for bg in ((0, 0, 0), (255, 255, 255))]
        bmesh, bgroups, *_ = self._scene(weapons=False)
        body = CM.cut_out(*[MV.render(bmesh, size, self.yaw, self.pitch, self.zoom, None, None, bgroups, quality=1,
                                      background=bg, textured=False, fit=groups)
                                for bg in ((0, 0, 0), (255, 255, 255))])
        box = body.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
        return CM.cut_out(*shots), box

    def _resized(self, e):
        size = (max(80, e.width), max(80, e.height))
        if size == tuple(self.view_size):
            return
        self.view_size = size
        if getattr(self, "_resize_job", None):
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(150, self._redraw_sized)

    def _redraw_sized(self):
        self._resize_job = None
        try:
            if self._play is None:                 # a playing animation draws the new size by itself
                self.draw()
        except tk.TclError:
            pass

    def draw(self, quick=False):
        if self.mesh is None:
            return
        from PIL import ImageTk
        mesh, groups, tex, att, more, why, whole = self._scene()
        if self._frame is None:                 # sized once - an animation playing keeps it (no jerking camera)
            # a siege engine: on the engine and its crew as they stand (its moves hide the shot far under it)
            self._frame = MV.frame_of(mesh, groups) if not self.engine else self._engine_frame()
        img = MV.render(mesh, self.view_size, self.yaw, self.pitch, self.zoom, tex, att, groups,
                        quality=1 if quick else 2, more=more, frame=self._frame, pan=self.pan, gpu=True,
                        textured=not quick or (quick == "play" and MV._fast is not None) or MV.gpu_ok())
        if quick == "play" and self._photo is not None and getattr(self, "_shown", None) is not None and \
                (self._photo.width(), self._photo.height()) == img.size:
            self._photo.paste(img)                  # the play: the same picture filled again (quicker than a new one)
        else:
            self._photo = ImageTk.PhotoImage(img)
            self.canvas.delete("all")
            self._shown = self.canvas.create_image(0, 0, anchor="nw", image=self._photo)
        if not quick:
            for m in list(self.__dict__.get("_makers", [])):     # an open Make a card... follows the view
                try:
                    m.follow()
                except tk.TclError:
                    pass
            n = sum(len(g.tris) // 3 for g in groups)
            if self.mount and self.v_mount.get() and self.mount_mesh is None:
                self.info_lbl.configure(text="the mount's mesh file is not in this mod or the game")
                return
            parts = self.mesh.variants(self.look, self.v_weapons.get(), self.picks)
            said = [w for w in (why, None if tex is not None else "no texture file found for the man",
                                None if att is not None or not self.v_weapons.get() or self.mesh.one_texture or
                                whole else "no attachment texture found: weapons in grey") if w]
            # what needs seeing first (a problem, else the size), the variants on the '?'
            size = "%d triangles, %d points." % (n, self.mesh.count)
            self.info_lbl.configure(text=(", ".join(said) + ". " + size if said else size) + (
                (" Variants shown: " + ", ".join("%s %d of %d" % p for p in parts) + ".") if parts else ""))

    def make_picture(self, info):
        """Make a card... / Make a picture...: the view as it stands, framed as the game's own (gui_cardmaker)."""
        if self.mesh is None:
            return
        self._stop()
        open_ = next((m for m in self.__dict__.get("_makers", []) if m.info == info and m.winfo_exists()), None)
        if open_ is not None:                    # one window a thing: the open one comes forward, taken again
            open_.deiconify()
            open_.lift()
            open_.take()
            return
        from .gui_cardmaker import CardMaker
        CardMaker(self, info)

    def next_look(self):
        self.look += 1
        self.draw()

    def _pan(self, e):
        if not self._drag:
            return
        self.pan[0] += e.x - self._drag[0]
        self.pan[1] += e.y - self._drag[1]
        self._drag = (e.x, e.y)
        self.draw(quick=True)

    def _press(self, e):
        self._drag = (e.x, e.y)

    def _move(self, e):
        if not self._drag:
            return
        self.yaw += (e.x - self._drag[0]) * 0.6
        self.pitch = max(-80.0, min(80.0, self.pitch + (e.y - self._drag[1]) * 0.4))
        self._drag = (e.x, e.y)
        self.draw(quick=True)

    def _wheel(self, step):
        self.zoom = max(0.4, min(6.0, self.zoom * (1.15 if step > 0 else 1 / 1.15)))
        self.draw()
