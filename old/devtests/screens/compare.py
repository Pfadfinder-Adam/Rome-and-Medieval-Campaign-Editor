# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Compare two folders of shots (shoot.py): the share of changed pixels of each, and a picture
<name>_side.png = old | new | the changed pixels in red, for each one that differs.
Usage: python compare.py <old folder> <new folder> <out folder>"""
import os
import sys

from PIL import Image, ImageChops

old, new, out = sys.argv[1:4]
os.makedirs(out, exist_ok=True)
for name in sorted(os.listdir(old)):
    if not name.endswith(".png") or not os.path.exists(os.path.join(new, name)):
        continue
    a = Image.open(os.path.join(old, name)).convert("RGB")
    b = Image.open(os.path.join(new, name)).convert("RGB")
    if a.size != b.size:
        print("%-14s size %s -> %s" % (name, a.size, b.size))
        b = b.resize(a.size)
    diff = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 24 else 0)
    share = sum(1 for v in diff.get_flattened_data() if v) / (a.size[0] * a.size[1])
    print("%-14s %7.3f%% changed" % (name, share * 100))
    if share > 0.001:
        red = Image.new("RGB", a.size, (255, 0, 0))
        marked = Image.composite(red, b, diff)
        side = Image.new("RGB", (a.size[0] * 3, a.size[1]))
        for i, im in enumerate((a, b, marked)):
            side.paste(im, (i * a.size[0], 0))
        side.save(os.path.join(out, name[:-4] + "_side.png"))
