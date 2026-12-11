#!/usr/bin/env python3
"""6o: job list (name row hops [zidx]) for byte-stream ladder tests of every row_horiz_* entry without a "board" field.
usage: tools/rh/jobs6o.py [Z]  -> stdout; ladder = proven into path to the entry's source column + entry + proven return path from its dest column.
Row: the entry's phase row, else alternating 31/32 (the rows where the into hops were proven)."""
import json, glob, sys, os
os.chdir(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
FWD = {38: [], 37: ["37:10"], 36: ["37:10", "36:0"], 35: ["37:10", "36:0", "35:0"], 34: ["37:10", "36:0", "35:0", "34:0"],
       39: ["39:8"], 40: ["39:8", "40:1"], 41: ["39:8", "40:1", "41:0"]}
RET = {38: [], 37: ["38:45"], 36: ["37:14", "38:45"], 35: ["36:4", "37:14", "38:45"], 34: ["37:16", "38:45"],
       39: ["38:36"], 40: ["39:6", "38:36"], 41: ["40:14", "39:6", "38:36"]}
D = {f[-7:-5]: json.load(open(f)) for f in glob.glob("fuzz/row_horiz_*.json")}
def ent(s): f, i = s.split(":"); return D[f][int(i)]
alt = 0
jobs = []
for f in sorted(D):
    for i, e in enumerate(D[f]):
        if "board" in e: continue
        xs, x = e["xs"], e["x"]
        path = FWD[xs] + [f"{f}:{i}"] + RET[x]
        used = [ent(h) for h in path]
        cand = [r for r in (31, 32, 29, 30) if all(r in u["rows"] and (u["phase"] is None or r % 4 == u["phase"]) for u in used)]
        if not cand: jobs.append((f"ho{f}_{i}", None, path, i)); continue
        if e["phase"] is None and len(cand) > 1 and cand[0] == 31 and cand[1] == 32:
            alt += 1; r = 31 if alt % 2 else 32
        else: r = cand[0]
        jobs.append((f"ho{f}_{i}", r, path, FWD[xs].__len__()))
for n, r, p, z in jobs:
    if r is None: print("# NOROW", n, ",".join(p)); continue
    print(n + "R", r, ",".join(p), "")
