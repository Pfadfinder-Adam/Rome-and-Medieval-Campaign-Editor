# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Perimeter 1.0.1 - see LICENSE and AGENTS.md in the repository.
"""Medieval II battle models: data/unit_models/battle_models.modeldb.

A Boost text archive on one line: every string is written as its length, a space and its characters (so a path
may hold spaces: "60 unit_models/AttachmentSets/Final Heater_england_diff.texture"), numbers as text. A class's
first appearance in the file carries two more numbers (tracking, version); later ones do not. The layout, checked
by reading the vanilla file back byte for byte:

    header: "22 serialization::archive" <archive version> <2 x class info> <model count> <model class info>
    model:  name, scale,
            lods      [class info] count [class info] (mesh, distance)...
            textures  [class info] count [class info] (faction, texture, normal, sprite)...   per faction
            attach    count (faction, texture, normal, sprite)...        the textures' class: never a class info
            mounts    [class info] count [class info] (mount type, primary skeleton, secondary skeleton,
                      primary weapons [class info] count (string)..., secondary weapons count (string)...)...
            torch     bone index [class info] 6 numbers (position and direction)

Vanilla Medieval II reads this file (M2EX too unless `model_battle_source text`, which reads
descr_model_battle.txt). A faction with no texture entry in a model shows its units without their texture, so a
new faction gets copies of its template's entries. Numbers are kept as the file writes them."""

import copy
import os
import re

from .moddata import _ci

REL = os.path.join("unit_models", "battle_models.modeldb")


class ModelDBError(ValueError):
    pass


class _Reader:
    def __init__(self, text):
        self.t, self.p = text, 0
        self.odd = []                # (where, string) of strings that start or end with a space: the count is wrong

    WS = " \t\r\n"

    def tok(self):
        """The next number (or word): any run of spaces, tabs or line breaks parts them - a modeldb edited by hand
        (a modder's line breaks, two spaces) reads as the game reads it."""
        t, p, n = self.t, self.p, len(self.t)
        while p < n and t[p] in self.WS:
            p += 1
        e = p
        while e < n and t[e] not in self.WS:
            e += 1
        if e == p:
            raise ModelDBError("modeldb: a number expected at %d, the file ends there" % p)
        glued = self.GLUED.match(t, p, e)
        if glued:                  # '0-1': the game reads numbers as a C++ stream does - 0, then -1 (report #180)
            e = glued.end(1)
        self.p = e
        return t[p:e]

    GLUED = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)[+-]")

    def int(self):
        v = self.tok()
        try:
            return int(v)
        except ValueError:
            raise ModelDBError("modeldb: '%s' is not a count (at %d) - the file is not in the form the game "
                               "writes it" % (v, self.p))

    def str(self):
        """A string: its length, ONE parting character (a line break counts as one), then exactly that many
        characters (a path may hold spaces)."""
        n = self.int()
        t, p = self.t, self.p
        if t[p:p + 2] == "\r\n":
            p += 2
        elif p < len(t) and t[p] in self.WS:
            p += 1
        s = t[p:p + n]
        if len(s) != n:
            raise ModelDBError("modeldb: a string runs past the end of the file")
        if s and (s[0] in self.WS or s[-1] in self.WS):
            self.odd.append((p, s))  # the game (Boost) reads it as wrongly: its count is not its length
        self.p = p + n
        return s


class Model:
    """One battle model. textures / attach: [[faction, texture, normal, sprite]]; lods: [[mesh, distance]];
    mounts: [{'type', 'primary', 'secondary', 'weapons': [..], 'weapons2': [..]}]; torch: [bone, 6 numbers]."""

    def __init__(self):
        self.name, self.scale = "", "1"
        self.lods, self.textures, self.attach, self.mounts, self.torch = [], [], [], [], []
        self.ci = {}                         # class info met in this model (the first one of the file)

    def factions(self):
        return [t[0] for t in self.textures]


class ModelDB:
    def __init__(self, text):
        self.text = text
        r = _Reader(text)
        if r.str() != "serialization::archive":
            raise ModelDBError("not a battle_models.modeldb (no serialization::archive header)")
        head = [r.tok() for _ in range(5)]            # archive version + class info of the database
        count = r.int()
        self.head = head
        self.model_ci = [r.tok(), r.tok()]
        seen = set()
        self.models = []
        for _ in range(count):
            self.models.append(self._model(r, seen))
        self.odd = list(r.odd)
        # what follows the counted models: nothing in a file the game wrote. A modder who added models and left the
        # count at the top as it was has them here - the game reads only the counted ones (Boost stops at the
        # count). Kept exactly as it is; the models found there are told (uncounted_note), never changed.
        self.tail = text[r.p:] if text[r.p:].strip() else ""      # a line break at the end: written in the game's form
        self.extra, self.extra_whole = [], True
        if self.tail.strip():
            r2, seen2 = _Reader(text), set(seen)
            r2.p = r.p
            try:
                while text[r2.p:].strip():
                    self.extra.append(self._model(r2, seen2))
            except ModelDBError:
                self.extra_whole = False

    def problems(self):
        """[(fault?, words)]: strings whose count is not their length (the game reads them as wrongly - a name then
        starts with a space or loses its last letter, the model or texture it names is not found), and two models of
        one name (the units name a model by its name - only one of them can be meant)."""
        out = []
        for where, s in self.odd[:5]:
            line = self.text.count("\n", 0, where) + 1
            out.append((True, "battle_models.modeldb line %d: the name '%s' starts or ends with a space - the number "
                              "before it is not its length (a space too many or too few by hand); the game reads "
                              "the file by those numbers, so this name and everything after it are read wrong. Make "
                              "the number the name's length (no space counted)" % (line, s)))
        if len(self.odd) > 5:
            out.append((True, "battle_models.modeldb: %d more name(s) like that" % (len(self.odd) - 5)))
        names = {}
        for m in self.models:
            names.setdefault(m.name.lower(), []).append(m.name)
        twice = [v[0] for v in names.values() if len(v) > 1]
        if twice:
            out.append((False, "battle_models.modeldb: %d model name(s) stand twice (%s) - a unit names its model by "
                               "the name, so only one of the two can be meant; rename or remove the other"
                               % (len(twice), ", ".join(twice[:5]) + (" ..." if len(twice) > 5 else ""))))
        return out

    def uncounted_note(self):
        """Plain words for what follows the counted models, or ''."""
        if not self.tail.strip():
            return ""
        n = len(self.models)
        if self.extra and self.extra_whole:
            names = ", ".join(m.name for m in self.extra[:6]) + (" ..." if len(self.extra) > 6 else "")
            return ("battle_models.modeldb counts %d models at its top, but %d more follow (%s): the game reads only "
                    "the counted ones, so units on those models have no model in the game. Kept as they are - to "
                    "have them read, set the count (the number after 'serialization::archive' and five more) to %d."
                    % (n, len(self.extra), names, n + len(self.extra)))
        return ("battle_models.modeldb: %d characters follow the %d models it counts%s - the game reads only the "
                "counted models; kept as they are." % (len(self.tail.strip()), n,
                                                        " (%d whole model(s), then text the tool cannot read)"
                                                        % len(self.extra) if self.extra else ""))

    @staticmethod
    def _ci(r, seen, key, m):
        if key not in seen:
            seen.add(key)
            m.ci[key] = [r.tok(), r.tok()]

    def _model(self, r, seen):
        m = Model()
        m.name, m.scale = r.str(), r.tok()
        self._ci(r, seen, "lodvec", m)
        n = r.int()
        if n:
            self._ci(r, seen, "lod", m)
        m.lods = [[r.str(), r.tok()] for _ in range(n)]
        self._ci(r, seen, "texvec", m)
        n = r.int()
        if n:
            self._ci(r, seen, "tex", m)
        m.textures = [[r.str() for _ in range(4)] for _ in range(n)]
        n = r.int()                                   # attachments: the textures' own classes
        if n:
            self._ci(r, seen, "tex", m)
        m.attach = [[r.str() for _ in range(4)] for _ in range(n)]
        self._ci(r, seen, "mountvec", m)
        n = r.int()
        if n:
            self._ci(r, seen, "mount", m)
        for _ in range(n):
            mt = {"type": r.str(), "primary": r.str(), "secondary": r.str()}
            self._ci(r, seen, "weapons", m)
            mt["weapons"] = [r.str() for _ in range(r.int())]
            mt["weapons2"] = [r.str() for _ in range(r.int())]
            m.mounts.append(mt)
        m.torch = [r.tok()]
        self._ci(r, seen, "torch", m)
        m.torch += [r.tok() for _ in range(6)]
        return m

    # ---- writing ----
    @staticmethod
    def _s(s):
        return "%d %s" % (len(s), s)

    def _write_model(self, m, out):
        s, ci = self._s, m.ci
        out += [s(m.name), m.scale]
        out += ci.get("lodvec", [])
        out.append(str(len(m.lods)))
        out += ci.get("lod", [])
        for mesh, dist in m.lods:
            out += [s(mesh), dist]
        out += ci.get("texvec", [])
        out.append(str(len(m.textures)))
        tex_ci = ci.get("tex", []) if m.textures else []
        out += tex_ci
        for e in m.textures:
            out += [s(x) for x in e]
        out.append(str(len(m.attach)))
        if m.attach and not tex_ci:
            out += ci.get("tex", [])
        for e in m.attach:
            out += [s(x) for x in e]
        out += ci.get("mountvec", [])
        out.append(str(len(m.mounts)))
        if m.mounts:
            out += ci.get("mount", [])
        for mt in m.mounts:
            out += [s(mt["type"]), s(mt["primary"]), s(mt["secondary"])]
            out += ci.get("weapons", [])
            out.append(str(len(mt["weapons"])))
            out += [s(x) for x in mt["weapons"]]
            out.append(str(len(mt["weapons2"])))
            out += [s(x) for x in mt["weapons2"]]
        out.append(m.torch[0])
        out += ci.get("torch", [])
        out += m.torch[1:]

    @classmethod
    def dump_models(cls, models):
        """The text of these models (as a file writes them after its header)."""
        out = []
        for m in models:
            cls._write_model(cls, m, out)
        return out

    def dump(self):
        out = [self._s("serialization::archive")] + self.head + [str(len(self.models))] + self.model_ci
        for m in self.models:
            self._write_model(m, out)
        return " ".join(out) + self.tail             # what followed the counted models, as it was

    # ---- questions and changes ----
    def model(self, name):
        low = name.lower()
        return next((m for m in self.models if m.name.lower() == low), None)

    def add_faction(self, template, new):
        """Every model with texture / attachment entries for the template gets copies for the new faction
        (none added where the new one has its own already). Returns the number of models changed."""
        n = 0
        for m in self.models:
            done = False
            for key in ("textures", "attach"):
                rows = getattr(m, key)
                have = {r[0] for r in rows}
                if new in have:
                    continue
                add = [[new] + r[1:] for r in rows if r[0] == template]
                if add:
                    rows.extend(add)
                    done = True
            n += done
        return n

    def add_model(self, m, name=None):
        """A copy of model m (from this or another file) appended under name (default its own)."""
        c = copy.deepcopy(m)
        c.ci = {}
        if name:
            c.name = name
        if self.model(c.name):
            raise ModelDBError("a model called %s is in the modeldb already" % c.name)
        self.models.append(c)
        return c

    def remove_faction(self, faction):
        n = 0
        for m in self.models:
            before = len(m.textures) + len(m.attach)
            m.textures = [r for r in m.textures if r[0] != faction]
            m.attach = [r for r in m.attach if r[0] != faction]
            n += before != len(m.textures) + len(m.attach)
        return n


def merged(base, ours, theirs):
    """The text of a modeldb as theirs (the file now) with ours' changes laid over it - ours and theirs both grew
    from base (three texts). Two writes of one session meet here (#294: spain and the moors recoloured after
    milan, each made on the file as it was). Matched by model name; inside a model the texture / attachment rows
    by faction, the rest field by field: a change on one side only is taken, the same change on both sides once,
    two different changes of one thing -> ValueError naming it."""
    b, o, t = ModelDB(base), ModelDB(ours), ModelDB(theirs)
    bm = {m.name.lower(): m for m in b.models}
    om = {m.name.lower(): m for m in o.models}
    tm = {m.name.lower(): m for m in t.models}

    def pick(what, bv, ov, tv):
        if ov == bv or ov == tv:
            return tv
        if tv == bv:
            return ov
        raise ValueError("%s was changed twice in this session, two different ways" % what)

    def rows(name, key, bm_, om_, tm_):
        def by(m):
            out = {}
            for r in getattr(m, key) if m else []:
                out.setdefault(r[0], []).append(list(r))
            return out
        bb, oo, tt = by(bm_), by(om_), by(tm_)
        out = []
        for f in list(tt) + [f for f in oo if f not in tt]:
            out += pick("%s's %s rows of %s" % (name, key, f), bb.get(f, []), oo.get(f, []), tt.get(f, []))
        return out

    for key, mo in om.items():
        mb, mt = bm.get(key), tm.get(key)
        if mb is not None and to_dict(mo) == to_dict(mb):
            continue                                       # ours left it as it was
        if mt is None:
            if mb is not None:
                raise ValueError("model %s was changed here and taken out by another part" % mo.name)
            c = copy.deepcopy(mo)                          # a model new in ours
            c.ci = {}
            t.models.append(c)
            tm[key] = c
            continue
        if mb is None:
            if to_dict(mt) != to_dict(mo):
                raise ValueError("model %s was added twice in this session, two different ways" % mo.name)
            continue
        for f in ("scale", "lods", "mounts", "torch"):
            setattr(mt, f, pick("%s's %s" % (mo.name, f), getattr(mb, f), getattr(mo, f), getattr(mt, f)))
        for f in ("textures", "attach"):
            setattr(mt, f, rows(mo.name, f, mb, mo, mt))
    gone = [k for k in bm if k not in om]                  # models ours took out
    for k in gone:
        if k in tm and to_dict(tm[k]) != to_dict(bm[k]):
            raise ValueError("model %s was taken out here and changed by another part" % bm[k].name)
    if gone:
        t.models = [m for m in t.models if m.name.lower() not in gone]
    return t.dump()


def to_dict(m):
    return {"name": m.name, "scale": m.scale, "lods": m.lods, "textures": m.textures, "attach": m.attach,
            "mounts": m.mounts, "torch": m.torch}


def from_dict(d):
    m = Model()
    m.name, m.scale = d["name"], d["scale"]
    m.lods, m.textures, m.attach = [list(x) for x in d["lods"]], [list(x) for x in d["textures"]], \
        [list(x) for x in d["attach"]]
    m.mounts, m.torch = copy.deepcopy(d["mounts"]), list(d["torch"])
    return m


def same(a, b):
    """The same model but for its name (and the file's class info)."""
    da, db = to_dict(a), to_dict(b)
    da.pop("name"), db.pop("name")
    return da == db


def files_of(m):
    """The data-relative files a model names (meshes, textures, normal maps, sprites)."""
    out = [mesh for mesh, _ in m.lods] + [x for r in m.textures + m.attach for x in r[1:]]
    return [x for x in dict.fromkeys(out) if x and "/" in x]


def give_owners(m, factions, order=None):
    """Texture entries for factions the model has none for, copied from the first of order that has one
    (packs.look_order: the unit's own faction), else its mercenaries' (else its first) - a unit given to a faction
    with no entry shows no texture. Returns the factions added."""
    added = []
    for key in ("textures", "attach"):
        rows = getattr(m, key)
        if not rows:
            continue
        have = {r[0] for r in rows}
        pick = next((f for f in order or () if f in have), None)
        src = next(r for r in rows if r[0] == pick) if pick else next((r for r in rows if r[0] == "merc"), rows[0])
        for f in factions:
            if f not in have:
                rows.append([f] + src[1:])
                if f not in added:
                    added.append(f)
    return added


def find(mod):
    """(path the mod's game reads, path to write) - the mod's own data/unit_models/battle_models.modeldb, else
    the game's (a mod folder that lacks one reads the game's; the edited copy then goes into the mod)."""
    own = _ci(os.path.join(mod.data, "unit_models"), "battle_models.modeldb") if \
        os.path.isdir(os.path.join(mod.data, "unit_models")) else None
    if own:
        return own, own
    try:
        from .newmod import game_of
        game = game_of(mod.data)
    except Exception:
        game = None
    if game:
        for data in (os.path.join(game, "data"),):
            p = _ci(os.path.join(data, "unit_models"), "battle_models.modeldb") if \
                os.path.isdir(os.path.join(data, "unit_models")) else None
            if p and os.path.normcase(os.path.abspath(p)) != os.path.normcase(os.path.abspath(
                    os.path.join(mod.data, REL))):
                return p, os.path.join(mod.data, REL)
    return None, None


def load(path):
    with open(path, "rb") as fh:
        return ModelDB(fh.read().decode("latin-1"))


def text_source(mod):
    """True when the game reads descr_model_battle.txt instead (M2EX `model_battle_source text`)."""
    from .limits import ex_file
    from .textio import strip_comment, tokens
    p = ex_file(mod, "descr_caps_ex.txt")
    if p:
        with open(p, "rb") as fh:
            for line in fh.read().decode("latin-1").splitlines():
                t = tokens(strip_comment(line))
                if t[:1] == ["model_battle_source"] and len(t) > 1:
                    return t[1].lower() == "text"
    return False


def plan_add_faction(plan, template, new):
    """The clone's modeldb part: the template's texture entries copied for the new faction (Medieval II)."""
    src, dst = find(plan.mod)
    if not src:
        return
    db = _db_in_plan(plan, src, dst)
    if db.uncounted_note():
        plan.warn(None, db.uncounted_note())
    n = db.add_faction(template, new)
    if not n:
        plan.warn(None, "battle_models.modeldb: %s has no texture entries to copy" % template)
        return
    plan.binary(dst, db.dump().encode("latin-1"))
    plan.notes.append((plan.mod.rel(dst), "%d battle model(s) get %s's textures for %s%s" % (
        n, template, new, "" if src == dst else " (a copy of the game's modeldb, now the mod's own)")))


def _db_in_plan(plan, src, dst):
    if dst in plan.binaries:
        return ModelDB(plan.binaries[dst].decode("latin-1"))
    return load(src)
