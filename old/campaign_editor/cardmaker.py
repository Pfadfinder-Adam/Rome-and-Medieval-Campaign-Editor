# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""A unit's card and description picture made from its 3D model (View in 3D > Make a card... / Make a picture...):
the model as the 3D view shows it (turned, zoomed, in an animation's frame) cut out of its background, framed the way
the games' own cards are, laid on a background and sized to the mod's own pictures.

The games' own cards (48 x 64, both games) are the figure alone on a see-through ground - the game draws the card's
frame and ground behind it - the man from his head to his thighs, a horseman with the front of his horse, cut at the
bottom; the description pictures (Rome 160 x 210, Medieval II 256 x 384) the whole man.

The cut: the same view drawn twice, on black and on white - where the two differ the picture is see-through (the
smoothed edges keep their part-see-through), so no colour of the model is ever taken for the ground."""

import os

# how much of the figure, from the top, each framing keeps
PARTS = (("whole", "the whole man", 1.0), ("knees", "to the knees", 0.78), ("thighs", "to the thighs", 0.64),
         ("waist", "to the waist", 0.5))
PART_SHARE = {k: v for k, _, v in PARTS}
CARD_PART, PICTURE_PART = "thighs", "whole"
CARD_SIZE = (48, 64)
PICTURE_SIZE = {"rome": (160, 210), "medieval2": (256, 384)}
TOP_ROOM = 0.04                 # room over the head, of the picture's height (the cards' heads touch the top)


def cut_out(on_black, on_white):
    """The figure as an RGBA picture from two drawings of the same view, on black and on white."""
    from PIL import ImageChops
    b, w = on_black.convert("RGB"), on_white.convert("RGB")
    alpha = ImageChops.invert(ImageChops.subtract(w, b).convert("L"))     # 0 where the ground shows through
    out = b.copy()
    out.putalpha(alpha)
    # a point on the edge, part see-through: drawn on black it is its colour x alpha - its own colour back
    px = out.load()
    W = out.width
    for i, a in enumerate(alpha.getdata()):
        if a < 255:
            x, y = i % W, i // W
            if a == 0:
                px[x, y] = (0, 0, 0, 0)
            else:
                c = px[x, y]
                px[x, y] = (min(255, c[0] * 255 // a), min(255, c[1] * 255 // a), min(255, c[2] * 255 // a), a)
    return out


def region(figure, size, part="whole", scale=1.0, shift=0.0, side=0.0, top=None, box=None):
    """The part of the figure picture (x, y, w, h - floats, the picture's shape) that becomes the picture: `part` of
    the man from the top (PARTS), his head near the top for a part, in the middle for the whole man; scale > 1 brings
    him nearer, shift moves him up (+) or down (-) by that share of the picture's height, side right (+) or left (-)
    by that share of its width. top: room over the head (TOP_ROOM for a part). box: the (x0, y0, x1, y1) to frame by
    (the body without its weapons - a spear held high is cut at the top as on the games' cards); else the whole
    figure's. None when nothing is drawn."""
    W, H = size
    box = box or figure.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
    if not box:
        return None
    x0, y0, x1, y1 = box
    keep = PART_SHARE.get(part, 1.0)
    bw, bh = x1 - x0, (y1 - y0) * keep
    aspect = W / H
    cx = (x0 + x1) / 2
    if keep < 1.0:                    # a part: the head near the top, cut below - as the games' cards
        room = TOP_ROOM if top is None else top
        rh = max(bh * (1 + room), bw / aspect)
        rh = rh / max(0.1, scale)
        ry = y0 - rh * room
    else:                             # the whole man, a little room all round, in the middle
        room = 0.05 if top is None else top
        rh = max((y1 - y0) * (1 + 2 * room), bw * (1 + 2 * room) / aspect)
        rh = rh / max(0.1, scale)
        ry = (y0 + y1) / 2 - rh / 2
    rw = rh * aspect
    ry += shift * rh
    rx = cx - rw / 2 - side * rw
    return rx, ry, rw, rh


def cut(figure, area, size):
    """The area (x, y, w, h) of the figure picture as a picture of size - see-through where it runs past it."""
    from PIL import Image
    if not area:
        return Image.new("RGBA", size, (0, 0, 0, 0))
    rx, ry, rw, rh = area
    left, upper = int(round(rx)), int(round(ry))
    right, lower = int(round(rx + rw)), int(round(ry + rh))
    canvas = Image.new("RGBA", (max(1, right - left), max(1, lower - upper)), (0, 0, 0, 0))
    box = (max(0, left), max(0, upper), min(figure.width, right), min(figure.height, lower))
    if box[2] > box[0] and box[3] > box[1]:          # a frame wholly off the man: see-through
        canvas.paste(figure.crop(box), (max(0, -left), max(0, -upper)))
    return canvas.resize(tuple(size), Image.LANCZOS)


def frame(figure, size, part="whole", scale=1.0, shift=0.0, side=0.0, top=None, box=None):
    """The figure (RGBA) framed (region) and cut (cut) to size (w, h)."""
    return cut(figure, region(figure, size, part, scale, shift, side, top, box), size)


def on_ground(picture, ground=None):
    """The framed figure laid on its ground: None = see-through (as the games' own cards), an (r, g, b) colour, or a
    picture (Image) - scaled to cover the whole picture and cut to it."""
    from PIL import Image
    if ground is None:
        return picture
    W, H = picture.size
    if isinstance(ground, tuple):
        base = Image.new("RGBA", (W, H), tuple(ground[:3]) + (255,))
    else:
        g = ground.convert("RGBA")
        k = max(W / g.width, H / g.height)
        g = g.resize((max(W, int(round(g.width * k))), max(H, int(round(g.height * k)))), Image.LANCZOS)
        left, upper = (g.width - W) // 2, (g.height - H) // 2
        base = g.crop((left, upper, left + W, upper + H))
    base.alpha_composite(picture)
    return base


def _kuwahara(rgb, r):
    """The Kuwahara filter (the painters' filter: each pixel takes the mean colour of the calmest of the four squares
    round it - flat brush areas, the edges kept), on a NumPy array h x w x 3."""
    import numpy as np
    a = rgb.astype(np.float64)
    lum = a @ np.array([0.299, 0.587, 0.114])
    h, w = lum.shape
    n = r + 1

    def box_sum(x):
        c = np.pad(x, [(1, 0), (1, 0)] + [(0, 0)] * (x.ndim - 2)).cumsum(0).cumsum(1)
        return c
    S1, S2, SC = box_sum(lum), box_sum(lum * lum), box_sum(a)
    best_var = np.full((h, w), np.inf)
    out = np.zeros_like(a)
    ys, xs = np.mgrid[0:h, 0:w]
    for dy in (-r, 0):
        for dx in (-r, 0):
            y0 = np.clip(ys + dy, 0, h - n)
            x0 = np.clip(xs + dx, 0, w - n)
            y1, x1 = y0 + n, x0 + n

            def take(c):
                return c[y1, x1] - c[y0, x1] - c[y1, x0] + c[y0, x0]
            k = n * n
            m = take(S1) / k
            var = take(S2) / k - m * m
            mean = take(SC) / k
            better = var < best_var
            best_var = np.where(better, var, best_var)
            out[better] = mean[better]
    return np.clip(out, 0, 255).astype(np.uint8)


def painted(figure, strength=1.0, seed=7):
    """The 3D figure made to look painted (a modder wished for unit card art that does not look 3D): flat brush areas with the edges
    kept (the Kuwahara filter), the light a little warmer and softer, a canvas grain, a thin dark line round the man; the see-through parts kept. A filter over the 3D view - it
    paints nothing new. strength 0..2 (the brush's size)."""
    from PIL import Image, ImageChops, ImageEnhance, ImageFilter
    import random
    k = max(0.0, float(strength))
    if k <= 0:
        return figure
    rgba = figure.convert("RGBA")
    alpha = rgba.getchannel("A")
    # the clear parts a mid colour, so the brush does not drag a dark fringe in
    rgb = Image.new("RGB", rgba.size, (150, 135, 110))
    rgb.paste(rgba.convert("RGB"), mask=alpha)
    r = max(2, int(round(min(rgba.size) / 160.0 * k)) + 1)
    try:
        import numpy as np
        flat = Image.fromarray(_kuwahara(np.asarray(rgb), r))
        flat = Image.fromarray(_kuwahara(np.asarray(flat), max(1, r // 2)))
    except ImportError:                                 # no NumPy: a softer picture only
        flat = rgb.filter(ImageFilter.ModeFilter(3)).filter(ImageFilter.SMOOTH_MORE)
    flat = ImageEnhance.Color(flat).enhance(1.0 + 0.12 * k)
    flat = ImageChops.multiply(flat, Image.new("RGB", flat.size, (255, 244, 226)))
    flat = ImageEnhance.Brightness(flat).enhance(1.05)
    rnd = random.Random(seed)                           # canvas: a light grain, only in the light, never a colour
    small = Image.new("L", (max(8, rgba.width // 3), max(8, rgba.height // 3)))
    small.putdata([rnd.randint(236, 255) for _ in range(small.width * small.height)])
    grain = small.resize(rgba.size, Image.BICUBIC).filter(ImageFilter.GaussianBlur(0.7))
    flat = ImageChops.multiply(flat, Image.merge("RGB", (grain,) * 3))
    outline = ImageChops.subtract(alpha.filter(ImageFilter.MaxFilter(3)), alpha).filter(ImageFilter.GaussianBlur(0.5))
    flat.paste((52, 40, 30), mask=outline.point(lambda v: int(v * 0.8)))
    out = flat.convert("RGBA")
    out.putalpha(alpha.filter(ImageFilter.MaxFilter(3)))
    return out


# the games' interface sheets (data/ui/*.sd.xml: each page a picture in ui/<culture>/interface/, each sprite a box on it)
SHEETS = ("shared.sd.xml", "battle.sd.xml", "strategy.sd.xml", "shared2.sd.xml", "battle3.sd.xml", "strat3.sd.xml")
CARD_GROUNDS = (("STRAT_CARD_BACKGROUND", "the game's card ground (campaign)"),
                ("BATTLE_CARD_BACKGROUND", "the game's card ground (battle)"))
# a unit's description picture is see-through: the game shows it on the paper of the unit's details scroll (the
# user: 'the game's ground' was empty in Make a picture)
PICTURE_GROUNDS = (("SCROLL_MID", "the game's scroll paper (as in the unit's details)"),)
PICTURE_FRAME = "PORTRAIT_FRAME"            # Medieval II's frame round a unit's picture (the user)


def paper(mod, size, culture=None):
    """The game's scroll paper (SCROLL_MID repeated, at its own scale) as big as the picture, or None."""
    from PIL import Image
    piece = game_sprite(mod, "SCROLL_MID", culture)
    if piece is None:
        return None
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    for y in range(0, size[1], piece.height):
        for x in range(0, size[0], piece.width):
            out.alpha_composite(piece, (x, y))
    return out


def game_sprite(mod, name, culture=None):
    """A piece of the game's own interface (STRAT_CARD_BACKGROUND, PORTRAIT_FRAME ...) as an RGBA picture, cut from
    its sheet's page - the culture's own page first (ui/<culture>/interface/), else any culture's - or None."""
    import re
    from PIL import Image
    from .moddata import ci_path
    want = name.upper()
    for sheet in SHEETS:
        path = mod.find("ui/" + sheet)
        if not path:
            continue
        page = None
        with open(path, "rb") as fh:
            text = fh.read().decode("latin-1")
        for line in text.splitlines():
            m = re.search(r'<page\s+file="([^"]+)"', line)
            if m:
                page = m.group(1)
            m = re.search(r'<sprite\s+name="([^"]+)"\s+x="(\d+)"\s+y="(\d+)"\s+w="(\d+)"\s+h="(\d+)"', line)
            if not m or not page or m.group(1).upper() != want:
                continue
            x, y, w, h = (int(v) for v in m.groups()[1:])
            found = mod.find("ui/%s/interface/%s" % (culture, page)) if culture else None
            for root in ([] if found else mod.roots()):
                ui = ci_path(root, "ui")
                for d in sorted(os.listdir(ui)) if ui and os.path.isdir(ui) else ():
                    found = ci_path(os.path.join(ui, d), "interface/" + page)
                    if found:
                        break
                if found:
                    break
            if not found:
                return None
            try:
                with Image.open(found) as im:
                    return im.convert("RGBA").crop((x, y, x + w, y + h))
            except (OSError, ValueError):
                return None
    return None


def framed(picture, frame, inner=None, scale=1):
    """The picture with a frame of the game's laid round its edge: the frame's four corners kept, its sides
    stretched along the picture (a nine-piece frame, as the game draws its own at any size); inner = the size of the
    frame's opening (Medieval II's PORTRAIT_FRAME_INT) - the border's width; scale: the border drawn that many
    times its size."""
    from PIL import Image
    W, H = picture.size
    fw, fh = frame.size
    iw, ih = inner or (fw - 2 * max(1, fw // 8), fh - 2 * max(1, fh // 8))
    bx, by = max(1, (fw - iw) // 2), max(1, (fh - ih) // 2)
    sx, sy = min(bx * scale, W // 3), min(by * scale, H // 3)
    out = picture.convert("RGBA").copy()

    def piece(box, size):
        return frame.crop(box).resize((max(1, size[0]), max(1, size[1])), Image.LANCZOS)
    for box, at, size in (
            ((0, 0, bx, by), (0, 0), (sx, sy)), ((fw - bx, 0, fw, by), (W - sx, 0), (sx, sy)),
            ((0, fh - by, bx, fh), (0, H - sy), (sx, sy)), ((fw - bx, fh - by, fw, fh), (W - sx, H - sy), (sx, sy)),
            ((bx, 0, fw - bx, by), (sx, 0), (W - 2 * sx, sy)), ((bx, fh - by, fw - bx, fh), (sx, H - sy), (W - 2 * sx, sy)),
            ((0, by, bx, fh - by), (0, sy), (sx, H - 2 * sy)), ((fw - bx, by, fw, fh - by), (W - sx, sy), (sx, H - 2 * sy))):
        if size[0] > 0 and size[1] > 0:
            p = piece(box, size)
            out.alpha_composite(p, at)
    return out


def model_figure(mod, info, faction=None, size=(640, 800), yaw=35.0, pitch=8.0, stand=("stand", "stand_a_idle")):
    """A battle model (models.ModelInfo) standing in its skeleton's stand animation, drawn as the 3D view draws it
    and cut out: (RGBA figure, the box of its body without weapons) - the test mod's card, without a window."""
    from . import animations as AN
    from . import meshview as MV
    from . import models as MO
    path = MV.mesh_path(mod, info.meshes[0]) if info.meshes else None
    if not path:
        raise ValueError("%s: its model file is not here" % info.name)
    mesh = MV.read_file(path)
    man = mesh
    for sk in info.skeletons:
        moves = AN.of_skeleton(mod, sk)
        f = next((f for want in stand for what, f in moves if what.lower() == want), None)
        skel = None if path.lower().endswith(".cas") else AN.skeleton(mod, sk)
        anim = AN.find(mod, f, skel.scale if skel else None) if f else None
        if anim is None:
            continue
        pose = MV.Pose.of(anim, 0)
        if path.lower().endswith(".cas"):
            man = MV.read_posed(path, pose)
        else:
            man = (MV.pose_mesh(mesh, pose, skel) if skel else None) or mesh
        break
    pick = lambda table: table.get(faction) or table.get("") or next(iter(table.values()), None)
    tex = MO.texture_image(mod, pick(info.textures)) if info.textures else None
    if tex is None and man.texture_ref:
        tex = MO.texture_image(mod, man.texture_ref)
    att = MO.texture_image(mod, pick(info.attach)) if info.attach else None
    groups, body = man.shown(), man.shown(0, False)
    if not info.attach and MV.whole_picture(man):
        groups, body = MV.one_picture(groups), MV.one_picture(body)
    shots = [MV.render(man, size, yaw, pitch, 1.0, tex, att, groups, quality=2, background=bg)
             for bg in ((0, 0, 0), (255, 255, 255))]
    alone = cut_out(*[MV.render(man, size, yaw, pitch, 1.0, None, None, body, quality=1, background=bg,
                                textured=False, fit=groups) for bg in ((0, 0, 0), (255, 255, 255))])
    return cut_out(*shots), alone.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()


def picture_size(kind, need, info):
    """(w, h) the picture is made in: the mod's own size (need from editors.unit_picture_need), else the game's."""
    if need:
        return tuple(need[:2])
    return PICTURE_SIZE.get(kind, PICTURE_SIZE["rome"]) if info else CARD_SIZE


__all__ = ["PARTS", "CARD_PART", "PICTURE_PART", "cut_out", "region", "cut", "frame", "on_ground", "model_figure", "picture_size"]
