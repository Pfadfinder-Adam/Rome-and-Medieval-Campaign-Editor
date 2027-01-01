# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Validity checks of game files after a write: the editor's own readers, and simple independent checks."""

import codecs
import re
import struct

import common  # noqa: F401  (isolation first)
from campaign_editor.textio import TextFile
from campaign_editor import strat as S

RE_CHAR_XY = re.compile(r"\bx\s+(-?\d+)\s*,\s*y\s+(-?\d+)")
RE_KEY = re.compile(r"^\{([^}]*)\}")


def tga_size(path):
    with open(path, "rb") as f:
        head = f.read(18)
    return struct.unpack("<HH", head[12:16])


def endings(data):
    """(crlf, lone lf, lone cr) of a file's text (UTF-16 decoded first)."""
    if data.startswith(codecs.BOM_UTF16_LE):
        t = data[2:].decode("utf-16-le", "replace")
    elif len(data) > 1 and data[1:2] == b"\x00":
        t = data.decode("utf-16-le", "replace")
    else:
        t = data.decode("latin-1")
    crlf = t.count("\r\n")
    return crlf, t.count("\n") - crlf, t.count("\r") - crlf


def bom(data):
    for b in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE, codecs.BOM_UTF8):
        if data.startswith(b):
            return b
    return b""


def text_problems(rel, before, after):
    """Encoding and line endings kept: [problem]."""
    out = []
    if before is None:
        return out
    if bom(before) != bom(after):
        out.append("%s: BOM changed %r -> %r" % (rel, bom(before), bom(after)))
    if bom(before) == codecs.BOM_UTF16_LE:
        try:
            after[2:].decode("utf-16-le")
        except UnicodeDecodeError as e:
            out.append("%s: no longer valid UTF-16LE: %s" % (rel, e))
        if len(after) % 2:
            out.append("%s: UTF-16 file of odd length %d" % (rel, len(after)))
    elif bom(before) == b"":
        try:
            before.decode("utf-8")
            was_utf8 = True
        except UnicodeDecodeError:
            was_utf8 = False
        if was_utf8 and any(b >= 0x80 for b in before):     # a real UTF-8 file stays UTF-8
            try:
                after.decode("utf-8")
            except UnicodeDecodeError as e:
                out.append("%s: was UTF-8 (non-ASCII), now not valid UTF-8: %s" % (rel, e))
    b, a = endings(before), endings(after)
    if b[1] == 0 and b[0] > 0 and (a[1] or a[2]):
        out.append("%s: CRLF file got %d bare LF and %d bare CR line ending(s)" % (rel, a[1], a[2]))
    if b[0] == 0 and b[1] > 0 and a[0]:
        out.append("%s: LF file got %d CRLF line ending(s)" % (rel, a[0]))
    return out


def _strip(line):
    return line.split(";", 1)[0]


def strat_independent(texts):
    """Independent look at descr_strat.txt lines: brace depth, character coordinates, faction blocks.
    -> (problems, {character line: (x, y)})"""
    out, depth, coords = [], 0, {}
    for i, l in enumerate(texts):
        code = _strip(l)
        depth += code.count("{") - code.count("}")
        if depth < 0:
            out.append("line %d: '}' without '{'" % (i + 1))
            depth = 0
        if code.strip().startswith("character") and not code.strip().startswith("character_record"):
            m = RE_CHAR_XY.search(code)
            if m:
                coords[i] = (int(m.group(1)), int(m.group(2)))
    if depth:
        out.append("braces unbalanced at the end: depth %d" % depth)
    return out, coords


def strat_problems(before_bytes, after_bytes, map_size, path="descr_strat.txt", mixed=False):
    """Everything wrong in the written descr_strat that was not wrong before: [problem]."""
    out = []
    a = TextFile.from_bytes(path, after_bytes)
    b = TextFile.from_bytes(path, before_bytes) if before_bytes is not None else None
    try:
        sa = S.Strat(a)
    except Exception as e:
        return ["descr_strat no longer parses with Strat(): %r" % e]
    sb = S.Strat(b) if b is not None else None
    ind_a, coords_a = strat_independent(a.texts())
    ind_b, _ = strat_independent(b.texts()) if b is not None else ([], {})
    out += ["independent: " + p for p in ind_a if p not in ind_b]
    old_lines = set(b.texts()) if b is not None else set()
    w, h = map_size
    for i, (x, y) in coords_a.items():
        line = a.texts()[i]
        if line in old_lines:
            continue
        if not (0 <= x < w and 0 <= y < h):
            out.append("new/changed character line %d off the %dx%d map: %r" % (i + 1, w, h, line))
    for name, fn in (("duplicate names", S.duplicate_names), ("empty armies", S.empty_armies),
                     ("unlisted factions", S.unlisted_factions), ("playable without block", S.playable_without_block)):
        new = set(map(repr, fn(sa))) - (set(map(repr, fn(sb))) if sb else set())
        if new:
            out.append("%s new after the write: %s" % (name, sorted(new)[:5]))
    new_tiles = {xy: n for xy, n in S.shared_army_tiles(sa).items()
                 if set(n) - set((S.shared_army_tiles(sb) if sb else {}).get(xy, []))}
    if new_tiles:
        out.append("two armies on one tile, new: %s" % sorted(new_tiles.items())[:3])
    new_stray = {w.split(" (line ")[0] for _, w in S.stray_units(sa)} - \
        ({w.split(" (line ")[0] for _, w in S.stray_units(sb)} if sb else set())
    if new_stray:
        out.append("stray units new: %s" % sorted(new_stray)[:3])
    after_tree = set(S.characters_after_tree(sa, mixed)) - (set(S.characters_after_tree(sb, mixed)) if sb else set())
    if after_tree:
        out.append("characters after the family tree, new: %s" % sorted(after_tree))
    # the settlement blocks: every region once
    regions = [st.region for fb in sa.factions for st in fb.settlements]
    dup = {r for r in regions if regions.count(r) > 1}
    old_regions = [st.region for fb in sb.factions for st in fb.settlements] if sb else []
    dup -= {r for r in old_regions if old_regions.count(r) > 1}
    if dup:
        out.append("a region with two settlement blocks: %s" % sorted(dup))
    return out


def table_problems(rel, before, after):
    """A string table (.txt under text/): duplicate keys new after the write, keys unreadable."""
    def keys(data):
        f = TextFile.from_bytes(rel, data)
        return [m.group(1) for l in f.texts() for m in [RE_KEY.match(l.strip())] if m]
    out = []
    ka = keys(after)
    kb = keys(before) if before is not None else []
    dup = {k for k in ka if ka.count(k) > 1} - {k for k in kb if kb.count(k) > 1}
    if dup:
        out.append("%s: duplicate keys new: %s" % (rel, sorted(dup)[:5]))
    lost = set(kb) - set(ka)
    if lost:
        out.append("%s: keys lost: %s" % (rel, sorted(lost)[:5]))
    return out
