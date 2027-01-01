# Required Notice: Copyright (C) 2026 Pfadfinder (Adam) - RMCE (Rome and Medieval Campaign Editor) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder
# License: PolyForm Noncommercial 1.0.0 with the additional terms in LICENSE - see LICENSE and AGENTS.md in the repository.
"""Every failure of the result files grouped by signature: python summary.py [results/*.json]"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run import signature  # noqa: E402

files = sys.argv[1:] or sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "*.json")))
groups = {}
for p in files:
    if p.endswith(".shrunk.json"):
        continue
    try:
        d = json.load(open(p, encoding="utf-8"))  # noqa: SIM115
    except (OSError, ValueError):
        continue
    for f in d.get("failures", []):
        groups.setdefault(signature(f), []).append((os.path.basename(p), f["step"], f))
for sig, hits in sorted(groups.items(), key=lambda kv: -len(kv[1])):
    print("%4d  %s" % (len(hits), sig))
    print("      first: %s step %s; in %s" % (hits[0][0], hits[0][1], sorted({h[0] for h in hits})))
    last = hits[0][2]["text"].strip().splitlines()
    print("      " + (last[-1][:200] if last else ""))
