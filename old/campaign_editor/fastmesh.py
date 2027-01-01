# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The 3D view's heavy work on NumPy arrays (the user: 'move it to NumPy - 20-30 MB more is nothing'):
posing a Medieval II mesh on its bones and drawing a model with its textures. meshview calls these when NumPy is
there and keeps its own pure-Python ways when it is not (a Python without NumPy, the tests' second run).

pose(): every point moved by its bones' matrices at once (one gather + a matrix product per bone weight) instead of
a Python loop over 5 000 points. draw(): a small rasteriser - every front-facing triangle's pixels found from its
box, kept when inside (half a pixel's leeway at each edge, as the old outlined polygons, so no seams show), the
nearest one per pixel kept (a depth buffer: no painter's sorting mistakes), its texture point found from the
corners' u v and the pixel's place in the triangle, shaded by the triangle's light. A still picture used to lay a
Pillow affine copy of the texture per triangle (5 000 small pictures a frame): this draws the same in one go, fast
enough for the full texture while an animation plays (measured: a pure-NumPy rasteriser was slower than Pillow's
own polygon filling - Pillow fills, NumPy colours)."""

import math

import numpy as np



# ---------------------------------------------------------------------------
# Posing
# ---------------------------------------------------------------------------
def _static(mesh, rig):
    """The mesh's points and its rig's slots and shares as arrays, made once per mesh and rig."""
    got = getattr(mesh, "_np", None)
    if got is None or got[0] is not mesh.arr or got[1] is not rig:
        got = (mesh.arr, rig, mesh.arr, np.asarray(rig.i0, dtype=np.int64), np.asarray(rig.i1, dtype=np.int64),
               np.asarray(rig.p0, dtype=np.float64)[:, None], np.asarray(rig.p1, dtype=np.float64)[:, None])
        mesh._np = got
    return got[2:]


def pose(mesh, rig, table):
    """The posed points: meshview.pose_mesh's skin on arrays - each point by its two palette slots (rig: meshview
    _Rig) and their shares (turns blended, the first slot's shift whole); table [12 floats a slot (3 x 3 row by row, then the shift)]."""
    P, i0, i1, p, r = _static(mesh, rig)
    T = np.asarray(table, dtype=np.float64)
    M, t = T[:, :9].reshape(-1, 3, 3), T[:, 9:]
    # as the game skins: the turns blend by the shares, the first bone's shift is added whole
    return p * np.einsum("nij,nj->ni", M[i0], P) + r * np.einsum("nij,nj->ni", M[i1], P) + t[i0]


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------
_PICS = {}


def _pic(img):
    """A picture as an (h, w, 3) array, kept while the picture lives."""
    got = _PICS.get(id(img))
    if got is None or got[0] is not img:
        got = _PICS[id(img)] = (img, np.asarray(img.convert("RGB"), dtype=np.uint8))
        while len(_PICS) > 16:
            _PICS.pop(next(iter(_PICS)))
    return got[1]


_ALPHA = {}
CUT = 128                   # a texture point below this alpha is not drawn: the games' alpha test (round shields)


def _see_through(img):
    """The picture's alpha as an (h, w) array when some of it is cut out (below CUT), else None - kept while the
    picture lives. Both games cut shields, fur and feathers out of square texture pieces so (Rome's unit textures,
    Medieval II's .texture): drawn whole, a round shield showed as a square with its picture (a tester's card)."""
    got = _ALPHA.get(id(img))
    if got is None or got[0] is not img:
        a = None
        if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info:
            arr = np.asarray(img.convert("RGBA"), dtype=np.uint8)[:, :, 3]
            a = arr if (arr < CUT).any() else None
        got = _ALPHA[id(img)] = (img, a)
        while len(_ALPHA) > 16:
            _ALPHA.pop(next(iter(_ALPHA)))
    return got[1]


_UVS = {}


def _uv(uvs):
    """The u v list as an array, kept while the list lives (the same at every frame of a play)."""
    if not uvs:
        return None
    got = _UVS.get(id(uvs))
    if got is None or got[0] is not uvs:
        got = _UVS[id(uvs)] = (uvs, np.asarray(uvs, dtype=np.float64).reshape(-1, 2))
        while len(_UVS) > 16:
            _UVS.pop(next(iter(_UVS)))
    return got[1]


_TRIS = {}


def _triangles(mesh, groups):
    """(corners (m, 3) point numbers, picture of each, one-texture flag of each) for the groups drawn - made once
    per set of parts (the same at every frame of a play)."""
    key = (tuple(id(g) for g in groups), mesh.one_texture)
    got = _TRIS.get(key)
    if got is not None and all(a is b for a, b in zip(got[0], groups)):
        return got[1]
    got = _TRIS[key] = (list(groups), _make_triangles(mesh, groups))
    while len(_TRIS) > 16:
        _TRIS.pop(next(iter(_TRIS)))
    return got[1]


def _make_triangles(mesh, groups):
    tris, pic, one = [], [], []
    for g in groups:
        t = np.asarray(g.tris, dtype=np.int64)
        k = len(t) // 3
        if not k:
            continue
        tris.append(t[:3 * k].reshape(k, 3))
        pic.append(np.full(k, getattr(g, "pic", 0), dtype=np.int64))
        one.append(np.full(k, bool(getattr(g, "one", mesh.one_texture))))
    if not tris:
        return None
    return np.concatenate(tris), np.concatenate(pic), np.concatenate(one)


def screen(mesh, groups, fit, W, H, yaw, pitch, zoom, light, frame=None, pan=(0.0, 0.0)):
    """The drawn parts on the picture - the one place both drawings (here and glmesh, on the graphics card) take
    them from: (corners (m, 3), picture of each, one-texture flag of each, x, y on the picture and depth of every
    point (bigger nearer), each triangle's light, the front-facing triangles far to near) or None."""
    tri = _triangles(mesh, groups)
    if tri is None:
        return None
    T, base, one = tri
    P = mesh.arr
    used = np.unique(T)
    ft = _triangles(mesh, fit) if fit else None
    sized = np.unique(ft[0]) if ft is not None else used
    if not len(sized):
        sized = used
    if frame is not None:                       # kept by the window while an animation plays (meshview.frame_of)
        c, radius = np.asarray(frame[0], dtype=np.float64), float(frame[1])
    else:
        S = P[sized]
        c = (S.min(axis=0) + S.max(axis=0)) / 2
        radius = float(np.sqrt(((S - c) ** 2).sum(axis=1)).max()) or 1.0
    scale = zoom * 0.95 * min(W, H) / (2 * radius)
    cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    x, y, z = c[0] - P[:, 0], P[:, 1] - c[1], P[:, 2] - c[2]        # x mirrored: left-handed to right-handed
    x, z = x * cy + z * sy, -x * sy + z * cy
    y, z = y * cp - z * sp, y * sp + z * cp
    sx, sy_, sz = W / 2 + pan[0] + x * scale, H / 2 + pan[1] - y * scale, z
    A, B, C = T[:, 0], T[:, 1], T[:, 2]
    ux, uy, uz = sx[B] - sx[A], sy_[A] - sy_[B], sz[B] - sz[A]
    vx, vy, vz = sx[C] - sx[A], sy_[A] - sy_[C], sz[C] - sz[A]
    nx, ny, nz = -(uy * vz - uz * vy), -(uz * vx - ux * vz), -(ux * vy - uy * vx)
    nl = np.sqrt(nx * nx + ny * ny + nz * nz)
    nl[nl == 0] = 1.0
    L = np.asarray(light, dtype=np.float64)
    L = L / np.sqrt((L * L).sum())
    shade = 0.32 + 0.68 * np.maximum(0.0, (nx * L[0] + ny * L[1] + nz * L[2]) / nl)
    keep = np.nonzero(nz > 0)[0]                         # facing away: not drawn (the game does not either)
    keep = keep[np.argsort(sz[A[keep]] + sz[B[keep]] + sz[C[keep]], kind="stable")]     # far first
    return T, base, one, sx, sy_, sz, shade, keep


def tex_coords(mesh, T, base, one):
    """(u, v of each triangle's corners (m, 3) each, picture of each) - two textures side by side unless the group
    has one - or None without u v."""
    uvs = _uv(mesh.uvs)
    if uvs is None:
        return None
    U = uvs[T][:, :, 0]
    V = uvs[T][:, :, 1]
    half = np.where(one, 0, (U.mean(axis=1) >= 0.5).astype(np.int64))
    U = np.where(one[:, None], U, U * 2 - half[:, None])
    return U, V, base + half


def flat_colours(arrays, U, V, pic, plain, count):
    """One colour per triangle (its texture's colour at the middle and toward the corners) - the quick look."""
    colour = np.empty((count, 3), dtype=np.float64)
    colour[:] = plain
    for k, arr in arrays.items():
        sel = np.nonzero(pic == k)[0]
        if arr is None or not len(sel):
            continue
        mu, mv = U[sel].mean(axis=1), V[sel].mean(axis=1)
        acc = _sample(arr, mu, mv).astype(np.float64)
        for j in range(3):
            acc += _sample(arr, (mu * 2 + U[sel, j]) / 3, (mv * 2 + V[sel, j]) / 3)
        colour[sel] = acc / 4
    return colour


def draw(mesh, groups, fit, W, H, yaw, pitch, zoom, pics, textured, background, light, plain, frame=None,
         pan=(0.0, 0.0)):
    """The model drawn as an (H, W, 3) uint8 array; pics {picture number: PIL picture or None} (0 / 1 the man's
    texture and attachment, 2 / 3 a mount's ...). textured False: one colour per triangle (its texture's colour at
    the middle and the corners, as the quick look always was). glmesh.draw does the same on the graphics card.

    Pillow fills the front-facing triangles far to near with their numbers (a 'which triangle is seen here' map,
    each outlined so no seams show - as the old drawing); then every seen pixel at once: its place inside its
    triangle, the texture's colour there, the triangle's light."""
    from PIL import Image, ImageDraw
    out = np.empty((H, W, 3), dtype=np.uint8)
    out[:] = background
    got = screen(mesh, groups, fit, W, H, yaw, pitch, zoom, light, frame, pan)
    if got is None:
        return out
    T, base, one, sx, sy_, sz, shade, keep = got
    if not len(keep):
        return out
    A, B, C = T[:, 0], T[:, 1], T[:, 2]
    X = np.stack([sx[A], sx[B], sx[C]], axis=1)
    Y = np.stack([sy_[A], sy_[B], sy_[C]], axis=1)

    def seen_map(drawn):
        """Which triangle is seen at each pixel (its number + 1, 0 = none), the triangles filled far to near."""
        seen = Image.new("I", (W, H), 0)
        dr = ImageDraw.Draw(seen)
        corners = np.stack([X[drawn], Y[drawn]], axis=2).tolist()
        for t, pts in zip((drawn + 1).tolist(), corners):
            dr.polygon([tuple(p) for p in pts], fill=t, outline=t)
        return np.asarray(seen, dtype=np.int64)
    ids = seen_map(keep)
    py, px = np.nonzero(ids)
    if not len(px):
        return out
    t = ids[py, px] - 1
    arrays = {k: (_pic(im) if im is not None else None) for k, im in pics.items()}
    cuts = {k: (_see_through(im) if im is not None else None) for k, im in pics.items()}
    tc = tex_coords(mesh, T, base, one)
    if tc is not None:
        U, V, pic = tc

    def colours(py, px, t):
        """(colour of each pixel, which of them are cut out of their texture or None)."""
        col = np.empty((len(t), 3), dtype=np.float64)
        col[:] = plain
        cut = None
        if tc is None:
            return col, cut
        if textured:
            # the pixel's place inside its triangle (its three weights), held inside it at the outlined edges
            cx, cy_ = px + 0.5, py + 0.5
            ax, ay, bx, by_, qx, qy = X[t, 0], Y[t, 0], X[t, 1], Y[t, 1], X[t, 2], Y[t, 2]
            area = (bx - ax) * (qy - ay) - (qx - ax) * (by_ - ay)
            area = np.where(np.abs(area) < 1e-9, 1e-9, area)
            wa = ((bx - cx) * (qy - cy_) - (qx - cx) * (by_ - cy_)) / area
            wb = ((qx - cx) * (ay - cy_) - (ax - cx) * (qy - cy_)) / area
            wa, wb = np.clip(wa, 0, 1), np.clip(wb, 0, 1)
            both = wa + wb
            over = both > 1
            both = np.where(over, both, 1.0)
            wa, wb = wa / both, wb / both
            wc = 1.0 - wa - wb
            u = wa * U[t, 0] + wb * U[t, 1] + wc * U[t, 2]
            v = wa * V[t, 0] + wb * V[t, 1] + wc * V[t, 2]
            pw = pic[t]
            for k, arr in arrays.items():
                s_ = pw == k
                if arr is not None and s_.any():
                    col[s_] = _sample(arr, u[s_], v[s_])
                    if cuts.get(k) is not None:
                        if cut is None:
                            cut = np.zeros(len(t), dtype=bool)
                        cut[s_] = _sample(cuts[k], u[s_], v[s_]) < CUT
        else:                                            # one colour per triangle
            col = flat_colours(arrays, U, V, pic, plain, len(T))[t]
        return col, cut
    col, cut = colours(py, px, t)
    out[py, px] = np.clip(col * shade[t][:, None], 0, 255).astype(np.uint8)
    # the alpha test: where the seen triangle's texture is cut out, the triangle behind it shows (drawn again without
    # the cut triangles - three layers deep is enough for a shield before a man before his own cloak)
    gone = np.zeros(len(T), dtype=bool)
    for _ in range(3):
        if cut is None or not cut.any():
            break
        py, px, t = py[cut], px[cut], t[cut]
        out[py, px] = background
        gone[np.unique(t)] = True
        ids = seen_map(keep[~gone[keep]])
        t = ids[py, px] - 1
        has = t >= 0
        py, px, t = py[has], px[has], t[has]
        if not len(t):
            break
        col, cut = colours(py, px, t)
        out[py, px] = np.clip(col * shade[t][:, None], 0, 255).astype(np.uint8)
    return out


def _sample(arr, u, v):
    """Texture colours at u v (u held inside the picture, v wrapped - as meshview's sampler)."""
    h, w = arr.shape[:2]
    px = np.clip((u * (w - 1)).astype(np.int64), 0, w - 1)
    py = np.clip(((v % 1.0) * (h - 1)).astype(np.int64), 0, h - 1)
    return arr[py, px]
