# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""The campaign's own script (campaign_script.txt, both games): its top-level pieces between `script` and
`end_script` - a monitor (monitor_event / monitor_conditions ... end_monitor), a while / if block, or one line
(declare_counter, a command) - with the comments right above each, so a modder can see them and take any out (one,
the picked ones, or all). The `script` / `end_script` frame always stays: the game still finds the file it was told
to read."""

from .textio import strip_comment, tokens

OPENS = {"monitor_event": "end_monitor", "monitor_conditions": "end_monitor", "while": "end_while", "if": "end_if"}
CLOSES = set(OPENS.values())


def path_of(mod, campaign):
    return mod.in_campaign(campaign, "campaign_script.txt")


def read(f):
    """[{'id', 'kind', 'first', 'span': (a, b), 'lines'}] - the pieces in file order; id = 'kind@line' (1-based)."""
    texts = f.texts()
    start = next((i for i, l in enumerate(texts) if tokens(l)[:1] == ["script"]), None)
    if start is None:
        return []
    end = next((i for i in range(len(texts) - 1, start, -1) if tokens(texts[i])[:1] == ["end_script"]), len(texts))
    out, i, notes = [], start + 1, None
    while i < end:
        t = tokens(texts[i])
        if not t:
            if not texts[i].strip():
                notes = None                            # a blank line parts a comment from what follows
            elif notes is None:
                notes = i                               # a comment right above the next piece goes with it
            i += 1
            continue
        a = notes if notes is not None else i
        notes = None
        if t[0] in OPENS:
            depth, j = 0, i
            while j < end:
                w = tokens(texts[j])[:1]
                if w and w[0] in OPENS:
                    depth += 1
                elif w and w[0] in CLOSES:
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            b = min(j + 1, end)
        else:
            b = i + 1
        out.append({"id": "%s@%d" % (t[0], i + 1), "kind": t[0], "first": strip_comment(texts[i]).strip(),
                    "span": (a, b), "lines": b - a})
        i = b
    return out


def plan_remove(plan, path, ids):
    """The pieces named (ids of read) taken out of campaign_script.txt, the blank lines after each with it; the
    script / end_script frame kept. Returns how many."""
    f = plan.edit(path)
    gone = [p for p in read(f) if p["id"] in set(ids)]
    for p in sorted(gone, key=lambda p: -p["span"][0]):     # from the end: the earlier lines keep their place
        a, b = p["span"]
        while b < len(f) and not f.text(b).strip():
            b += 1
        f.delete(a, b)
    left = read(f)
    if (any(p["kind"] == "wait_monitors" for p in gone) and not any(p["kind"] == "wait_monitors" for p in left)
            and any(p["kind"] in ("monitor_event", "monitor_conditions") for p in left)):
        # without it the script runs to its end at once and every monitor of it stops with it, silently
        plan.warn(f, "wait_monitors is taken out but %d monitor(s) stay - without it the script ends at once and "
                     "its monitors never react; keep it (it is the last line before end_script)"
                  % sum(1 for p in left if p["kind"] in ("monitor_event", "monitor_conditions")))
    # a counter whose declare_counter is taken out while a piece that stays still reads or sets it: the game looks it up
    # and finds nothing (I_CompareCounter: 'Counter ... doesn't exist', then reads through the missing value - the
    # game stops when that monitor is tested)
    kept = set()
    for p in left:
        if p["kind"] != "declare_counter":
            a, b = p["span"]
            for line in f.texts()[a:b]:
                kept.update(tokens(strip_comment(line)))
    still = sorted({p["first"].split()[1] for p in gone if p["kind"] == "declare_counter" and len(p["first"].split()) > 1
                    and p["first"].split()[1] in kept}
                   - {p["first"].split()[1] for p in left if p["kind"] == "declare_counter"
                      and len(p["first"].split()) > 1})
    if still:
        plan.warn(f, "declare_counter taken out for %s, but the script that stays still uses %s - the game stops "
                     "when it looks for a counter that was never declared; keep the declare_counter line, or take "
                     "out the pieces that use it too" % (", ".join(still), "it" if len(still) == 1 else "them"))
    if gone:
        plan.note(f, "%d piece(s) of the campaign script taken out: %s" % (
            len(gone), ", ".join(p["first"][:40] for p in gone[:5]) + (" ..." if len(gone) > 5 else "")))
    return len(gone)
