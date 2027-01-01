# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""pytest fixtures of the scenario tests - the environment (isolation, game copies) is scen_env.py."""

import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scen_env as E  # noqa: E402  (sets log._home first)
from scen_env import Run, pristine, SESSION, _PRISTINE  # noqa: E402,F401

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import harness  # noqa: E402  (devtests/harness.py)


@pytest.fixture(params=["rome", "m2"])
def run(request):
    game = request.param
    src = pristine(game)
    name = request.node.name.replace("[", "_").replace("]", "").replace("/", "_")[:80]
    dst = os.path.join(SESSION, name)
    shutil.copytree(src, dst)
    r = Run(game, dst)
    yield r
    if os.environ.get("RMCE_SCENARIO_KEEP") != "1" and not getattr(request.node, "rep_failed", False):
        shutil.rmtree(dst, ignore_errors=True)


@pytest.fixture
def rome(request):
    src = pristine("rome")
    dst = os.path.join(SESSION, request.node.name[:80] + "_rome")
    shutil.copytree(src, dst)
    yield Run("rome", dst)
    shutil.rmtree(dst, ignore_errors=True)


@pytest.fixture
def m2(request):
    src = pristine("m2")
    dst = os.path.join(SESSION, request.node.name[:80] + "_m2")
    shutil.copytree(src, dst)
    yield Run("m2", dst)
    shutil.rmtree(dst, ignore_errors=True)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    out = yield
    rep = out.get_result()
    if rep.when == "call" and rep.failed:
        item.rep_failed = True                 # keep the run folder of a failed test to look at


# ---- the Tk App: every dialog answered by the shared harness (devtests/harness.py), nothing launched ----
ANSWERS = {}            # per test: {words in the question: answer}; else the harness's default answer


def scripted(kind, title, text, options):
    for words, got in ANSWERS.items():
        if words in text or words == kind:
            return got
    return harness.default_answer(kind, title, text, options)


# the tests drive the window without its mainloop (a write of the real data takes longer than 10 s): the watchdog
# would call every such write a hang - it waits 5 minutes here (a real hang: a window waiting for a person)
harness.HANG_MAX = 300.0
H = harness.install(answer=scripted, offscreen=True, home=E.HOME)     # before campaign_editor.gui is imported


@pytest.fixture
def dialogs(monkeypatch):
    """The harness's record of this test's dialogs (H.dialogs from here on); no game, browser or file opened."""
    import subprocess
    import webbrowser
    ANSWERS.clear()
    ANSWERS["Make your own mod folder first?"] = 1      # 'Write here': the run copy is the game's own data
    H.dialogs[:] = []
    H.failures[:] = []
    launched = []
    monkeypatch.setattr(webbrowser, "open", lambda *a, **k: launched.append(("webbrowser.open", a)) or True)
    if hasattr(os, "startfile"):
        monkeypatch.setattr(os, "startfile", lambda *a, **k: launched.append(("os.startfile", a)))

    def no_popen(*a, **kw):
        launched.append(("subprocess.Popen", a))
        raise AssertionError("a process was to be started: %r" % (a,))
    monkeypatch.setattr(subprocess, "Popen", no_popen)
    H.launched = launched
    yield H
    ANSWERS.clear()


@pytest.fixture
def app(dialogs):
    """gui.App watched by the harness (off-screen); the plan hooks it adds are taken out again afterwards. A test
    fails when the harness recorded a failure (fault window, error box, callback exception, hang)."""
    from campaign_editor import plan as P
    before, written = list(P.BEFORE), list(P.WRITTEN)
    from campaign_editor import gui
    try:
        a = gui.App()
    except Exception as e:                       # no display
        pytest.skip("no Tk window: %s" % e)
    H.watch(a)
    yield a
    H.stop()
    try:
        a.destroy()
    except Exception:
        pass
    P.BEFORE[:] = before
    P.WRITTEN[:] = written
    assert H.failures == [], H.failures
    assert H.launched == [], H.launched


def pytest_sessionfinish(session, exitstatus):
    if os.environ.get("RMCE_SCENARIO_KEEP") == "1":
        return
    for n in list(_PRISTINE.values()):
        shutil.rmtree(n, ignore_errors=True)
    # the session folder stays only when a failed test's run folder is in it
    left = [n for n in os.listdir(SESSION) if n not in ("_editor_home",)]
    if not left:
        shutil.rmtree(SESSION, ignore_errors=True)


