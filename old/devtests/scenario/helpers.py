# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Small helpers of the scenario tests: lines compared word by word (the editor pads with tabs or spaces as the file
around it does - the game reads any whitespace), what one write added / removed against the pristine copy."""

import difflib
import os

import scen_env as C


def norm(line):
    return " ".join(line.split())


def lines_of(run, rel_or_path):
    p = rel_or_path if os.path.isabs(rel_or_path) else run.path(rel_or_path)
    return run.lines(p)


def pristine_lines(run, rel):
    p = os.path.join(C._PRISTINE[run.game], "data", *rel.split("/"))
    return run.lines(p) if os.path.exists(p) else []


def delta(run, rel):
    """(added, removed): the lines (word-normalised, blank ones left out) one write added and took away in data/rel,
    against the pristine copy, as difflib sees it."""
    a = [norm(x) for x in pristine_lines(run, rel)]
    p = run.path(rel)
    b = [norm(x) for x in run.lines(p)] if os.path.exists(p) else []
    added, removed = [], []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag in ("replace", "delete"):
            removed += [x for x in a[i1:i2] if x]
        if tag in ("replace", "insert"):
            added += [x for x in b[j1:j2] if x]
    # a line moved (removed here, added there) is no change of content
    for x in list(added):
        if x in removed:
            added.remove(x)
            removed.remove(x)
    return added, removed


def has(run, rel, line):
    want = norm(line)
    return any(norm(x) == want for x in lines_of(run, rel))


def block_after(run, rel, head, stop=lambda l: not l.strip()):
    """The lines after the first line whose words equal head's, up to the first line stop() says ends it."""
    ls = lines_of(run, rel)
    want = norm(head)
    for i, l in enumerate(ls):
        if norm(l) == want:
            out = []
            for x in ls[i + 1:]:
                if stop(x):
                    break
                out.append(norm(x))
            return out
    raise AssertionError("no line '%s' in %s" % (head, rel))


def rel_of(run, path):
    return os.path.relpath(path, run.data).replace("\\", "/")


def strat_rel(run):
    return rel_of(run, run.strat())


def camp_rel(run, name):
    return rel_of(run, run.mod.campaign_file(run.campaign, name))


def text_rel(run, name):
    p = run.mod.text_file(name)
    assert p, "no text file %s" % name
    return rel_of(run, p)


def text_value(run, rel, key):
    """The value of {key} in a text file (the words after the closing brace, stripped), or None."""
    head = "{%s}" % key.lower()
    for l in lines_of(run, rel):
        s = l.lstrip("﻿¬").lstrip()
        if s.lower().startswith(head):
            return s[len(head):].strip()
    return None


def ctx(run):
    """The selftest's picks for this game (template, edited, other faction, the new faction's name ...), the same
    the Test mod tool makes - deterministic (its random numbers are seeded)."""
    from campaign_editor import selftest as ST
    work = os.path.join(run.root, "_work")
    os.makedirs(work, exist_ok=True)
    return ST.Ctx(run.data, run.campaign, work)


def char_line(run, name, kind, age, xy):
    """A character line as the editor writes it for this game."""
    if run.m2:
        return "character %s, %s, male, age %d, x %d, y %d" % (name, kind, age, xy[0], xy[1])
    return "character %s, %s, age %d, , x %d, y %d" % (name, kind, age, xy[0], xy[1])


def owners(run):
    from campaign_editor.strat import Strat
    return Strat(run.fresh().load(run.strat())).owners()
