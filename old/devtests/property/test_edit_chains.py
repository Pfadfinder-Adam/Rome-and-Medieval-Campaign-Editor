# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Property-based chains of the editor's core edits (hypothesis stateful testing).

Each example: a fresh copy of a small game folder (the minimod, or the real Rome / Medieval II files the edits
touch, copied from D:/Dev/games/rmce-old-test - never written there). Rules:

  keep_*        an edit the window can make (faction values, texts, colours, move / add / remove characters, army
                units, garrisons, buildings, towns given / taken, the Map's changes for other factions) is built as a
                Plan on the files as they are and kept in the pending list (the window's session list)
  apply         one Apply: every kept part rebased over the files as the parts before left them, then written
  throw         a kept part thrown away (never written)
  undo_write    the window's 'Undo this write': restore_to the last Apply's first (whole) or last part
  restore       Tools > Restore a backup: any backup, it and every newer one undone

Properties checked after every step:
  - a refused edit (ValueError / WriteError) changes no file and leaves no backup
  - every file a write changed still parses with the editor's readers (Strat, read_faction for every faction,
    TextFile) and passes independent checks (balanced braces, no new duplicate names / empty armies / shared army
    tiles / stray units, new or changed character lines inside the map, keys of string tables, BOM, encoding and
    line endings as before)
  - a write changes only files under the game folder, and exactly the files its backup's manifest names
  - the files the kept parts would leave (plan.kept_texts) are the files written when every part went in
  - Restore / Undo write returns every file BYTE-EXACT to the state before the write(s) undone
  - backups(mod) lists the writes newest first
  - nothing is written outside the game folder (sentinel folder, the isolated log home)
"""

import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402  (isolation before anything else)
import checks  # noqa: E402

from hypothesis import event, HealthCheck, Verbosity, settings, strategies as st  # noqa: E402
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule, initialize  # noqa: E402

from campaign_editor import edit as E  # noqa: E402
from campaign_editor.moddata import ModData  # noqa: E402
from campaign_editor.plan import Plan, backups, keep, kept_texts, read_manifest, rebased, restore_to  # noqa: E402
from campaign_editor.strat import Strat, ai_choices  # noqa: E402
from campaign_editor.textio import TextFile, WriteError, tokens  # noqa: E402
from campaign_editor.limits import game_kind  # noqa: E402

EXAMPLES = int(os.environ.get("PROP_EXAMPLES", "15"))
STEPS = int(os.environ.get("PROP_STEPS", "10"))

LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ" + "\u00e9\u00fc\u00df\u00c5\u017d\u0151\u0410\u042f\u03a9" + "'-.,"
text_value = st.text(alphabet=st.sampled_from(list(LETTERS + "  ")), min_size=1, max_size=24).map(
    lambda s: " ".join(s.split())).filter(bool)


def _edu_units(mod):
    """{faction: [unit types]} read straight from export_descr_unit.txt (independent of the editor's reader)."""
    out, cur = {}, None
    p = mod.file("edu")
    if not p:
        return out
    for l in TextFile.load(p).texts():
        code = l.split(";", 1)[0]
        t = code.split(None, 1)
        if not t:
            continue
        if t[0] == "type" and len(t) > 1:
            cur = t[1].strip()
        elif t[0] == "ownership" and cur and len(t) > 1:
            for fac in t[1].replace(",", " ").split():
                out.setdefault(fac, []).append(cur)
    return out


class Failure(AssertionError):
    pass


class EditChains(RuleBasedStateMachine):
    KIND = "mini"

    @initialize()
    def setup(self):
        self.root, self.game = common.fresh_game(self.KIND)
        self.data = os.path.join(self.game, "data")
        self.campaign = common.CAMPAIGN[self.KIND]
        self.pending = []            # [(label, plan)]
        self.history = []            # [(bdir, snapshot before it)] oldest first
        self.groups = []             # [[bdir, ...]] one per Apply
        self.home_before = common.tree(common.HOME)
        self.outside_before = common.tree(os.path.join(self.root, "outside"))
        self.log = []
        self._read()
        self.base = common.tree(self.game)

    def teardown(self):
        import shutil
        shutil.rmtree(getattr(self, "root", ""), ignore_errors=True)

    # ------------------------------------------------------------------ reading the mod as it is now
    def _read(self):
        self.mod = ModData(self.data)
        self.sp = self.mod.campaign_file(self.campaign, "descr_strat.txt")
        self.strat = Strat(self.mod.load(self.sp))
        self.factions = [fb.name for fb in self.strat.factions]
        sm = {n for n, _ in self.mod.factions()}
        self.editable = [f for f in self.factions if f in sm]
        img = self.mod.region_map(self.campaign)
        self.size = (img.width, img.height)
        self.tiles = dict(self.mod.city_tiles(self.campaign))
        self.units = _edu_units(self.mod)
        self.kind = game_kind(self.mod)

    def _chars(self, fac, army=None):
        fb = self.strat.faction(fac)
        out = []
        for c in fb.characters if fb else []:
            if not c.xy:
                continue
            has = any(tokens(l)[:1] == ["army"] for l in self.strat.lines[c.start:c.end])
            if army is None or army == has:
                out.append(c)
        return out

    def _tile_near(self, data, xy):
        if xy is None or data.draw(st.integers(0, 9), label="far") == 0:
            return (data.draw(st.integers(-2, self.size[0] + 1), label="x"),
                    data.draw(st.integers(-2, self.size[1] + 1), label="y"))
        dx = data.draw(st.integers(-3, 3), label="dx")
        dy = data.draw(st.integers(-3, 3), label="dy")
        return (xy[0] + dx, xy[1] + dy)

    def _units_of(self, data, fac, lo=1, hi=4):
        pool = self.units.get(fac) or [u for us in self.units.values() for u in us]
        if not pool:
            return []
        return data.draw(st.lists(st.sampled_from(sorted(set(pool))), min_size=lo, max_size=hi), label="units")

    # ------------------------------------------------------------------ building a part
    def _refused_cleanly(self, what, before, nb_before, err):
        now = common.tree(self.game)
        d = common.diff_trees(before, now)
        if d:
            raise Failure("%s was refused (%s) but files changed: %s" % (what, err, d[:5]))
        if len(backups(self.mod)) != nb_before:
            raise Failure("%s was refused (%s) but a backup was left" % (what, err))

    def _keep(self, label, build):
        if len(self.pending) >= 3:          # the list is long enough: one Apply first
            self.apply()
        before = common.tree(self.game)
        nb = len(backups(self.mod))
        try:
            plan = build()
        except ValueError as e:
            self.log.append("refused %s: %s" % (label, str(e)[:120]))
            event("refused edit: " + label.split()[0])
            self._refused_cleanly(label, before, nb, e)
            return
        except Exception as e:
            raise Failure("building %s raised %s: %s\n%s" % (label, type(e).__name__, e, traceback.format_exc()))
        self._refused_cleanly("building the plan " + label, before, nb, "no write yet")   # building writes nothing
        if not plan.changed_files() and not plan.copies:
            self.log.append("nothing to change: %s" % label)
            return
        self.pending.append((label, keep(plan)))
        self.log.append("kept %s" % label)
        event("kept: " + label.split()[0])

    def _edit(self, label, fac, opts):
        self._keep(label, lambda: E.edit(ModData(self.data), self.campaign, fac, opts))

    def _map(self, label, changes):
        def build():
            plan = Plan(ModData(self.data), "map", "map", {})
            E.map_changes(plan, self.campaign, changes)
            return plan
        self._keep(label, build)

    # ------------------------------------------------------------------ the edits
    @rule(data=st.data())
    def keep_faction_values(self, data):
        fac = data.draw(st.sampled_from(self.editable), label="faction")
        opts = {}
        if data.draw(st.booleans(), label="denari?"):
            opts["denari"] = data.draw(st.integers(0, 10 ** 7), label="denari")
        if data.draw(st.booleans(), label="ai?"):
            opts["ai"] = data.draw(st.sampled_from(list(ai_choices(self.kind)) or ["balanced smith"]), label="ai")
        if fac != "slave" and data.draw(st.booleans(), label="playable?"):
            opts["playable"] = data.draw(st.booleans(), label="playable")
        regions = [s_.region for s_ in self.strat.faction(fac).settlements]
        if regions and data.draw(st.booleans(), label="capital?"):
            opts["capital"] = data.draw(st.sampled_from(regions), label="capital")
        if data.draw(st.booleans(), label="leader?"):
            pool = (self.mod.name_pool(fac) or {}).get("characters") or ["Nobody"]
            want = {"age": data.draw(st.integers(16, 90), label="age")}
            if data.draw(st.booleans(), label="rename?"):
                want["name"] = data.draw(st.sampled_from(sorted(pool)), label="leader name")
            opts[data.draw(st.sampled_from(["leader", "heir"]), label="role")] = want
        if opts:
            self._edit("values %s %r" % (fac, opts), fac, opts)

    @rule(data=st.data())
    def keep_faction_texts(self, data):
        fac = data.draw(st.sampled_from([f for f in self.editable if f != "slave"] or self.editable), label="faction")
        opts = {}
        for k in ("display_name", "short_name", "adjective", "description"):
            if data.draw(st.booleans(), label=k + "?"):
                opts[k] = data.draw(text_value, label=k)
        if data.draw(st.booleans(), label="colour?"):
            opts["primary_colour"] = tuple(data.draw(st.integers(0, 255), label="c") for _ in range(3))
        if opts:
            self._edit("texts %s %r" % (fac, opts), fac, opts)

    @rule(data=st.data())
    def keep_move(self, data):
        fac = data.draw(st.sampled_from(self.editable), label="faction")
        chars = self._chars(fac)
        if not chars:
            return
        c = data.draw(st.sampled_from(chars), label="character")
        to = self._tile_near(data, c.xy)
        self._edit("move %s %s %s->%s" % (fac, c.name, c.xy, to), fac,
                   {"moves": [{"name": c.name, "from": c.xy, "to": to}]})

    @rule(data=st.data())
    def keep_army_units(self, data):
        fac = data.draw(st.sampled_from(self.editable), label="faction")
        chars = self._chars(fac, army=True)
        if not chars:
            return
        c = data.draw(st.sampled_from(chars), label="character")
        units = self._units_of(data, fac, 0, 4)
        self._edit("army %s %s %r" % (fac, c.name, units), fac,
                   {"army_units": [{"name": c.name, "from": c.xy, "units": units}]})

    @rule(data=st.data())
    def keep_remove(self, data):
        fac = data.draw(st.sampled_from(self.editable), label="faction")
        chars = self._chars(fac)
        if not chars:
            return
        c = data.draw(st.sampled_from(chars), label="character")
        self._edit("remove %s %s" % (fac, c.name), fac, {"remove": [{"name": c.name, "from": c.xy}]})

    @rule(data=st.data())
    def keep_add_character(self, data):
        fac = data.draw(st.sampled_from(self.editable), label="faction")
        pool = (self.mod.name_pool(fac) or {}).get("characters") or ["Nobody"]
        regions = [s_.region for s_ in self.strat.faction(fac).settlements]
        near = self.tiles.get(data.draw(st.sampled_from(regions), label="near")) if regions else None
        ch = {"kind": "army", "name": data.draw(st.sampled_from(sorted(pool)), label="name"),
              "age": data.draw(st.integers(16, 70), label="age"), "units": self._units_of(data, fac, 0, 3),
              "xy": self._tile_near(data, near), "general": data.draw(st.booleans(), label="general")}
        self._edit("add %s %r" % (fac, ch), fac, {"characters": [ch]})

    @rule(data=st.data())
    def keep_garrison(self, data):
        fac = data.draw(st.sampled_from(self.editable), label="faction")
        regions = [s_.region for s_ in self.strat.faction(fac).settlements]
        if not regions:
            return
        r = data.draw(st.sampled_from(regions), label="region")
        units = self._units_of(data, fac, 0, 5)
        self._edit("garrison %s %s %r" % (fac, r, units), fac, {"garrisons": {r: units}})

    @rule(data=st.data())
    def keep_buildings(self, data):
        from campaign_editor.buildings import read_buildings
        fac = data.draw(st.sampled_from(self.editable), label="faction")
        regions = [s_.region for s_ in self.strat.faction(fac).settlements]
        edb = self.mod.file("edb")
        if not regions or not edb:
            return
        known = [(b.name, lv.name) for b in read_buildings(self.mod.load(edb)) for lv in b.levels]
        if not known:
            return
        r = data.draw(st.sampled_from(regions), label="region")
        picks = data.draw(st.lists(st.sampled_from(known), max_size=3, unique_by=lambda x: x[0]), label="buildings")
        self._edit("buildings %s %s %r" % (fac, r, picks), fac, {"buildings": {r: picks}})

    @rule(data=st.data())
    def keep_towns(self, data):
        fac = data.draw(st.sampled_from(self.editable), label="faction")
        own = [s_.region for s_ in self.strat.faction(fac).settlements]
        others = [s_.region for fb in self.strat.factions if fb.name != fac for s_ in fb.settlements]
        opts = {}
        if others and data.draw(st.booleans(), label="take?"):
            opts["take"] = [data.draw(st.sampled_from(others), label="take")]
        if own and data.draw(st.booleans(), label="give?"):
            to = data.draw(st.sampled_from([f for f in self.factions if f != fac] or [fac]), label="to")
            opts["give"] = {data.draw(st.sampled_from(own), label="give"): to}
        if opts:
            self._edit("towns %s %r" % (fac, opts), fac, opts)

    @rule(data=st.data())
    def keep_map_changes(self, data):
        changes = {}
        all_regions = [s_.region for fb in self.strat.factions for s_ in fb.settlements]
        if all_regions and data.draw(st.booleans(), label="owner?"):
            changes["owners"] = {data.draw(st.sampled_from(all_regions), label="region"):
                                 data.draw(st.sampled_from(self.factions), label="owner")}
        fac = data.draw(st.sampled_from(self.factions), label="faction")
        chars = self._chars(fac)
        if chars and data.draw(st.booleans(), label="move?"):
            c = data.draw(st.sampled_from(chars), label="who")
            changes["moves"] = {fac: [{"name": c.name, "from": c.xy, "to": self._tile_near(data, c.xy)}]}
        armies = self._chars(fac, army=True)
        if armies and data.draw(st.booleans(), label="units?"):
            c = data.draw(st.sampled_from(armies), label="army")
            changes["army_units"] = {fac: [{"name": c.name, "from": c.xy, "units": self._units_of(data, fac, 0, 3)}]}
        if chars and data.draw(st.booleans(), label="remove?"):
            c = data.draw(st.sampled_from(chars), label="gone")
            changes["remove"] = {fac: [{"name": c.name, "from": c.xy}]}
        if data.draw(st.booleans(), label="add?"):
            pool = (self.mod.name_pool(fac) or {}).get("characters") or ["Nobody"]
            regions = [s_.region for s_ in self.strat.faction(fac).settlements]
            near = self.tiles.get(data.draw(st.sampled_from(regions), label="near")) if regions else None
            changes["characters"] = {fac: [{"kind": "army", "name": data.draw(st.sampled_from(sorted(pool)),
                                                                              label="name"),
                                            "age": 30, "units": self._units_of(data, fac, 1, 2),
                                            "xy": self._tile_near(data, near)}]}
        if changes:
            self._map("map %r" % changes, changes)

    @precondition(lambda self: self.pending)
    @rule(data=st.data())
    def throw(self, data):
        i = data.draw(st.integers(0, len(self.pending) - 1), label="throw")
        self.log.append("thrown %s" % self.pending[i][0])
        del self.pending[i]

    # ------------------------------------------------------------------ one Apply writes every kept part
    @precondition(lambda self: self.pending)
    @rule()
    def apply(self):
        parts, self.pending = self.pending, []
        plans = [p for _, p in parts]
        expect = {path: f.dump() for path, f in kept_texts(plans).items()}
        group, all_in = [], True
        for label, plan in parts:
            before = common.tree(self.game)
            nb = len(backups(ModData(self.data)))
            try:
                plan = rebased(plan)
            except ValueError as e:                 # the same lines changed twice: said, this part not written
                self.log.append("rebase refused %s: %s" % (label, e))
                self._refused_cleanly("rebase of " + label, before, nb, e)
                all_in = False
                break
            try:
                bdir = plan.apply()
            except WriteError as e:
                self.log.append("write refused %s: %s" % (label, str(e)[:160]))
                event("write refused: " + label.split()[0])
                self._refused_cleanly("write of " + label, before, nb, e)
                all_in = False
                break
            except Exception as e:
                raise Failure("apply of %s raised %s: %s\n%s" % (label, type(e).__name__, e,
                                                                 traceback.format_exc()))
            self.log.append("written %s -> %s" % (label, os.path.basename(bdir)))
            event("written: " + label.split()[0])
            self._check_write(label, bdir, before, plan)
            self.history.append((bdir, before))
            group.append(bdir)
        if group:
            self.groups.append(group)
        if all_in:
            for path, data in expect.items():
                with open(path, "rb") as f:
                    now = f.read()
                if now != data:
                    self.log.append("KEPT-VIEW MISMATCH %s" % path)
                    raise Failure("kept_texts said %s would be written as\n  %s\nbut the write left it as\n  %s"
                                  % (self.mod.rel(path), checks.first_diff(data, now), ""))
        self._read()

    def _check_write(self, label, bdir, before, plan):
        after = common.tree(self.game)
        changed = common.diff_trees(before, after)
        manifest = read_manifest(bdir)
        named = {os.path.relpath(os.path.join(self.game, r), self.game).replace("\\", "/")
                 for r in manifest["modified"] + manifest["created"]}
        for path, what in changed:
            if path not in named:
                raise Failure("%s: %s %s but the backup's manifest does not name it (Restore cannot undo it)"
                              % (label, path, what))
        problems = []
        mod = ModData(self.data)
        size = checks.tga_size(mod.campaign_file(self.campaign, "map_regions.tga"))
        for path, what in changed:
            if what == "removed":
                continue
            b, a = before.get(path), after[path]
            if path.lower().endswith(".txt"):
                problems += checks.text_problems(path, b, a)
                try:
                    TextFile.from_bytes(path, a).texts()
                except Exception as e:
                    problems.append("%s: TextFile cannot read it: %r" % (path, e))
            if path.lower().endswith("descr_strat.txt"):
                problems += checks.strat_problems(b, a, size, path, self.kind == "medieval2")
            if "/text/" in path.lower() and path.lower().endswith(".txt"):
                problems += checks.table_problems(path, b, a)
        try:
            s = Strat(mod.load(mod.campaign_file(self.campaign, "descr_strat.txt")))
            sm = {n for n, _ in mod.factions()}
            rel = mod.rel(mod.campaign_file(self.campaign, "descr_strat.txt")).replace("\\", "/")
            old_s = Strat(TextFile.from_bytes("descr_strat.txt", before[rel])) if rel in before else None
            for fb in s.factions:          # every faction whose block this write changed is read back
                ob = old_s.faction(fb.name) if old_s else None
                same = ob is not None and old_s.lines[ob.start:ob.end] == s.lines[fb.start:fb.end]
                if fb.name in sm and (not same or fb.name == plan.new):
                    E.read_faction(mod, self.campaign, fb.name)
        except Exception as e:
            problems.append("the editor cannot read the mod back: %s: %s\n%s" % (type(e).__name__, e,
                                                                                   traceback.format_exc()))
        if problems:
            raise Failure("after writing %s:\n  %s" % (label, "\n  ".join(problems)))
        self._check_values(label, plan, mod)

    def _check_values(self, label, plan, mod):
        """What an edit set is what the editor reads back."""
        o = plan.opts
        if plan.new == "map" or not o:
            return
        try:
            now = E.read_faction(mod, self.campaign, plan.new)
        except Exception:
            return
        bad = []
        if o.get("denari") not in (None, "") and str(now.get("denari")) != str(int(o["denari"])):
            bad.append("denari %r read back as %r" % (o["denari"], now.get("denari")))
        if o.get("ai") and now.get("ai") != o["ai"]:
            bad.append("ai %r read back as %r" % (o["ai"], now.get("ai")))
        if o.get("playable") is not None and plan.new != "slave" and now.get("playable") != bool(o["playable"]):
            bad.append("playable %r read back as %r" % (o["playable"], now.get("playable")))
        if o.get("primary_colour") and tuple(now.get("primary_colour") or ()) != tuple(o["primary_colour"]):
            bad.append("primary colour %r read back as %r" % (o["primary_colour"], now.get("primary_colour")))
        if o.get("capital") and plan.new != "slave" and o["capital"] in (now.get("regions") or []) and now["regions"][0] != o["capital"]:
            bad.append("capital %r but the first town read back is %r" % (o["capital"], now["regions"][0]))
        for k in ("display_name", "description"):
            if o.get(k) and now.get(k) != o[k]:
                bad.append("%s %r read back as %r" % (k, o[k], now.get(k)))
        if bad:
            raise Failure("after writing %s the editor reads back other values: %s" % (label, "; ".join(bad)))

    # ------------------------------------------------------------------ undo / restore
    def _restore_check(self, label, target):
        order = [os.path.normcase(b) for b in backups(ModData(self.data))]
        mine = [os.path.normcase(b) for b, _ in reversed(self.history)]
        if order != mine:
            raise Failure("backups(mod) is not the writes newest first:\n  listed %s\n  written %s"
                          % ([os.path.basename(x) for x in order], [os.path.basename(x) for x in mine]))
        k = next(i for i, (b, _) in enumerate(self.history) if os.path.normcase(b) == os.path.normcase(target))
        want = self.history[k][1]
        try:
            restore_to(ModData(self.data), target)
        except Exception as e:
            raise Failure("%s of %s raised %s: %s\n%s" % (label, os.path.basename(target), type(e).__name__, e,
                                                          traceback.format_exc()))
        now = common.tree(self.game)
        d = common.diff_trees(want, now)
        if d:
            p, what = d[0]
            detail = checks.first_diff(want[p], now[p]) if what == "changed" else what
            raise Failure("%s of %s is not byte-exact: %d file(s) differ: %s\n  %s: %s"
                          % (label, os.path.basename(target), len(d), d[:6], p, detail))
        self.history = self.history[:k]
        self.groups = [g for g in ([x for x in g if any(os.path.normcase(x) == os.path.normcase(b)
                                                          for b, _ in self.history)] for g in self.groups) if g]
        self.log.append("%s %s ok" % (label, os.path.basename(target)))
        event("undone: " + label)
        self._read()

    @precondition(lambda self: self.groups and not self.pending)
    @rule(whole=st.booleans())
    def undo_write(self, whole):
        g = self.groups[-1]
        self._restore_check("undo write (%s)" % ("whole" if whole else "last part"), g[0] if whole else g[-1])

    @precondition(lambda self: self.history)
    @rule(data=st.data())
    def restore(self, data):
        i = data.draw(st.integers(0, len(self.history) - 1), label="backup")
        self._restore_check("restore", self.history[i][0])

    @invariant()
    def nothing_outside(self):
        if not hasattr(self, "root"):
            return
        if common.tree(os.path.join(self.root, "outside")) != self.outside_before:
            raise Failure("a file outside the game folder changed")
        extra = set(os.listdir(self.root)) - {"game", "outside"}
        if extra:
            raise Failure("written beside the game folder: %s" % sorted(extra))
        h = common.tree(common.HOME)
        new = set(h) - set(self.home_before)
        # the editor's own log in the isolated home may grow; nothing else
        bad = [p for p in new | {p for p in h if h[p] != self.home_before.get(p)} if not p.startswith("CampaignEditor_logs/")]
        if bad:
            raise Failure("written into the editor's home: %s" % sorted(bad))
        self.home_before = h


def _settings(n=EXAMPLES):
    return settings(max_examples=n, stateful_step_count=STEPS, deadline=None, print_blob=True,
                    suppress_health_check=list(HealthCheck), verbosity=Verbosity.normal,
                    database=None)


def make(kind, n):
    cls = type("EditChains_" + kind, (EditChains,), {"KIND": kind})
    cls.TestCase.settings = _settings(n)
    return cls


MiniChains = make("mini", EXAMPLES * 4)
TestMini = MiniChains.TestCase
if common.available("rome"):
    RomeChains = make("rome", EXAMPLES)
    TestRome = RomeChains.TestCase
    RomeRexChains = make("rome_rex", max(EXAMPLES // 2, 5))
    TestRomeRex = RomeRexChains.TestCase
if common.available("m2"):
    M2Chains = make("m2", EXAMPLES)
    TestM2 = M2Chains.TestCase
