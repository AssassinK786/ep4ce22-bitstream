#!/usr/bin/env python3
"""check build logs: every chain node of the entry (source buffer, C4, dest line) is in the hop list; usage: check.py jobs.txt"""
import json, sys, os, re
os.chdir(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
d = json.load(open("work/cv38_bak/col_vert_38.json")); bad = 0
for l in open(sys.argv[1]):
    if not l.strip(): continue
    n, i, v, r = l.split(); i, r = int(i), int(r)
    try: log = open(f"work/{n}.build.log").read()
    except OSError: print(n, "NO LOG"); bad += 1; continue
    ok = os.path.exists(f"work/{n}_open.rbf") and "0 mismatches" in log and "datac on arith 0" in log and "spine diffs 0" in log
    if v == "R":
        for h in d[i]["chain"]:
            node = f"{h[0]}_X{38+h[1]}_Y{r+h[2]}_N0_I{h[3]}"
            if node not in log: ok = False; print(n, "missing", node)
    if not ok: print(n, "BAD"); bad += 1
print("checked, bad =", bad)
