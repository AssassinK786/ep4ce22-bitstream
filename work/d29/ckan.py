#!/usr/bin/env python3
"""ckan.py: per probe position P, D_P = bits differing between ck_P_g18 and ck_P_g15 (value pair (v18, v15)).
Splits into: common to all P (global select / CLKCTRL), and position-dependent (printed per P, decoded (col, df, row, db))."""
import sys, os, glob, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rdiff import diff, load, dec
P = sorted({tuple(map(int, os.path.basename(d).split("_")[1:3])) for d in glob.glob(os.path.expanduser("~/fpga-projects/cyc4re/work/d29/ck_*_g15")) if os.path.exists(d + "/top.rbf")})
D = {}
for x, y in P:
    b = os.path.expanduser(f"~/fpga-projects/cyc4re/work/d29/ck_{x}_{y}_g")
    if not os.path.exists(b + "18/top.rbf"): continue
    D[(x, y)] = {e[:4]: e[4] for e in diff(load(b + "15/top.rbf"), load(b + "18/top.rbf"))}
cnt = collections.Counter(k for d in D.values() for k in d)
common = {k for k, c in cnt.items() if c == len(D)}
print("positions", len(D), "common bits", len(common))
for k in sorted(common): print("  common", k, dec(*k[1:4]) if k[0] == "cram" else "")
for p, d in D.items():
    rest = sorted(k for k in d if k not in common)
    print(p, len(rest), [(dec(*k[1:4]), d[k]) if k[0] == "cram" else (k, d[k]) for k in rest])
