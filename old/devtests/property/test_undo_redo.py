# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Undo / Redo of the window's pending changes (gui.App.snapshot / remember / undo / redo / _restore), driven with
the REAL methods of gui.App on a stand-in object (no Tk window is made: the widget refreshes are no-ops).

Model: every kept change is preceded by remember() (as the window does). Properties:
  - Undo puts back the pending state as it was before the last change that changed something
  - Undo then Redo returns to the same pending state (deep-equal)
  - a new change after Undo drops the Redo steps
  - Undo / Redo never leave a state that shares mutable objects with the stacks (a later change in place must not
    alter a remembered step)
"""

import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402,F401  (isolation first)

from hypothesis import HealthCheck, settings, strategies as st  # noqa: E402
from hypothesis.stateful import RuleBasedStateMachine, invariant, rule, initialize  # noqa: E402

from campaign_editor import gui  # noqa: E402

App = gui.App
KEYS = App.UNDO_KEYS


class _Var:
    def __init__(self, v=""):
        self.v = v

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


class _Victory:
    def __init__(self):
        self.faction, self.cond = "alpha", {"hold_regions": ["A_R"], "take_regions": 10}

    def show(self):
        pass


def stand_in():
    o = types.SimpleNamespace()
    for k in KEYS:
        setattr(o, k, [] if k in ("chosen", "field", "removed_existing", "new_regions", "new_religions",
                                  "res_removed", "res_added", "fort_removed", "fort_added", "ports_gone") else {})
    o.UNDO_KEYS = KEYS
    o.FACTION_TABS = App.FACTION_TABS
    o._family_open = False
    o.v = {"capital": _Var("A_R")}
    o.victory = _Victory()
    o.undo_stack, o.redo_stack = [], []
    o.status = _Var()
    o.status.set = o.status.set
    for name in ("refresh_chosen", "refresh_name_combos", "refresh_field", "fill_towns"):
        setattr(o, name, lambda: None)
    o.tab_name = lambda: ""
    o._typing = lambda: False
    o._in_window = lambda redo=False: False
    o._in_editor = lambda redo=False: False
    for name in ("snapshot", "remember", "_restore", "undo", "redo"):
        setattr(o, name, types.MethodType(getattr(App, name), o))
    return o


values = st.recursive(st.one_of(st.integers(-3, 3), st.sampled_from(["A_R", "B_R", "alpha", "slave"])),
                      lambda inner: st.one_of(st.lists(inner, max_size=3),
                                              st.dictionaries(st.sampled_from(["a", "b", "c"]), inner, max_size=3)),
                      max_leaves=6)


class UndoRedo(RuleBasedStateMachine):
    @initialize()
    def setup(self):
        self.app = stand_in()
        self.past, self.future = [], []          # the model: states to go back to / forward to

    def state(self):
        return self.app.snapshot()

    @rule(key=st.sampled_from(KEYS), value=values, in_place=st.booleans())
    def change(self, key, value, in_place):
        """A change the window keeps: remember() first, then the value set (replaced, or changed in place like the
        window's dict.update / list.append do)."""
        before = self.state()
        self.app.remember()
        cur = getattr(self.app, key)
        if in_place and isinstance(cur, dict):
            cur["k%d" % len(cur)] = value
        elif in_place and isinstance(cur, list):
            cur.append(value)
        elif key == "dip_set":
            cur.clear()
            cur.update({"x": value})
        else:
            setattr(self.app, key, value if isinstance(value, type(cur)) else type(cur)())
        if not self.past or self.past[-1] != before:
            self.past.append(before)
            self.future = []

    @rule(capital=st.sampled_from(["A_R", "B_R", ""]))
    def change_capital(self, capital):
        before = self.state()
        self.app.remember()
        self.app.v["capital"].set(capital)
        if not self.past or self.past[-1] != before:
            self.past.append(before)
            self.future = []

    @rule()
    def undo(self):
        now = self.state()
        self.app.undo()
        while self.past and self.past[-1] == now:
            self.past.pop()
        if self.past:
            want = self.past.pop()
            self.future.append(now)
            assert self.state() == want, "Undo did not put back the state before the last change:\n  want %r\n  " \
                                         "got  %r" % (want, self.state())
        else:
            assert self.state() == now, "Undo with nothing to undo changed the state"

    @rule()
    def undo_redo(self):
        """Undo then Redo: the same pending state as before both."""
        now = self.state()
        self.undo()
        if self.state() != now:
            self.redo()
            assert self.state() == now, "Undo then Redo is not the state before:\n  want %r\n  got  %r" \
                                        % (now, self.state())

    @rule()
    def redo(self):
        now = self.state()
        self.app.redo()
        if self.future:
            want = self.future.pop()
            self.past.append(now)
            assert self.state() == want, "Redo did not bring back the undone state:\n  want %r\n  got  %r" \
                                         % (want, self.state())
        else:
            assert self.state() == now, "Redo with nothing to redo changed the state"

    @invariant()
    def steps_not_shared(self):
        """A remembered step is a copy: changing the live state in place never changes it."""
        if not hasattr(self, "app") or not self.app.undo_stack:
            return
        def ids(x, out):
            if isinstance(x, (dict, list)):
                out.add(id(x))
                for v in (x.values() if isinstance(x, dict) else x):
                    ids(v, out)
            return out
        live = set()
        for k in KEYS:
            ids(getattr(self.app, k), live)
        for stack in (self.app.undo_stack, self.app.redo_stack):
            for step in stack:
                shared = live & ids({k: step[k] for k in KEYS}, set())
                assert not shared, "a remembered step shares %d mutable object(s) with the live state" % len(shared)


UndoRedo.TestCase.settings = settings(max_examples=int(os.environ.get("PROP_UNDO_EXAMPLES", "300")),
                                      stateful_step_count=30, deadline=None, print_blob=True, database=None,
                                      suppress_health_check=list(HealthCheck))
TestUndoRedo = UndoRedo.TestCase
