#!/usr/bin/env python3
"""check hops.py builds: usage hops_check.py jobs.txt ; every chain node of every hop entry (row_horiz_<file>.json idx) is in the build's hop list; 0 mismatches; rbf exists"""
import json, os, sys
os.chdir(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))); bad = 0
for l in open(sys.argv[1]):
    f = l.split()
    if not f: continue
    n, row, hops = f[0], int(f[1]), f[2].split(","); log = open(f"work/{n}.build.log").read()
    ok = os.path.exists(f"work/{n}_open.rbf") and "0 mismatches" in log and "datac on arith 0" in log and "spine diffs 0" in log
    for h in hops:
        fx, ix = map(int, h.split(":")); e = json.load(open(f"work/rh_bak/row_horiz_{fx}.json"))[ix]
        for c in e["chain"]:
            if c[0] == "LE_BUFFER" and len(e["chain"]) == 3: continue      # R4 chains: the hop list starts at the R4 node
            node = f"{c[0]}_X{fx + c[1]}_Y{row + c[2]}_N0_I{c[3]}"
            if node not in log: ok = False; print(n, "missing", node)
    if not ok: bad += 1; print(n, "BAD")
print("checked, bad =", bad)
