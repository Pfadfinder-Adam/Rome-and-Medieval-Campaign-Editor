# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""Medieval II battle models (.mesh) read and drawn in 3D for Units - with Pillow alone.

A .mesh is a Boost binary archive (a 4-byte length + "serialization::archive", then 03 04 04 04 08 01). What the
tool reads of it (worked out on the 3336 vanilla unit meshes; nothing else is needed to draw a man):

  groups     a linked list of parts, each: name (4-byte length + text: Head, Arms, Legs, Hands, Body, and after an
             "Attachments..." part the weapons and shields: primaryactive0, secondaryactive0/1, shield0 ...),
             material (head_01, arms_Lmail_02, kite pattern_44 ...; the first part has 2 bytes of class info
             after it), a 4-byte triangle count, then 3 x 2-byte vertex numbers per triangle. Several parts of
             one name are the variants the game picks from per man (three heads, four pairs of legs ...).
  vertices   one buffer for every part: streams of a 4-byte kind (+ 2 bytes of class info on a kind's first
             use), the 4-byte vertex count and the values - kind 4 texture u v (2 floats), 1 bone weights
             (2 floats), 0 position x y z (3 floats; y up, the man faces +z, arms out in a T), 2 bone numbers
             (4 bytes), 3 normal / 10 and 11 tangent frame (4 bytes B G R 0 as 0..255 = -1..1, or 3 floats).
  the rest   the skeleton's bone names and the bounding box - not needed here.

The texture u runs over two pictures side by side: u below 0.5 is the unit's texture (modeldb `textures` per
faction) at 2u, u from 0.5 the attachment texture (modeldb `attach`: weapons and shields) at 2u - 1; v as it is
(0 = the picture's top row). Parts from the first "Attachments..." part on are the weapons and shields (and the
teeth). Rome's .cas models: read_cas."""

import math
import os
import re
import struct

try:                                    # the heavy 3D work on arrays when NumPy is there (the exe has it)
    from . import fastmesh as _fast
except ImportError:                     # a Python without NumPy: the pure-Python ways below
    _fast = None

HEADER = b"serialization::archive"
KNOWN = {0, 1, 2, 3, 4, 10, 11}                     # stream kinds seen in the vanilla meshes
SIZES = {0: (12,), 1: (8,), 4: (8,), 2: (4,), 3: (4, 12), 10: (4, 12), 11: (4, 12)}
POS, UV, NORMAL, BONES, WEIGHTS = 0, 4, 3, 2, 1
LIGHT = (-0.35, 0.55, 0.76)
BACK = (46, 48, 54)
PLAIN = (150, 144, 132)                             # a part with no texture: dull steel / leather
CUT = 128                                            # a texture point below this alpha is not drawn (fastmesh.CUT)
# part names that are weapons, shields and gear (every vanilla M2TW mesh read): the "Weapons and shield" box hides them
WEAPON_PARTS = ("primary", "secondary", "shield", "equipment", "ramrod", "cannon ball", "ballista arrow", "sword")


class MeshError(ValueError):
    pass


class Group:
    def __init__(self, name, material, tris, attachment):
        self.name, self.material, self.tris, self.attachment = name, material, tris, attachment

    def __repr__(self):
        return "Group(%s, %s, %d triangles)" % (self.name, self.material, len(self.tris) // 3)


class Mesh:
    """groups [Group]; positions [(x, y, z)], uvs [(u, v)] or None, count = number of vertices. one_texture: u v
    over one picture (Rome) instead of the man's and the attachment texture side by side (Medieval II)."""

    def __init__(self, groups, positions, uvs):
        self.groups, self.uvs = groups, uvs
        self._pos, self._arr = None, None
        if _fast is not None and isinstance(positions, _fast.np.ndarray):
            self._arr = positions               # posed on NumPy: kept as the array, a list only when asked for
        else:
            self._pos = positions
        self.count = len(positions)
        self.one_texture = False
        self.texture_ref = None
        self.skin = None                # Medieval II: [(primary bone, secondary bone, weight, weight)] per point
        self.parents = None             # a siege engine's: its .cas animation's bone tree (engines.rigged)
        self.joints = None              # posed: every bone's place in the model (pose_mesh)
        self.turns = None               # posed: every bone's turn in the model
        self.bone_names = {}            # Medieval II: {bone number: name} as the file lists them (its first one)
        self.bone_aliases = {}          # Medieval II: {bone number: [every name]} - a slot may carry several

    @property
    def positions(self):
        """[(x, y, z)] of every point (made from the array once when the points were posed on NumPy)."""
        if self._pos is None:
            self._pos = list(map(tuple, self._arr.tolist()))
        return self._pos

    @positions.setter
    def positions(self, value):
        self._pos, self._arr = value, None

    @property
    def arr(self):
        """The points as an (n, 3) NumPy array (made once) - None without NumPy."""
        if self._arr is None and _fast is not None:
            self._arr = _fast.np.asarray(self._pos, dtype=_fast.np.float64).reshape(-1, 3)
        return self._arr

    def parts(self):
        """{part name: [its variants]} in file order. A weapon's or shield's number is no second weapon: primaryactive0
        and primaryactive1 are variants of ONE weapon, the game gives each man one (vanilla Mongol crews keep their
        long tool as primaryactive0's fourth variant, the other crews as primaryactive1 - drawn as a second weapon,
        a spear in the left hand beside the dagger the game shows - the user)."""
        out = {}
        for g in self.groups:
            name = g.name
            if name.lower().startswith(WEAPON_PARTS) and name[-1:].isdigit():
                name = name.rstrip("0123456789")
            out.setdefault(name, []).append(g)
        return out

    def shown(self, look=0, weapons=True, secondary=False, picks=None):
        """The groups one man shows: variant `look` (mod the count) of every part; weapons and shields when asked.
        A man holding his primary weapon shows no secondary one (the game swaps them); secondary: he holds his
        second weapon (his model's second skeleton - a knight's sword) - the 'secondaryactive' parts instead of the
        'primaryactive' ones (both shown, his lance hung in the air beside the sword - the user). picks: {part name:
        variant index} - a part chosen by hand (View in 3D's Face and parts, a modder's report R-20261020-4B454C), the
        rest by look."""
        picks = picks or {}
        parts = self.parts()
        if self.one_texture:           # Rome: parts of one name are all worn (three shoulder pads), not variants
            parts = {id(g): [g] for g in self.groups}
            names = {id(g): g.name for g in self.groups}
        else:
            names = {n: n for n in parts}
        primary = any(n.lower().startswith("primary") for n in names.values())
        # a shield worn two ways (shieldpassive: slung on the back, shieldactive: in the hand - vanilla Polish
        # shooters, pavise crossbowmen): the game shows one - on the back while the man holds his first weapon (a
        # crossbow), in the hand with his second (both were drawn: two pavises, a modder's report)
        low_names = {n.lower() for n in names.values()}
        both = any(n.startswith("shieldactive") for n in low_names) and \
            any(n.startswith("shieldpassive") for n in low_names)
        out = []
        for key, gs in parts.items():
            name = names[key]
            low = name.lower()
            # weapons and shields by their name: a file may list body parts (legs, heads) after its first
            # "Attachments" part too (vanilla peasants: Legs after Attachments3)
            if low.startswith(WEAPON_PARTS):
                if not weapons:
                    continue
                if secondary and primary and low.startswith("primary") and \
                        any(n.lower().startswith("secondary") for n in names.values()):
                    continue
                if not secondary and primary and low.startswith("secondary"):
                    continue
                if both and low.startswith("shieldactive" if not secondary else "shieldpassive"):
                    continue
            out.append(gs[picks.get(name, look) % len(gs)])
        return out

    def variants(self, look=0, weapons=True, picks=None):
        """[(part, which, of)] of the parts that come in several variants, as `look` shows them - e.g. Head 2 of 4,
        shield 5 of 8 (the game picks each part per man; there is no fixed number of men). Rome: []."""
        if self.one_texture:
            return []
        out = []
        for name, gs in self.parts().items():
            low = name.lower()
            if len(gs) < 2 or (not weapons and low.startswith(WEAPON_PARTS)):
                continue
            label = ("shield" if low.startswith("shield") else "weapon" if low.startswith(("primary", "secondary"))
                     else name.strip())
            out.append((label, (picks or {}).get(name, look) % len(gs) + 1, len(gs)))
        for label in {l for l, _, _ in out}:           # two weapons: first weapon / second weapon
            same = [i for i, (l, _, _) in enumerate(out) if l == label]
            if len(same) > 1:
                for k, i in enumerate(same):
                    out[i] = ("%s %s" % (("first", "second", "third", "fourth")[min(k, 3)], label),) + out[i][1:]
        return out

    def choices(self, weapons=False):
        """[(part name, how many variants)] of the parts a man may wear one of several (heads, bodies...; weapons and
        shields only with weapons=True) - what View in 3D lets you pick by hand. Rome: []."""
        if self.one_texture:
            return []
        return [(n, len(gs)) for n, gs in self.parts().items()
                if len(gs) > 1 and (weapons or not n.lower().startswith(WEAPON_PARTS))]

    def looks(self):
        """How many looks 'Another man' steps through before all repeat (the most variants of one part; Rome:
        one)."""
        if self.one_texture:
            return 1
        return max((len(v) for v in self.parts().values()), default=1)


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
def _string(d, p):
    if p + 4 > len(d):
        return None
    n = struct.unpack_from("<I", d, p)[0]
    if not 1 <= n <= 200 or p + 4 + n > len(d):
        return None
    b = d[p + 4:p + 4 + n]
    if not all(32 <= c != 127 for c in b):      # bytes, as the game keeps them: a Latin-1 letter is a letter
        return None                              # (Europa Barbarorum II's 'antenaeArcóbriga_01' material)
    return b.decode("latin-1"), p + 4 + n


def _empty(d, p):
    """An empty string (length 0) at p -> ('', p + 4), else None."""
    if p + 4 <= len(d) and struct.unpack_from("<I", d, p)[0] == 0:
        return "", p + 4
    return None


def _groups(d, empty=False):
    out = []
    p, window, attach = 32, 240, False
    while p < len(d):
        found = None
        for q in range(p, min(p + window, len(d))):
            a = _string(d, q)
            b = a and (_string(d, a[1]) or (empty and _empty(d, a[1])))
            if not b:
                continue
            best = None
            # 2 bytes of class info after the first part's material; a part with no material (the battle
            # banners' 'GenMesh') has 1
            for skip in ((0, 2) if b[0] else (0, 1, 2)):
                r = b[1] + skip
                if r + 4 > len(d):
                    continue
                n = struct.unpack_from("<I", d, r)[0]
                if 1 <= n and r + 4 + 6 * n <= len(d) and (best is None or n < best[1]):
                    best = (r, n)
            if best:
                found = (a[0], b[0]) + best
                break
        if not found:
            break
        name, material, r, n = found
        tris = struct.unpack_from("<%dH" % (3 * n), d, r + 4)
        attach = attach or name.lower().startswith("attachment")
        out.append(Group(name, material, tris, attach))
        p, window = r + 4 + 6 * n, 80
    return out, p


def _kind(d, i):
    """The stream kind before the count at i: 4 bytes, or 4 bytes + 2 of class info on a kind's first use."""
    k6 = struct.unpack_from("<I", d, i - 6)[0] if i >= 6 else 1 << 30
    return k6 if k6 < 64 else struct.unpack_from("<I", d, i - 4)[0]


def _streams(d, start, count):
    key = struct.pack("<I", count)
    cands, p = [], start
    while True:
        i = d.find(key, p)
        if i < 0:
            break
        cands.append(i)
        p = i + 1
    at = set(cands)

    def follow(c):
        chain = [c]
        while True:
            s, k = chain[-1] + 4, _kind(d, chain[-1])
            nxt = None
            for size in SIZES.get(k, (4, 8, 12, 16)):
                e = s + size * count
                nxt = next((e + h for h in range(4, 48) if e + h in at and _kind(d, e + h) in KNOWN), None)
                if nxt:
                    break
            if not nxt:
                return chain
            chain.append(nxt)

    best = []
    for c in cands:              # the longest chain; of equal ones the latest start (a count in a header before
        if _kind(d, c) not in KNOWN:     # the first stream can chain on into the real ones)
            continue
        chain = follow(c)
        if len(chain) >= len(best):
            best = chain
    return {_kind(d, c): c + 4 for c in reversed(best)}      # the first stream of a kind wins


def read(data):
    """A Mesh from a .mesh file's bytes (MeshError when it cannot be read)."""
    if data[4:4 + len(HEADER)] != HEADER:
        raise MeshError("not a Medieval II mesh (no serialization::archive header)")
    groups, end = _groups(data)
    if not groups:                  # a part with no material (the battle banners) - only when nothing else reads
        groups, end = _groups(data, empty=True)
    if not groups:
        raise MeshError("no parts found in the mesh")
    count = max(max(g.tris) for g in groups) + 1
    st = _streams(data, end, count)
    if POS not in st or st[POS] + 12 * count > len(data):
        raise MeshError("the mesh's vertex positions were not found")
    pos = list(struct.iter_unpack("<3f", data[st[POS]:st[POS] + 12 * count]))
    uvs = None
    if UV in st and st[UV] + 8 * count <= len(data):
        uvs = list(struct.iter_unpack("<2f", data[st[UV]:st[UV] + 8 * count]))
    if any(not all(math.isfinite(x) and abs(x) < 1e4 for x in v) for v in pos):
        raise MeshError("the mesh's vertex positions do not look right")
    m = Mesh(groups, pos, uvs)
    if BONES in st and WEIGHTS in st and st[BONES] + 4 * count <= len(data) and st[WEIGHTS] + 8 * count <= len(data):
        # each point's two bones (bytes 0, secondary, primary, 0) and their weights (primary, secondary)
        b = data[st[BONES]:st[BONES] + 4 * count]
        w = list(struct.iter_unpack("<2f", data[st[WEIGHTS]:st[WEIGHTS] + 8 * count]))
        m.skin = [(b[4 * i + 2], b[4 * i + 1], w[i][0], w[i][1]) for i in range(count)]
        m.bone_aliases = _bone_names(data, every=True)
        m.bone_names = {k: v[0] for k, v in m.bone_aliases.items()}
    # the texture the file itself names (a siege engine's: siege_engines/textures/siege_catapult.texture - its
    # descr_engines block has no texture line); bump maps and overlays left out
    for hit in re.finditer(rb"[A-Za-z0-9_ /\\.-]{4,160}?\.texture", data[-20000:]):
        name = hit.group().decode("latin-1").replace("\\", "/")
        if not re.search(r"(_bump|_normal|_norm|overlay)\.texture$", name, re.I):
            m.texture_ref = name
            break
    return m


def _bone_names(data, every=False):
    """{bone number: name} from the mesh's list of its skeleton's bones near its end (each a 4-byte length, the name,
    its 4-byte number); every: {bone number: [every name]} - the game's own meshes give slot 22 three
    (bone_weapon03, bone_shield01, bone_shield), the first one alone hid the shield."""
    out = {}
    for hit in re.finditer(rb"bone_[A-Za-z0-9_]+", data[-6000:]):
        s, e = hit.start() + len(data) - min(len(data), 6000), hit.end() + len(data) - min(len(data), 6000)
        if s < 4 or e + 4 > len(data) or struct.unpack_from("<I", data, s - 4)[0] != e - s:
            continue
        k = struct.unpack_from("<I", data, e)[0]
        if k < 256:
            name = data[s:e].decode("latin-1")
            if every:
                if name not in out.setdefault(k, []):
                    out[k].append(name)
            else:
                out.setdefault(k, name)
    return out


def is_animal(mesh):
    """Whether a Medieval II mesh is a beast's (a horse, camel, elephant): its bones name no pelvis - a man's do. A
    beast with no animation picked stands in its idle move (its file's own pose has the legs stiff)."""
    names = getattr(mesh, "bone_aliases", None) or {}
    return bool(mesh.skin and names) and not any("pelvis" in n.lower() for v in names.values() for n in v)


# ---------------------------------------------------------------------------
# Rome's .cas
# ---------------------------------------------------------------------------
def _cas_string(d, p, text=True):
    """(bytes, end) of a 4-byte length + bytes at p; text: printable with a closing 0, as names are."""
    if p + 4 > len(d):
        return None
    n = struct.unpack_from("<I", d, p)[0]
    if not (2 if text else 1) <= n <= (80 if text else 200) or p + 4 + n > len(d):
        return None
    b = d[p + 4:p + 4 + n]
    if text and (b[-1] != 0 or not all(32 <= c < 127 for c in b[:-1])):
        return None
    return b, p + 4 + n


UV_REACH = 32.0                 # the farthest a part's u v may reach (a texture repeated over it)


def _cas_body(d, r, nbones):
    """The vertex data from r: 2-byte vertex and triangle counts, two flag bytes, [a bone per vertex], positions,
    normals, triangles, [a few bytes], texture u v. None unless the normals are unit long (the check that the
    layout guess is right)."""
    if r + 6 > len(d):
        return None
    nv, nt, one, two = struct.unpack_from("<2H2B", d, r)
    r += 6
    if one != 1 or two > 1 or not nv or not nt:
        return None
    for skinned in (True, False):
        q, vb = r, None
        if skinned:
            if q + 4 * nv > len(d):
                continue
            vb = struct.unpack_from("<%dI" % nv, d, q)
            if max(vb) >= nbones:
                continue
            q += 4 * nv
        # a rigid part may keep 4 more bytes a vertex before its normals: the layout whose normals are unit long
        # the most wins, at least half of them (HLR's heads keep a few that are not - barb_body: 62 of 69; at 0.9
        # the whole head was dropped and the men stood faceless - a tester; at 0.8 shields, weapons and banner poles
        # of some models were dropped, and the siege engines' parts)
        score = {e: sum(abs(x * x + y * y + z * z - 1) < 0.05 for x, y, z in struct.iter_unpack(
            "<3f", d[q + 12 * nv + e:q + 24 * nv + e])) for e in (0, 4 * nv) if q + 24 * nv + e + 6 * nt + 8 * nv <= len(d)}
        extra = max(score, key=lambda e: (score[e], -e)) if score else None
        if extra is not None and score[extra] < 0.5 * nv:
            extra = None
        if extra is None:
            continue
        pos = list(struct.iter_unpack("<3f", d[q:q + 12 * nv]))
        if not all(math.isfinite(x) and abs(x) < 100 for v in pos for x in v):
            continue
        q += 24 * nv + extra
        tris = struct.unpack_from("<%dH" % (3 * nt), d, q)
        if max(tris) >= nv:
            continue
        q += 6 * nt
        # u v after a 4-byte 0 in the vanilla files; a texture repeated many times over a part (a siege tower's
        # planks, a tower's walls) reaches past 4: tried after the usual reach
        for reach in (4.0, UV_REACH):
            for gap in (4, 0, 8, 12, 16):
                if q + gap + 8 * nv > len(d):
                    continue
                uv = list(struct.iter_unpack("<2f", d[q + gap:q + gap + 8 * nv]))
                if all(math.isfinite(a) and -reach < a < reach for v in uv for a in v) and len(set(uv)) > min(2, nv - 1):
                    return vb, pos, tris, uv, q + gap + 8 * nv
    return None


def _cas_part(d, p, nbones):
    """A part of a .cas at p (its name's length): (name, bone, transform or None, bones per vertex, positions,
    triangles, uvs, end) or None. After the name come 0 to 2 property texts (Rome 3.05 on: '\\0', 'MESH',
    'GEOM_MESH_KEY_ID = ...'), then (not in the oldest files) the bone it hangs on and 6 or 7 floats - for weapons
    and shields the quaternion x y z w and the place in the model's space."""
    s = _cas_string(d, p)
    if not s:
        return None
    name, q0 = s[0][:-1].decode("latin-1"), s[1]
    starts, q = [q0], q0
    for _ in range(2):
        t = _cas_string(d, q, text=False)
        if not t:
            break
        q = t[1]
        starts.append(q)
    for q in reversed(starts):
        body = _cas_body(d, q, nbones)
        if body:
            return (name, 0, None) + body
        for floats in (7, 6, 0):                      # 0: the bone it hangs on and straight its points
            r = q + 4 + 4 * floats
            if r > len(d):
                continue
            bone = struct.unpack_from("<I", d, q)[0]
            if bone >= nbones:
                continue
            body = _cas_body(d, r, nbones)
            if body:
                xf = struct.unpack_from("<7f", d, q + 4) if floats == 7 else None
                if xf and not any(xf):
                    xf = None
                return (name, bone, xf) + body
    return None


def _qrot(q, v):
    x, y, z, w = q
    vx, vy, vz = v
    tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
    return (vx + w * tx + (y * tz - z * ty), vy + w * ty + (z * tx - x * tz), vz + w * tz + (x * ty - y * tx))


def _qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def shield_slots(mesh):
    """The bone numbers any of whose names says shield (the game binds a weapon part by its name, never by a
    point's second bone)."""
    names = getattr(mesh, "bone_aliases", None) or {k: [v] for k, v in (mesh.bone_names or {}).items()}

    def shield(nm):
        flat = nm.lower().replace("_", "")
        # the game's own meshes give the third weapon slot the shield's names too (bone_weapon03 = bone_shield);
        # a mod naming it only bone_weapon_group03 (report #293) means the same slot
        return "shield" in flat or flat.endswith(("weapon03", "weapongroup03"))
    return {k for k, nms in names.items() if any(shield(nm) for nm in nms)}


def _qmat(q):
    """A turn (quaternion) as a 3 x 3 matrix, row by row."""
    x, y, z, w = q
    return (1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
            2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
            2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y))


POSES = ("t", "frame")                              # Rome: the T pose (the skeleton at rest), the file's first frame


class Pose:
    """A frame of an animation (animations.Anim): each bone's own turn and its offset from its parent - None for a
    bone the animation carries none for (it stands at its base pose; Rome: every bone but the pelvis, as a rule) - the
    bones in the animation's order (Rome: the model's without its Scene Root)."""

    def __init__(self, rotations, offsets=(), scale=1.0):
        self.rotations, self.offsets = list(rotations), list(offsets)
        self.scale = scale               # the size the offsets are at (a pack keeps a move at its skeleton's)

    def full_size(self):
        """The offsets at the model's own size: a .cas is posed on its own bones, at full size, and made smaller
        after (descr_model_strat.txt's scale, as the engine opens it). The pack keeps strat_named_with_army's moves
        at 0.7 - taken as they were, every bone stood 0.7 of its length from its parent and the figure was pressed
        together: short legs, the arms in the shoulders (R-20261024-95E302, EB II)."""
        k = float(self.scale or 1.0)
        if abs(k - 1.0) < 1e-3:
            return self
        return Pose(self.rotations, [None if o is None else (o[0] / k, o[1] / k, o[2] / k) for o in self.offsets])

    @classmethod
    def of(cls, anim, frame):
        """Frame `frame` of the animation; a frame between two (2.4) is laid between them - the turns blended on the
        shortest way, the offsets in a line - so the move plays smoothly at any drawing speed (past the last frame it
        blends into the first: the walking and running ones go round)."""
        k = int(math.floor(frame))
        t = frame - k
        scale = getattr(anim, "scale", 1.0)
        if t < 1e-6 or anim.frames < 2:
            return cls(anim.rotations(k), anim.offsets(k), scale)
        k %= anim.frames
        n = (k + 1) % anim.frames
        rots = [_blend(a, b, t) for a, b in zip(anim.rotations(k), anim.rotations(n))]
        offs = [None if a is None or b is None else tuple(a[i] + (b[i] - a[i]) * t for i in range(3))
                for a, b in zip(anim.offsets(k), anim.offsets(n))]
        return cls(rots, offs, scale)


def _blend(a, b, t):
    """Two turns (quaternions) blended by t, the shorter way round, kept a turn (length 1)."""
    if a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3] < 0:
        b = (-b[0], -b[1], -b[2], -b[3])
    q = tuple(a[i] + (b[i] - a[i]) * t for i in range(4))
    n = math.sqrt(sum(x * x for x in q)) or 1.0
    return tuple(x / n for x in q)


def read_cas(data, pose="t"):
    """A Mesh from a Rome .cas file's bytes (worked out on the 807 vanilla unit, mount and animal models, versions
    2.22 to 3.2 in the first 4 bytes as a float). The file: a header (the bone count, then each bone's parent),
    the animation's frame count and times, one record per bone ('Scene Root', bone_pelvis ... - frame counts and
    offsets into the rotations and positions after the records), the bones' places at rest (from the parent), then
    the parts - weapons and shields (each with the bone it hangs on and its place), then the body parts (each vertex
    tied to one bone, its point given from that bone). The parts that hang on one bone (weapons, shields, crests,
    the pieces of a siege engine) keep their points from that bone too - their 7 floats are not a place in the
    model (read as one, a crest floated off the helmet and a ballista fell apart: a report). pose 't': the
    skeleton at rest, every bone unturned - the T pose, arms out (the user's wish: the same for every model);
    'frame': the file's first animation frame (how the man stands). u v over the one texture of the unit."""
    nb, parents, bones, base, rest, rest_at, _ = cas_skeleton(data)
    rot, where = [], []
    for i, (nq, npos, qo, po) in enumerate(bones):
        q = struct.unpack_from("<4f", data, base + qo) if nq and pose == "frame" else (0.0, 0.0, 0.0, 1.0)
        t = struct.unpack_from("<3f", data, base + po) if npos else rest[i]
        if not any(t):          # Barbarian Invasion's 3.2 strat men keep a track of zeros for every bone: no place
            t = rest[i]         # of its own - read as one, all the parts fell onto one point (a tester's picture)
        if isinstance(pose, Pose) and 1 <= i <= len(pose.rotations):   # an animation's frame: bone 0 = Scene Root
            q = pose.rotations[i - 1]
            if i - 1 < len(pose.offsets) and pose.offsets[i - 1] is not None:
                t = pose.offsets[i - 1]
        par = parents[i] if i and parents[i] < i else None
        if par is None:
            rot.append(q)
            where.append(t)
        else:
            off = _qrot(rot[par], t)
            where.append(tuple(where[par][k] + off[k] for k in range(3)))
            rot.append(_qmul(rot[par], q))
    return _cas_parts(data, nb, rest_at, rot, where)


def cas_skeleton(data):
    """A .cas file's skeleton (models and the loose animations alike: Medieval II's siege engines' moves in
    data/animations/engine are Rome-form .cas files): (bone count, each bone's parent, each bone's record (rotation
    frames, position frames, their offsets from `base`), base, each bone's place at rest (from its parent), where the
    rest places start, the bones' names). MeshError when it is not one."""
    if len(data) < 60:
        raise MeshError("not a Rome model (too short)")
    root = data.find(b"Scene Root\x00")
    if root < 8:
        root = data.find(b"Scene_Root\x00")           # some models write the name with an underscore
    if root < 8:
        raise MeshError("not a Rome model (no skeleton)")
    # before the bone records: the frame count and the frame times; before those each bone's parent, and before
    # those the bone count (at byte 50, or 49 in the 3.02 files - found from the end, not the start)

    def fits(at, n):      # the count's byte just before the parents (1 or 2 bytes before), every parent earlier
        if at - 4 * n - 2 < 0 or n not in (data[at - 4 * n - 1], data[at - 4 * n - 2]):
            return False
        ps = struct.unpack_from("<%dI" % n, data, at - 4 * n)
        return all(ps[i] < i for i in range(1, n))
    # the frame count is the first number counting back that matches - unless no bone count fits before it (a frame
    # time that happens to equal its place: the search goes on to the next one)
    at, nb = None, None
    for k in range(0, 5000):
        cand = root - 8 - 4 * k
        if cand < 0:
            break
        if struct.unpack_from("<I", data, cand)[0] == k:
            nb = next((n for n in range(1, 201) if fits(cand, n)), None)
            if nb:
                at = cand
                break
    if not nb:
        raise MeshError("the model's bone count does not look right")
    parents = struct.unpack_from("<%dI" % nb, data, at - 4 * nb)
    p, bones, names, empty_texts = root - 4, [], [], False
    for _ in range(nb):
        s = _cas_string(data, p)
        if not s or s[1] + 20 > len(data):
            raise MeshError("the model's bones could not be read")
        names.append(s[0][:-1].decode("latin-1"))
        bones.append(struct.unpack_from("<4I", data, s[1]))           # rotations, positions, their offsets
        p = s[1] + 20
        if not _cas_string(data, p) and p + 5 <= len(data) and data[p] in (0, 1):
            # 3.18: a flag byte and a text after each record - empty, or a physics bone's properties ('Mass = ...',
            # the siege engines' moving parts)
            n = struct.unpack_from("<I", data, p + 1)[0]
            if (n == 0 and data[p] == 1) or (0 < n < 4000 and p + 5 + n <= len(data) and all(
                    32 <= c < 127 or c in (9, 10, 13, 0) for c in data[p + 5:p + 5 + n])):
                p += 5 + n
        if not _cas_string(data, p) and p + 4 <= len(data):
            # the properties text straight after the record (no flag byte before it: a trebuchet's arm)
            n = struct.unpack_from("<I", data, p)[0]
            text = data[p + 4:p + 4 + n]
            if 80 < n < 4000 and p + 4 + n <= len(data) and (b" = " in text or b":\t" in text) and all(
                    32 <= c < 127 or c in (9, 10, 13, 0) for c in text):
                p += 4 + n
        if not _cas_string(data, p) and p + 4 <= len(data) and struct.unpack_from("<I", data, p)[0] == 0 and (
                _cas_string(data, p + 4) or (len(names) == nb and empty_texts)):
            # an empty text (4 zero bytes) after each record (some Barbarian Invasion men): the next bone's name
            # after it - after the last bone, when the others had one too
            p += 4
            empty_texts = True
    base = p
    # the places at rest after the last key of any bone (two bones with the same offset: the one with keys counts -
    # a bombard's 'moving' read its balls' keys as the rest)
    rest_at = base + max(max(po + 12 * npos, qo + 16 * nq) for nq, npos, qo, po in bones)
    if rest_at + 12 * nb > len(data):
        raise MeshError("the model's skeleton could not be read")
    rest = [struct.unpack_from("<3f", data, rest_at + 12 * i) for i in range(nb)]
    return nb, parents, bones, base, rest, rest_at, names


class CasAnim:
    """A loose .cas animation (Medieval II's siege engines' moves, data/animations/engine/*.cas): every bone of its
    skeleton (Scene Root first) with its turn and offset from its parent in each frame - a bone with one key (or
    none) keeps it in every frame. Read like animations.Anim (frames, bones, rotations(k), offsets(k)), with the
    bones' names and parents."""

    def __init__(self, data, name=""):
        nb, parents, recs, base, rest, _, names = cas_skeleton(data)
        self.name, self.names, self.bones, self.kind = name, names, nb, nb
        self.parents = tuple(-1 if i == 0 or parents[i] >= i else parents[i] for i in range(nb))
        self.frames = max([1] + [max(nq, npos) for nq, npos, _, _ in recs])
        self.rest = list(rest)
        self._rot, self._off = [], []
        for i, (nq, npos, qo, po) in enumerate(recs):
            self._rot.append([struct.unpack_from("<4f", data, base + qo + 16 * k) for k in range(nq)] or
                             [(0.0, 0.0, 0.0, 1.0)])
            self._off.append([struct.unpack_from("<3f", data, base + po + 12 * k) for k in range(npos)] or [rest[i]])

    def rotations(self, k):
        k = max(0, min(self.frames - 1, int(k)))
        return [r[min(k, len(r) - 1)] for r in self._rot]

    def offsets(self, k):
        k = max(0, min(self.frames - 1, int(k)))
        return [o[min(k, len(o) - 1)] for o in self._off]


def _cas_parts(data, nb, rest_at, rot, where):
    """The parts of a .cas model after its skeleton, every point placed from its bone (rot / where: each bone's
    turn and place in the model)."""
    positions, uvs, groups = [], [], []
    p = rest_at + 12 * nb
    while p < len(data) - 8:
        got = _cas_part(data, p, nb)
        if not got:
            p += 1
            continue
        name, bone, xf, vb, pos, tris, uv, end = got
        first = len(positions)
        for k, v in enumerate(pos):
            b = vb[k] if vb else bone                # every point from its bone (a weapon: the one it hangs on)
            o = _qrot(rot[b], v)
            positions.append(tuple(where[b][j] + o[j] for j in range(3)))
        uvs.extend(uv)
        groups.append(Group(name, "", tuple(first + t for t in tris), bool(xf)))
        p = end
    if not groups:
        raise MeshError("no parts found in the model")
    m = Mesh(groups, positions, uvs)
    m.one_texture = True
    m.joints, m.turns = where, rot      # bone 0 the Scene Root, 1 the pelvis / a horse's saddle (riding: seat_of)
    # the texture the file itself names (textures\x.tga, from models_unit): the game's pick when the model's
    # descr_model_battle block has no texture line (the female peasants)
    for hit in re.finditer(rb"[ -~]{1,120}?\.tga\x00", data[-400:]):
        m.texture_name = hit.group()[:-1].decode("latin-1").replace("\\", "/")
        m.texture_ref = "data/models_unit/" + m.texture_name
    return m


class _Rig:
    """A mesh put on a skeleton once, as the game skins it: a point's bone number is its skeleton's bone of that
    number (the mesh's palette is the skeleton's bones, in their order); each point's two slots of the palette and
    their shares. A bone past the skeleton's (a weapon's, the shield's) is its attachment skeleton's bone of the same
    name when one of `attached` has it (the game's SoldierAttachment: matched by name) - a slot of its own after the
    skeleton's - else it rides the hand holding it."""

    def __init__(self, mesh, skel, attached):
        n = len(skel)
        aliases = getattr(mesh, "bone_aliases", None) or {k: [v] for k, v in (mesh.bone_names or {}).items()}
        self.n, self.extra = n, []                     # extra: (mesh slot, attachment number, its bone)
        own = {}
        for ai, a in enumerate(attached):
            if a is None or not len(a) or skel.bone(a.names[0]) is None:
                continue
            for b in range(1, len(a)):
                for k, v in sorted(aliases.items()):
                    if k >= n and k not in own and any(x.lower() == a.names[b].lower() for x in v):
                        own[k] = n + len(self.extra)
                        self.extra.append((k, ai, b))
        shields = shield_slots(mesh)
        rhand = next((i for i, nm in enumerate(skel.names) if "rhand" in nm.lower().replace("_", "")), 0)
        lhand = next((i for i, nm in enumerate(skel.names) if "lhand" in nm.lower().replace("_", "")), rhand)
        i0, i1, p0, p1 = [], [], [], []
        for b0, b1, w0, w1 in mesh.skin:
            s0 = own.get(b0, b0 if b0 < n else None)
            s1 = b1 if b1 < n else None
            if s0 is None:
                # a weapon or shield with no skeleton of its own here: the hand holding it - a shield the left hand
                # (a Discord modder's shield floated beside the head, its points' second bone the belly), else the
                # hand its points name as their second bone, else the right hand (a knight's lance names the pelvis)
                s0 = lhand if b0 in shields else (s1 if s1 else rhand)
            if s1 is None:
                s1 = s0
            # as the game skins (its vertex shader): only the FIRST weight is read - the turns blend w0 / 1 - w0, the
            # first bone's shift is added whole. A modder's re-export writing a quiver 0 / 1 (vanilla: 0 / 0, one
            # bone) is all on the second bone's turn and the first one's place in the game; read as w0 + w1 it
            # collapsed to a point in every animation.
            w0 = min(1.0, max(w0, 0.0))
            if s1 == s0:
                w0 = 1.0
            i0.append(s0)
            i1.append(s1)
            p0.append(w0)
            p1.append(1.0 - w0)
        self.i0, self.i1, self.p0, self.p1 = i0, i1, p0, p1


def _rig(mesh, skel, attached):
    got = getattr(mesh, "_rig", None)
    key = (id(skel), tuple(id(a) for a in attached), id(mesh.skin))
    if got is None or got[0] != key:
        got = mesh._rig = (key, _Rig(mesh, skel, attached))
    return got[1]


def _palette(q, t, bind):
    """A bone's skinning matrix (12 numbers: the 3 x 3 turn row by row, then the shift): its bind, then its turn q
    and place t in the frame."""
    r = _qmat(q)
    out = [0.0] * 12
    for i in range(3):
        for j in range(3):
            out[3 * i + j] = r[3 * i] * bind[j] + r[3 * i + 1] * bind[4 + j] + r[3 * i + 2] * bind[8 + j]
        out[9 + i] = r[3 * i] * bind[3] + r[3 * i + 1] * bind[7] + r[3 * i + 2] * bind[11] + t[i]
    return tuple(out)


def _child_offset(b, t):
    """An attachment's (weapon's) own bone offset as the game lays it on (pose with a child skeleton:
    'translation on bones used for attachments does not seem to be in the correct coordinate system')."""
    if b == 1:
        return (-t[2], t[1], t[0])
    return (-t[0], t[2], t[1])


def pose_mesh(mesh, pose, skel, attached=()):
    """A Medieval II mesh in an animation's frame (a Pose) on its skeleton (animations.Skeleton) as the game skins
    it: every bone placed from its parent by the frame's turn and offset (its base pose where the frame has none),
    each point taken by its two bones' binds and frame places, by its weights. None when the mesh has no bones or
    the animation has fewer bones than the skeleton. attached [(Skeleton, Pose or None)]: the weapons' and the
    shield's own skeletons (the model's skeleton_attachment lines) in their frame of the same move - each hangs on the
    man's bone its first bone names (a bow in the left hand) and its other bones move as their own animation says (a
    javelin turned point first for the throw; without one it stays as the hand holds it)."""
    n = len(skel)
    if not mesh.skin or len(pose.rotations) < n:
        return None
    rot, where = _world(pose.rotations, skel.offsets(pose.offsets), skel.parents)
    table = [_palette(rot[b], where[b], skel.binds[b]) for b in range(n)]
    sks = [a for a, _ in attached]
    rig = _rig(mesh, skel, sks)
    worlds = {}
    for k, ai, b in rig.extra:
        a, ap = attached[ai]
        if ai not in worlds:
            h = skel.bone(a.names[0])
            ar, aw = [rot[h]], [where[h]]                   # its first bone is the hand: where the man has it
            for c in range(1, len(a)):
                q = ap.rotations[c] if ap is not None and c < len(ap.rotations) else (0.0, 0.0, 0.0, 1.0)
                t = ap.offsets[c] if ap is not None and c < len(ap.offsets) else None
                t = _child_offset(c, t) if t is not None else a.rest[c]
                par = a.parents[c]
                o = _qrot(ar[par], t)
                aw.append(tuple(aw[par][i] + o[i] for i in range(3)))
                ar.append(_qmul(ar[par], q))
            worlds[ai] = (ar, aw)
        ar, aw = worlds[ai]
        table.append(_palette(ar[b], aw[b], a.binds[b]))
    if _fast is not None and not getattr(mesh, "pure", False):
        out = _fast.pose(mesh, rig, table)
    else:
        out = []
        for v, s0, s1, p, r in zip(mesh.positions, rig.i0, rig.i1, rig.p0, rig.p1):
            x, y, z = v
            a = table[s0]
            if r <= 0:
                out.append((a[0] * x + a[1] * y + a[2] * z + a[9], a[3] * x + a[4] * y + a[5] * z + a[10],
                            a[6] * x + a[7] * y + a[8] * z + a[11]))
                continue
            c = table[s1]
            # the turns blend by the shares, the shift is the first bone's whole (the game's skin)
            out.append((p * (a[0] * x + a[1] * y + a[2] * z) + r * (c[0] * x + c[1] * y + c[2] * z) + a[9],
                        p * (a[3] * x + a[4] * y + a[5] * z) + r * (c[3] * x + c[4] * y + c[5] * z) + a[10],
                        p * (a[6] * x + a[7] * y + a[8] * z) + r * (c[6] * x + c[7] * y + c[8] * z) + a[11]))
    m = Mesh(mesh.groups, out, mesh.uvs)
    m.one_texture, m.texture_ref, m.skin, m.parents = mesh.one_texture, mesh.texture_ref, mesh.skin, mesh.parents
    m.bone_names, m.bone_aliases = mesh.bone_names, getattr(mesh, "bone_aliases", {})
    m.joints, m.turns = where, rot
    return m


def _world(rotations, offsets, parents):
    from .animations import world
    return world(parents, rotations, offsets)


_CACHE = {}
_BYTES = {}


def read_posed(path, pose):
    """A Rome .cas in an animation's frame (a Pose) - the file's bytes kept while it is unchanged."""
    k = os.path.normcase(os.path.abspath(path))
    stamp = os.path.getmtime(path)
    if k not in _BYTES or _BYTES[k][0] != stamp:
        with open(path, "rb") as fh:
            _BYTES[k] = (stamp, fh.read())
        while len(_BYTES) > 8:
            _BYTES.pop(next(iter(_BYTES)))
    m = read_cas(_BYTES[k][1], pose.full_size() if isinstance(pose, Pose) else pose)
    m.texture_ref = read_file(path).texture_ref
    return m


def read_file(path, pose="t"):
    """read() of a file (.mesh or Rome's .cas, in that pose), kept while the file is unchanged. A .cas names its
    texture beside itself: textures/x.tga of its own folder (models_unit, models_engine, models_strat ...)."""
    key = (os.path.normcase(os.path.abspath(path)), pose)
    stamp = os.path.getmtime(path)
    if key not in _CACHE or _CACHE[key][0] != stamp:
        with open(path, "rb") as fh:
            data = fh.read()
        if path.lower().endswith(".cas"):
            m = read_cas(data, pose)
            folder = os.path.basename(os.path.dirname(path))
            if getattr(m, "texture_name", None) and folder:
                m.texture_ref = "data/%s/%s" % (folder, m.texture_name)
        else:
            m = read(data)
        _CACHE[key] = (stamp, m)
        while len(_CACHE) > 24:
            _CACHE.pop(next(iter(_CACHE)))
    return _CACHE[key][1]


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------
_SAMPLERS = {}
_COLOURS = {}
_COMBINED = {}
_RGB = {}


def _rgb(img, big=None):
    """The picture in RGB (no larger than `big` across), kept while the picture lives - the play draws the same
    textures many times a second."""
    if img is None:
        return None
    key = (id(img), big)
    got = _RGB.get(key)
    if got is None or got[0] is not img:
        out = img.convert("RGB")
        if big and max(out.size) > big:
            out = out.resize((big, big * out.size[1] // out.size[0]))
        _RGB[key] = got = (img, out)
        while len(_RGB) > 16:
            _RGB.pop(next(iter(_RGB)))
    return got[1]


def _sampler(img, side=256):
    """A fast colour lookup (u, v) -> (r, g, b) on a small copy of a texture (made once per picture)."""
    if img is None:
        return None
    got = _SAMPLERS.get(id(img))
    if got is not None and got[0] is img:
        return got[1]
    small = img.convert("RGB").resize((side, side))
    px = small.load()
    top = side - 1

    def get(u, v):
        return px[min(top, max(0, int(u * top))), int((v % 1.0) * top)]
    _SAMPLERS[id(img)] = (img, get)
    while len(_SAMPLERS) > 16:
        _SAMPLERS.pop(next(iter(_SAMPLERS)))
    return get


def _affine(src, dst):
    """Pillow AFFINE data taking output points dst to input points src (3 each), or None when flat."""
    (x0, y0), (x1, y1), (x2, y2) = dst
    det = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    if abs(det) < 1e-9:
        return None
    out = []
    for k in range(2):
        s0, s1, s2 = src[0][k], src[1][k], src[2][k]
        a = ((s1 - s0) * (y2 - y0) - (s2 - s0) * (y1 - y0)) / det
        b = ((s2 - s0) * (x1 - x0) - (s1 - s0) * (x2 - x0)) / det
        out += [a, b, s0 - a * x0 - b * y0]
    return tuple(out)


def whole_picture(mesh):
    """True when the mesh's own parts (not its weapons) lay their u past the middle of the picture - a Medieval II
    mount: the horse takes its whole texture, not the man's half of it (a tester: horses shown half white)."""
    if mesh.one_texture or not mesh.uvs:
        return mesh.one_texture
    us = [mesh.uvs[i][0] for g in mesh.groups if not g.name.lower().startswith(WEAPON_PARTS) for i in g.tris
          if i < len(mesh.uvs)]
    return bool(us) and max(us) > 0.55


def one_picture(groups):
    """Copies of groups drawn with their uv over one picture (render: Group.one)."""
    out = []
    for g in groups:
        h = Group(g.name, g.material, g.tris, g.attachment)
        h.pic, h.one = getattr(g, "pic", 0), True
        out.append(h)
    return out


def combine(rider, rider_groups, mount, mount_groups, mount_one=None, seat=None, turn=0.0):
    """One Mesh of a rider and his mount. seat None: standing side by side, as the files keep them (the T pose:
    the game seats the rider and bends his legs with its animations - a seat drawn here only looked wrong): their
    lowest points on one ground, the rider beside the mount's middle, a little apart. seat (x, y, z): the rider in a
    riding animation's frame, his pelvis put there (the mount's saddle in the same frame + descr_mount's
    rider_offset - seat_of), turned by `turn` (radians round the up axis, round his pelvis: the saddle's heading -
    seat_turn). The mount's groups take pictures 2 and 3 (render's `more`); mount_one: its uv over one picture (a
    mount with no attachment texture)."""
    if seat is not None:
        dx, dy, dz = seat
    else:
        RP = [rider.positions[i] for g in rider_groups for i in g.tris] or rider.positions or [(0.0, 0.0, 0.0)]
        MP = [mount.positions[i] for g in mount_groups for i in g.tris] or mount.positions or [(0.0, 0.0, 0.0)]
        dx = max(p[0] for p in MP) - min(p[0] for p in RP) + 0.15
        dy = min(p[1] for p in MP) - min(p[1] for p in RP)
        dz = (min(p[2] for p in MP) + max(p[2] for p in MP)) / 2 - (min(p[2] for p in RP) + max(p[2] for p in RP)) / 2
    c, s_ = math.cos(turn), math.sin(turn)
    px, _, pz = rider.joints[_root(rider)] if turn and rider.joints else (0.0, 0.0, 0.0)
    if _fast is not None:
        r = rider.arr
        if turn:
            r = r.copy()
            x, z = r[:, 0] - px, r[:, 2] - pz
            r[:, 0], r[:, 2] = x * c + z * s_ + px, -x * s_ + z * c + pz
        pos = _fast.np.concatenate([r + (dx, dy, dz), mount.arr])
    else:
        pts = rider.positions
        if turn:
            pts = [((x - px) * c + (z - pz) * s_ + px, y, -(x - px) * s_ + (z - pz) * c + pz) for x, y, z in pts]
        pos = [(x + dx, y + dy, z + dz) for x, y, z in pts] + list(mount.positions)
    n = rider.count
    # the parts and the u v are the same at every frame of a play: made once (render keeps its colours by them)
    key = (id(rider.uvs), id(mount.uvs), tuple(id(g) for g in rider_groups), tuple(id(g) for g in mount_groups),
           n, mount.count, rider.one_texture, mount.one_texture, mount_one)
    got = _COMBINED.get(key)
    if got is None or got[0] is not rider.uvs or got[1] is not mount.uvs:
        ru = rider.uvs or [(0.0, 0.0)] * rider.count
        mu = mount.uvs or [(0.0, 0.0)] * mount.count
        groups = []
        for g in rider_groups:
            h = Group(g.name, g.material, g.tris, g.attachment)
            h.pic, h.one = 0, rider.one_texture
            groups.append(h)
        for g in mount_groups:
            h = Group(g.name, g.material, [i + n for i in g.tris], g.attachment)
            h.pic, h.one = 2, mount.one_texture if mount_one is None else mount_one
            groups.append(h)
        got = _COMBINED[key] = (rider.uvs, mount.uvs, groups, ru + mu, rider_groups, mount_groups)
        while len(_COMBINED) > 8:
            _COMBINED.pop(next(iter(_COMBINED)))
    groups = got[2]
    out = Mesh(groups, pos, got[3])
    out.texture_ref = rider.texture_ref
    return out


def assemble(pieces):
    """One Mesh put together from pieces [(mesh, groups, (dx, dy, dz), picture number, one texture)]: each piece
    moved by its offset, its groups taking that picture of render's (0 / 1: the man, 2 / 3, 4 / 5 ...: more)."""
    pos, uvs, groups = [], [], []
    for mesh, gs, (dx, dy, dz), pic, one in pieces:
        n = len(pos)
        pos.extend((x + dx, y + dy, z + dz) for x, y, z in mesh.positions)
        uvs.extend(mesh.uvs or [(0.0, 0.0)] * mesh.count)
        for g in gs:
            h = Group(g.name, g.material, [i + n for i in g.tris], g.attachment)
            h.pic, h.one = pic, one
            groups.append(h)
    out = Mesh(groups, pos, uvs)
    out.one_texture = True
    return out


def seat_of(rider, mount, rider_offset=(0.0, 0.0, 0.0)):
    """Where a posed rider goes on his posed mount (pose_mesh of both, the same animation key and frame): his
    pelvis (which the riding animations keep at nought) on the mount's saddle bone, moved by descr_mount's
    rider_offset (x, up, forward) - seen right on a mailed knight's horse (0, 0.38, 0.70): without the forward part
    he sat on its rump, without the up part sunk into it. The offset turns with the saddle (a rearing horse's back
    slopes up: an unturned offset sank him into it - the user), the rider himself is only moved, never turned with
    it (a horse falling dead turned him head down). None when either is not posed."""
    if not rider.joints or not mount.joints:
        return None
    s, p = mount.joints[_root(mount)], rider.joints[_root(rider)]
    o = _qrot(mount.turns[_root(mount)], rider_offset) if mount.turns else tuple(rider_offset)
    return tuple(s[k] + o[k] - p[k] for k in range(3))


def _root(mesh):
    """The bone a rider sits with / a mount carries him on: Medieval II's first (the pelvis, the saddle); Rome's
    .cas second (bone 0 is its Scene Root; descr_mount: 'relative to horse or camel root node')."""
    return 1 if mesh.one_texture and mesh.joints and len(mesh.joints) > 1 else 0


def seat_turn(mount):
    """The heading of a posed mount's saddle (radians round the up axis): a turning horse carries its rider round
    with it (the rider's own turning animations keep his pelvis facing ahead - he stayed facing ahead while his horse
    turned, the user). Only the heading: the saddle's tilts are the rider's own animation's business (turned with
    them, a horse falling dead turned him head down)."""
    if not mount.turns:
        return 0.0
    f = _qrot(mount.turns[_root(mount)], (0.0, 0.0, 1.0))
    return math.atan2(f[0], f[2])


def chariot(crew, crew_groups, car, horse, horses, riders):
    """A Rome chariot as the game sets it: the car (picture 2) on the ground, its horses (picture 4) at the
    horse_offset places (x, z: in front of it), its crew (the man, picture 0) at the rider_offset places (x, y, z
    from the car's root) - the game's own numbers from descr_mount.txt."""
    cg = car.shown(0, True)
    wheels = [g for g in cg if "wheel" in g.name.lower()] or cg
    ground = -min(car.positions[i][1] for g in wheels for i in g.tris)
    pieces = [(car, cg, (0.0, ground, 0.0), 2, True)]
    if horse is not None:
        hg = horse.shown(0, True)
        hy = -min(horse.positions[i][1] for g in hg for i in g.tris)
        for x, z in horses:
            pieces.append((horse, hg, (x, hy, z), 4, True))
    cy = -min(crew.positions[i][1] for g in crew_groups for i in g.tris)
    for x, y, z in riders:
        pieces.append((crew, crew_groups, (x, ground + y + cy - 0.0, z), 0, crew.one_texture))
    return assemble(pieces)


def crewed(crew, crew_groups, mount, mount_groups, offsets, root_height=None, seats=None, turn=0.0, mount_one=None):
    """A mount with its WHOLE crew on it (an elephant: one man at each of descr_mount's rider_offset places): the
    mount (pictures 2 / 3) and a copy of the crew man (pictures 0 / 1) per place. seats [(x, y, z)]: the riders'
    moves to their places when both are posed (seat_of per offset), each turned by `turn` round his pelvis; else
    the mount stands on the ground and each man's pelvis goes to its root node + the offset: its file's nought when
    the file is made round it (Medieval II's .mesh: the elephant's feet 2.8 below), else root_height above the ground
    (descr_mount's root_node_height - Rome), else its root bone. A man's pelvis: his root bone, his
    file's nought when made round it (Medieval II), else half way up. mount_one: the mount's uv over one picture."""
    MP = [mount.positions[i] for g in mount_groups for i in g.tris] or mount.positions or [(0.0, 0.0, 0.0)]
    one = mount.one_texture if mount_one is None else mount_one
    pieces = []
    if seats is None:
        my = -min(p[1] for p in MP)
        CP = [crew.positions[i] for g in crew_groups for i in g.tris] or crew.positions or [(0.0, 0.0, 0.0)]
        lo, hi = min(p[1] for p in CP), max(p[1] for p in CP)
        if crew.joints:
            px, py, pz = crew.joints[_root(crew)]
        elif lo < -0.3 < 0.3 < hi:              # made round his pelvis
            px, py, pz = 0.0, 0.0, 0.0
        else:                                   # no bones read: the pelvis about half way up the man
            px, py, pz = 0.0, lo + 0.53 * (hi - lo), 0.0
        if my > 0.5:                            # made round its root node (Medieval II)
            rx, ry, rz = 0.0, my, 0.0
        elif root_height is not None:           # Rome: the game holds the root node that high (heads over the tower)
            rx, ry, rz = 0.0, root_height, 0.0
        elif mount.joints and len(mount.joints) > 1:
            rx, ry, rz = mount.joints[_root(mount)]
            ry += my
        else:
            rx, ry, rz = 0.0, max(p[1] for p in MP) + my, 0.0
        seats = [(rx + x - px, ry + y - py, rz + z - pz) for x, y, z in offsets]
        pieces.append((mount, mount_groups, (0.0, my, 0.0), 2, one))
    else:
        pieces.append((mount, mount_groups, (0.0, 0.0, 0.0), 2, one))
    man = crew
    if turn and crew.joints:
        c, s_ = math.cos(turn), math.sin(turn)
        px, _, pz = crew.joints[_root(crew)]
        man = Mesh(crew.groups, [((x - px) * c + (z - pz) * s_ + px, y, -(x - px) * s_ + (z - pz) * c + pz)
                                 for x, y, z in crew.positions], crew.uvs)
        man.one_texture = crew.one_texture
    for at in seats:
        pieces.append((man, crew_groups, at, 0, crew.one_texture))
    out = assemble(pieces)
    out.texture_ref = crew.texture_ref
    return out


def frame_of(mesh, groups):
    """(middle, radius) the view is sized and centred on for these groups - kept by the 3D window while an animation
    plays (the user: 'the camera jerks while the animation plays' - each frame was fitted anew)."""
    used = sorted({i for g in groups for i in g.tris})
    if not used:
        return None
    P = mesh.positions
    lo = [min(P[i][k] for i in used) for k in range(3)]
    hi = [max(P[i][k] for i in used) for k in range(3)]
    c = tuple((lo[k] + hi[k]) / 2 for k in range(3))
    return c, max(math.sqrt(sum((P[i][k] - c[k]) ** 2 for k in range(3))) for i in used) or 1.0


def gpu_ok():
    """True when View in 3D can be drawn by the graphics card (NumPy and OpenGL 3.3 there)."""
    if _fast is None:
        return False
    try:
        from . import glmesh
        return glmesh.available()
    except ImportError:
        return False


def render(mesh, size=(360, 440), yaw=35.0, pitch=8.0, zoom=1.0, texture=None, attach=None, groups=None,
           quality=2, background=BACK, textured=True, more=None, fit=None, frame=None, pan=(0.0, 0.0), gpu=False):
    """The mesh drawn as a Pillow picture, turned by yaw (round the up axis) and pitch (degrees) and lit from the
    upper left. textured: the pictures laid on every triangle (a still picture); else one colour per triangle
    (quick, for turning it with the mouse). texture = the man's picture, attach = weapons and shields; a part
    without its picture is plain grey. quality 2 draws twice as big and shrinks it (smooth edges). The game's
    space is left-handed, so x is mirrored to show the man as he stands in the game. fit: the groups the view is
    sized and centred on (default the ones drawn) - two drawings of other parts then lie on each other; frame:
    (middle, radius) given (frame_of) - the view stays put while the model moves; pan: (x, y) the picture shifted, in
    pixels of size (the right mouse button's drag). gpu: drawn by the graphics card when it gives OpenGL 3.3
    (glmesh - the View in 3D window; the same picture as the NumPy drawing, filled faster), else as before."""
    from PIL import Image, ImageChops, ImageDraw
    groups = groups if groups is not None else mesh.shown()
    W, H = size[0] * quality, size[1] * quality
    if _fast is not None and not getattr(mesh, "pure", False):
        pics = {0: texture, 1: attach}
        pics.update(more or {})
        arr = None
        if gpu and gpu_ok():
            try:
                from . import glmesh
                arr = glmesh.draw(mesh, groups, fit, W, H, yaw, pitch, zoom, pics, textured, background, LIGHT,
                                  PLAIN, frame, (pan[0] * quality, pan[1] * quality))
            except Exception:                   # the card failed: the NumPy drawing, never a crash
                arr = None
        if arr is None:
            arr = _fast.draw(mesh, groups, fit, W, H, yaw, pitch, zoom, pics, textured, background, LIGHT, PLAIN,
                             frame, (pan[0] * quality, pan[1] * quality))
        img = Image.fromarray(arr, "RGB")
        return img.reduce(quality) if quality > 1 else img      # each 2 x 2 averaged: the smooth edges
    img = Image.new("RGB", (W, H), background)
    used = sorted({i for g in groups for i in g.tris})
    if not used:
        return img.resize(size) if quality > 1 else img
    P = mesh.positions
    c, radius = frame or (frame_of(mesh, fit) if fit else None) or frame_of(mesh, groups)
    scale = zoom * 0.95 * min(W, H) / (2 * radius)
    ox, oy = W / 2 + pan[0] * quality, H / 2 + pan[1] * quality
    cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    view = {}
    for i in used:
        x, y, z = c[0] - P[i][0], P[i][1] - c[1], P[i][2] - c[2]        # x mirrored: left-handed to right-handed
        x, z = x * cy + z * sy, -x * sy + z * cy                    # yaw
        y, z = y * cp - z * sp, y * sp + z * cp                    # pitch
        view[i] = (ox + x * scale, oy - y * scale, z)
    L = LIGHT
    ln = math.sqrt(sum(a * a for a in L))
    L = [a / ln for a in L]
    big = 512 if textured else None
    pics = {0: _rgb(texture, big), 1: _rgb(attach, big)}
    for k, im in (more or {}).items():                   # a mount's texture (2) and attachment (3)
        pics[k] = _rgb(im, big)
    getters = {k: _sampler(im) for k, im in pics.items()}
    uvs = mesh.uvs
    tris = []
    for gi, g in enumerate(groups):
        t = g.tris
        base, one = getattr(g, "pic", 0), getattr(g, "one", mesh.one_texture)
        for j in range(0, len(t) - 2, 3):
            a, b, e = view[t[j]], view[t[j + 1]], view[t[j + 2]]
            # screen y runs down, and x was mirrored: the outward side is the one turning clockwise on screen
            ux, uy, uz = b[0] - a[0], a[1] - b[1], b[2] - a[2]
            vx, vy, vz = e[0] - a[0], a[1] - e[1], e[2] - a[2]
            nx, ny, nz = -(uy * vz - uz * vy), -(uz * vx - ux * vz), -(ux * vy - uy * vx)
            if nz <= 0:                                           # facing away (the game does not draw it either)
                continue
            n = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            shade = 0.32 + 0.68 * max(0.0, (nx * L[0] + ny * L[1] + nz * L[2]) / n)
            half, src = 0, None
            if uvs:
                ua, ub, uc = uvs[t[j]], uvs[t[j + 1]], uvs[t[j + 2]]
                if one:
                    src = [(q[0], q[1]) for q in (ua, ub, uc)]
                else:
                    half = 1 if (ua[0] + ub[0] + uc[0]) / 3 >= 0.5 else 0      # which of the two pictures
                    src = [(q[0] * 2 - half, q[1]) for q in (ua, ub, uc)]
                half += base
            tris.append((a[2] + b[2] + e[2], ((a[0], a[1]), (b[0], b[1]), (e[0], e[1])), shade, half, src, (gi, j)))
    tris.sort(key=lambda x: x[0])
    draw = ImageDraw.Draw(img)
    if not textured:
        # a triangle's colour from its texture does not change with the pose: worked out once per model and
        # pictures (the play draws the same man many times a second)
        key = (id(mesh.uvs), tuple(id(g) for g in groups), tuple(sorted((k, id(v)) for k, v in pics.items())))
        cache = _COLOURS.get(key)
        if cache is None or cache[0] is not mesh.uvs:
            cache = _COLOURS[key] = (mesh.uvs, {})
            while len(_COLOURS) > 8:
                _COLOURS.pop(next(iter(_COLOURS)))
        known = cache[1]
        for _, pts, shade, half, src, at in tris:
            col = known.get(at)
            if col is None:
                get = getters.get(half)
                col = PLAIN
                if get and src:
                    mu, mv = sum(q[0] for q in src) / 3, sum(q[1] for q in src) / 3
                    cols = [get(mu, mv)] + [get((mu * 2 + q[0]) / 3, (mv * 2 + q[1]) / 3) for q in src]
                    col = tuple(sum(cc[k] for cc in cols) // 4 for k in range(3))
                known[at] = col
            col = (min(255, int(col[0] * shade)), min(255, int(col[1] * shade)), min(255, int(col[2] * shade)))
            draw.polygon(pts, fill=col, outline=col)
    else:
        light = Image.new("L", (W, H), 255)
        ldraw = ImageDraw.Draw(light)
        cover = Image.new("L", (W, H), 0)
        cdraw = ImageDraw.Draw(cover)
        # the alpha test (as fastmesh): a texture point below CUT is not drawn - round shields cut out of squares
        alphas = {}
        for k, im in pics.items():
            src_im = texture if k == 0 else attach if k == 1 else (more or {}).get(k)
            if im is not None and src_im is not None and (src_im.mode in ("RGBA", "LA", "PA")):
                a = src_im.getchannel("A") if src_im.mode != "PA" else src_im.convert("RGBA").getchannel("A")
                if a.getextrema()[0] < CUT:
                    alphas[k] = a.resize(im.size) if a.size != im.size else a
        for _, pts, shade, half, src, _at in tris:
            pic = pics.get(half)
            x0, y0 = int(min(p[0] for p in pts)), int(min(p[1] for p in pts))
            x1, y1 = int(max(p[0] for p in pts)) + 2, int(max(p[1] for p in pts)) + 2
            data = None
            if pic is not None and src:
                pw, ph = pic.size
                data = _affine([(q[0] * pw, q[1] * ph) for q in src], [(p[0] - x0, p[1] - y0) for p in pts])
            if data is None:
                draw.polygon(pts, fill=PLAIN if pic is None or not src else getters[half](
                    sum(q[0] for q in src) / 3, sum(q[1] for q in src) / 3), outline=None)
            else:
                patch = pic.transform((x1 - x0, y1 - y0), Image.AFFINE, data, resample=Image.BILINEAR)
                mask = Image.new("L", (x1 - x0, y1 - y0), 0)
                ImageDraw.Draw(mask).polygon([(p[0] - x0, p[1] - y0) for p in pts], fill=255, outline=255)
                if half in alphas:
                    held = alphas[half].transform((x1 - x0, y1 - y0), Image.AFFINE, data, resample=Image.NEAREST)
                    mask = ImageChops.multiply(mask, held.point(lambda v: 255 if v >= CUT else 0))
                    img.paste(patch, (x0, y0), mask)
                    light.paste(int(255 * shade), (x0, y0, x1, y1), mask)
                    cover.paste(255, (x0, y0, x1, y1), mask)
                    continue
                img.paste(patch, (x0, y0), mask)
            ldraw.polygon(pts, fill=int(255 * shade), outline=int(255 * shade))
            cdraw.polygon(pts, fill=255, outline=255)
        img = ImageChops.multiply(img, Image.merge("RGB", (light,) * 3))
        bg = Image.new("RGB", (W, H), background)
        img = Image.composite(img, bg, cover)
    if quality > 1:
        img = img.resize(size, Image.LANCZOS)
    return img


def on_disk(mod, rel):
    """(data-relative path, absolute path) of a model file: the mod's, else the game's own data folder (a mod
    folder keeps only what it changes), or None."""
    import types
    from .packs import _on_disk
    from .campaignrules import game_data
    if not rel:
        return None
    got = _on_disk(mod, rel)
    base = None if got else game_data(mod)
    return got or (_on_disk(types.SimpleNamespace(data=base), rel) if base else None)


def mesh_path(mod, rel):
    """The mesh file on disk (the mod's, else the game's), or None."""
    got = on_disk(mod, rel)
    return got[1] if got else None
