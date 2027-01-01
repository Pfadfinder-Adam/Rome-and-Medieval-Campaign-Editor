# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""PC check: the 3D campaign map and the Model viewer open and draw with OpenGL, no error, nothing on the screen.
The pictures they draw are caught as they are put in the window and saved to out/<game>_*.png.
Usage: python gl_views.py <game folder copy> [model name ...]"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import harness  # noqa: E402

H = harness.install()
from PIL import ImageTk  # noqa: E402

pictures = []
_Photo = ImageTk.PhotoImage


class Caught(_Photo):
    def __init__(self, image=None, *a, **kw):
        if image is not None and hasattr(image, "size"):
            pictures.append(image.copy())
        super().__init__(image, *a, **kw)


ImageTk.PhotoImage = Caught

from campaign_editor import glmap, gui  # noqa: E402

game = os.path.abspath(sys.argv[1])
OUT = os.path.join(HERE, "out", "m2" if "medieval" in game.lower() else "rome")
os.makedirs(os.path.dirname(OUT), exist_ok=True)

app = gui.App()
H.watch(app)
app.v_path.set(os.path.join(game, "data"))
app._load()


def pump(sec, until=None):
    t = time.time()
    while time.time() - t < sec:
        app.update()
        if until and until():
            return True
        time.sleep(0.05)
    return False


def big(after):
    """The largest picture drawn since index `after`."""
    got = [p for p in pictures[after:] if p.size[0] * p.size[1] > 200 * 200]
    return max(got, key=lambda p: p.size[0] * p.size[1]) if got else None


pump(120, lambda: app.mod is not None)
ctx = glmap.context()
print("GL:", glmap.available(), ctx.info.get("GL_RENDERER") if ctx else None)
print("LOADED:", app.mod and app.mod.data, "| campaign:", app.v_campaign.get())

mark = len(pictures)
for step in (lambda: app.v_work.set("map"), app.work_changed, lambda: app.select_tab(app.MAP3D_TAB), app.tab_opened):
    try:
        step()
    except Exception as e:
        print("open 3D tab step:", e)
    pump(1)
view = app.map3d
print("3D map view:", bool(view))
if not view:
    H.fail("no 3D map view", game)
if view:
    ok = pump(600, lambda: not view._building and getattr(view, "gl", None) is not None)
    pump(3)
    print("3D map built:", ok, "| bar:", view.lbl.cget("text"))
    im = big(mark)
    if im:
        im.save(OUT + "_map3d.png")
        print("3D map picture:", im.size, "->", OUT + "_map3d.png")
    else:
        print("3D map picture: NONE drawn")
        H.fail("3D map drew no picture", game)

from campaign_editor import models as MO  # noqa: E402
from campaign_editor.gui_meshview import ModelViewer  # noqa: E402

cat = MO.catalogue(app.mod)
names = sys.argv[2:] or [sorted(cat)[0], sorted(cat)[len(cat) // 2]]
print("models in the catalogue:", len(cat))
for name in names:
    mark = len(pictures)
    mv = ModelViewer(app, app.mod, cat[name], ())
    H.keep(mv)
    pump(30, lambda: big(mark) is not None)
    pump(2)
    im = big(mark)
    path = OUT + "_viewer_%s.png" % name
    if im:
        im.save(path)
    print("viewer %s: picture %s" % (name, (im.size, path) if im else "NONE drawn"))
    if not im:
        H.fail("Model viewer drew no picture", name)
    try:
        mv.destroy()
    except Exception:
        pass

print("FAILURES:", len(H.failures))
for f in H.failures:
    print(" -", f["what"], ":", f["detail"][:800])
print("DIALOGS:", [(d["kind"], d["text"][:200]) for d in H.dialogs])
H.stop()
app.destroy()
os._exit(1 if H.failures else 0)
