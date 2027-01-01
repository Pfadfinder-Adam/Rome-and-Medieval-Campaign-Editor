# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Kept parts (the window's session list) that all touch towns and the armies in them, each built on the same files,
then written by one Apply (rebased one after the other, as gui.App._write does). Small and fast (the minimod), so
many orders are tried. Properties: every part written leaves a descr_strat that passes the checks of checks.py;
a part refused leaves the files as they were; Undo of the whole write is byte-exact."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402  (isolation first)
import checks  # noqa: E402

from hypothesis import HealthCheck, given, settings, strategies as st  # noqa: E402

from campaign_editor import edit as E  # noqa: E402
from campaign_editor.moddata import ModData  # noqa: E402
from campaign_editor.plan import Plan, keep, kept_texts, rebased, restore_to  # noqa: E402
from campaign_editor.textio import WriteError  # noqa: E402

FACS = ["alpha", "slave"]
REGIONS = ["A_R", "B_R"]

op = st.one_of(
    st.tuples(st.just("take"), st.sampled_from(FACS), st.sampled_from(REGIONS)),
    st.tuples(st.just("give"), st.sampled_from(FACS), st.sampled_from(REGIONS), st.sampled_from(FACS)),
    st.tuples(st.just("owner"), st.sampled_from(REGIONS), st.sampled_from(FACS)),
    st.tuples(st.just("garrison"), st.sampled_from(FACS), st.sampled_from(REGIONS),
              st.lists(st.sampled_from(["alpha general", "rebel spear"]), max_size=3)),
    st.tuples(st.just("capital"), st.sampled_from(REGIONS)),
)


def build(data, o):
    mod = ModData(data)
    if o[0] == "take":
        return E.edit(mod, "test", o[1], {"take": [o[2]]})
    if o[0] == "give":
        return E.edit(mod, "test", o[1], {"give": {o[2]: o[3]}})
    if o[0] == "owner":
        p = Plan(mod, "map", "map", {})
        E.map_changes(p, "test", {"owners": {o[1]: o[2]}})
        return p
    if o[0] == "garrison":
        return E.edit(mod, "test", o[1], {"garrisons": {o[2]: o[3]}})
    if o[0] == "capital":
        return E.edit(mod, "test", "alpha", {"capital": o[1]})
    raise AssertionError(o)


@settings(max_examples=int(os.environ.get("PROP_PARTS_EXAMPLES", "200")), deadline=None, print_blob=True,
          database=None, suppress_health_check=list(HealthCheck))
@given(ops=st.lists(op, min_size=2, max_size=3))
def test_kept_town_parts(ops):
    import shutil
    root, game = common.fresh_game("mini")
    try:
        _parts(game, ops)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _parts(game, ops):
    data = os.path.join(game, "data")
    base = common.tree(game)
    plans = []
    for o in ops:
        try:
            p = build(data, o)
        except ValueError:
            continue
        if p.changed_files():
            plans.append((o, keep(p)))
    expect = kept_texts([p for _, p in plans])
    first = None
    written = []
    for o, p in plans:
        before = common.tree(game)
        try:
            p = rebased(p)
            bdir = p.apply()
        except (ValueError, WriteError):
            assert common.tree(game) == before, "refused part %r changed files" % (o,)
            break
        written.append(o)
        first = first or bdir
        after = common.tree(game)
        rel = "data/world/maps/campaign/test/descr_strat.txt"
        probs = checks.strat_problems(before[rel], after[rel], (4, 4), rel)
        probs += checks.text_problems(rel, before[rel], after[rel])
        assert not probs, "parts %r: after writing %r:\n  %s\n--- file now:\n%s" % (
            [x for x, _ in plans], o, "\n  ".join(probs), after[rel].decode("latin-1"))
    else:
        for path, f in expect.items():
            with open(path, "rb") as fh:
                now = fh.read()
            assert now == f.dump(), "kept_texts (what the windows show before the write) differs from the write " \
                                    "of %r in %s:\n%s" % (written, path, checks.first_diff(f.dump(), now))
    if first:
        restore_to(ModData(data), first)
        assert common.tree(game) == base, common.diff_trees(base, common.tree(game))


@settings(max_examples=int(os.environ.get("PROP_PARTS_EXAMPLES", "200")), deadline=None, print_blob=True,
          database=None, suppress_health_check=list(HealthCheck))
@given(written=op, kept=op)
def test_restore_while_a_part_is_kept(written, kept):
    """Tools > Restore a backup while a window's change waits in the session list (gui.App.restore asks nothing
    about waiting parts, unlike 'Undo this write'), then Apply: the kept part is laid over the restored files."""
    import shutil
    root, game = common.fresh_game("mini")
    try:
        data = os.path.join(game, "data")
        rel = "data/world/maps/campaign/test/descr_strat.txt"
        try:
            bdir = build(data, written).apply()
        except (ValueError, WriteError):
            return
        try:
            p = keep(build(data, kept))
        except ValueError:
            return
        if not p.changed_files():
            return
        restore_to(ModData(data), bdir)
        before = common.tree(game)
        try:
            rebased(p).apply()
        except (ValueError, WriteError):
            assert common.tree(game) == before
            return
        after = common.tree(game)
        probs = checks.strat_problems(before[rel], after[rel], (4, 4), rel)
        assert not probs, "written %r, kept %r, Restore, Apply:\n  %s\n--- descr_strat now:\n%s" % (
            written, kept, "\n  ".join(probs), after[rel].decode("latin-1").replace("\r", ""))
    finally:
        shutil.rmtree(root, ignore_errors=True)
