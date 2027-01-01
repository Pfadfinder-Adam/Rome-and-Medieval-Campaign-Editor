# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Command line: describe the faction in a JSON file, preview, apply, restore.

    python -m campaign_editor new  saba.json --data "C:/Games/RTW/HLR/data" [--apply]
    python -m campaign_editor list --data ...            factions, campaigns, backups
    python -m campaign_editor towns --data ... [--campaign imperial_campaign] [--owner slave]
    python -m campaign_editor names --data ... parthia   the name lists a leader can use
    python -m campaign_editor restore --data ... [backup folder]
"""

import argparse
import json
import sys

from .build import build
from .moddata import ModData
from .plan import backups, restore_to
from .newmod import create_mod, slim
from .scan import scan
from .strat import Strat

EXAMPLE = {
    "campaign": "imperial_campaign",
    "template": "parthia",
    "name": "saba",
    "display_name": "Sabaean Kingdom",
    "short_name": "Saba",
    "adjective": "Sabaean",
    "description": "",
    "long_description": "",
    "primary_colour": [150, 90, 23],
    "secondary_colour": [220, 194, 166],
    "copy_triggers": False,
    "copy_art": True,
    "start": {
        "regions": ["Mariba_R", "Sanaa_R", "Sapphar_R"],
        "capital": "Mariba_R",
        "leader": {"name": "Pacorus Arsacid", "age": 45},
        "heir": {"name": "Oxynta Arsacid", "age": 22},
        "denari": 6000,
        "playable": True,
        "diplomacy": "neutral",
        "army_mode": "balanced",
        "garrison": "replace"
    }
}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="campaign_editor", description="Add a new faction to a Rome: Total War mod.")
    ap.add_argument("command", choices=["new", "list", "towns", "names", "restore", "example", "scan", "newmod", "slim",
                                        "manifest", "selfcheck"])
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--data", help="the mod's data folder (or the mod folder)")
    ap.add_argument("--campaign", default="imperial_campaign")
    ap.add_argument("--owner", help="towns: only this owner")
    ap.add_argument("--apply", action="store_true", help="new: write the changes (default: preview only)")
    ap.add_argument("--copy-all", action="store_true", help="newmod: copy every file instead of hard links")
    a = ap.parse_intermixed_args(argv)

    if a.command == "selfcheck":                  # selfcheck [report file]: the editor checks itself (CI runs the exe)
        from .selfcheck import main as selfcheck
        return selfcheck(a.arg)
    if a.command == "example":
        print(json.dumps(EXAMPLE, indent=2))
        return 0
    if a.command == "manifest":
        from .scan import make_manifest
        out, n, skipped = make_manifest(a.arg or ".", progress=lambda k: print("  %d files..." % k, end="\r"))
        print("\nwrote %s: %d game file(s); mod folders left out: %s" % (out, n, ", ".join(skipped) or "none"))
        return 0
    if not a.data:
        ap.error("--data is required")
    mod = ModData(a.data)

    if a.command == "list":
        print("data folder:", mod.data)
        print("campaigns:  ", ", ".join(mod.campaigns()))
        print("factions:   ", ", ".join(n for n, _ in mod.factions()))
        for b in backups(mod):
            print("backup:     ", b)
        return 0
    if a.command == "towns":
        strat = Strat(mod.load(mod.campaign_file(a.campaign, "descr_strat.txt")))
        regions = mod.regions(a.campaign)
        for region, owner in sorted(strat.owners().items(), key=lambda x: (x[1], x[0])):
            if a.owner and owner != a.owner:
                continue
            print("%-24s %-24s %s" % (region, regions.get(region, {}).get("settlement", "?"), owner))
        return 0
    if a.command == "names":
        pool = mod.name_pool(a.arg)
        for k in ("characters", "surnames"):
            print("%s (%d):" % (k, len(pool.get(k, []))))
            print("   " + ", ".join(pool.get(k, [])))
        return 0
    if a.command == "newmod":
        if not a.arg:
            ap.error("newmod needs a name: newmod HLR_Saba --data PATH")
        data, st = create_mod(mod.data, a.arg, a.copy_all)
        print("made %s from %s: %d linked, %d copied" % (st["target"], st["base"], st["linked"], st["copied"]))
        print("new data folder:", data)
        return 0
    if a.command == "slim":
        print("removed %d file(s) identical to the game's own" % slim(mod.data))
        return 0
    if a.command == "scan":
        if not a.arg:
            ap.error("scan needs a faction: scan gaetulii --data PATH")
        print(scan(mod, a.arg, a.campaign).report())
        return 0
    if a.command == "restore":
        target = a.arg or (backups(mod) or [None])[0]
        if not target:
            print("no backup to restore")
            return 1
        ms = restore_to(mod, target)       # an older backup takes every newer one with it
        print("restored %d backup(s) down to %s: %d file(s) back, %d created removed" % (
            len(ms), target, sum(len(m["modified"]) for m in ms), sum(len(m["created"]) for m in ms)))
        return 0

    with open(a.arg, encoding="utf-8") as f:
        cfg = json.load(f)
    opts = {k: v for k, v in cfg.items() if k not in ("campaign", "template", "name")}
    plan = build(mod, cfg.get("campaign", a.campaign), cfg["template"], cfg["name"], opts)
    print(plan.report())
    if a.apply:
        print("\nbackup written to", plan.apply())
    else:
        print("\n(preview only - add --apply to write)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
