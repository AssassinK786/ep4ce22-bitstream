#!/usr/bin/env python3
"""6m step A (row_horiz): per entry, extras (bits in ALL slot-results of a dest row, not row-common, local region) over the entry bits."""
import os, glob, json, collections, re
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(R); import sys; sys.path.insert(0, "tools")
from wire_harvest import LIN
G = json.load(open("fuzz/lab_grid.json")); RW = {int(k): tuple(v) for k, v in G["row"].items()}; CB = {int(k): v for k, v in G["col"].items()}
TOP = LIN(*RW[max(RW)]); rows_out = []
jobs = {}
for f in glob.glob("tools/rh/jobs*.txt") + glob.glob("tools/cv3*/jobs*.txt"):
    for l in open(f):
        p = l.split()
        if len(p) >= 4 and p[3].isdigit(): jobs.setdefault(p[0], set()).add(int(p[3]))
for XD in range(34, 42):
    p = f"fuzz/row_horiz_{XD}.json"
    if not os.path.exists(p): continue
    ART = {(19, -2), (21, -1)} | ({(13, -3), (15, -4)} if XD in (40, 41) else set())
    res = []
    for q in glob.glob(f"work/rhn_*_*_{XD}_*_*/result.json"):
        r = json.load(open(q))
        if r["xd"] != XD or r.get("qfast"): continue
        if r["chain"] and r["code"] is not None and r["chain"][0][0] == "LE_BUFFER" and r["chain"][-1][0] == "LOCAL_INTERCONNECT":
            r["L0"] = LIN(*RW[r["yd"]]); res.append(r)
    n = collections.Counter(r["yd"] for r in res); cnt = collections.defaultdict(collections.Counter)
    for r in res:
        for b in map(tuple, r["code"]): cnt[r["yd"]][b] += 1
    cl = lambda r: frozenset(b for b in map(tuple, r["code"]) if b not in ART and b[1] + r["L0"] >= TOP)
    by = collections.defaultdict(list)
    for r in res: by[(r["xs"], json.dumps(r["chain"]))].append(r)
    for i, e in enumerate(json.load(open(p))):
        o = by.get((e["xs"], json.dumps(e["chain"])), []); bits = frozenset(map(tuple, e["bits"])); per = {}
        rr = collections.defaultdict(list)
        for r in o: rr[r["yd"]].append(r)
        for y, L in rr.items():
            if e.get("phase") is not None and y % 4 != e["phase"]: continue
            ex = frozenset.intersection(*[frozenset(b for b in cl(r) - bits if cnt[y][b] < 0.25 * n[y]) for r in L])
            loc = sorted(b for b in ex if abs(b[1]) <= 420 and (-22 <= b[0] <= 25 or -22 <= b[0] - (CB[e["xs"]] - CB[XD]) <= 25))
            per[y] = loc
        rows_out.append(dict(XD=XD, i=i, xs=e["xs"], phase=e.get("phase"), val=e.get("validated"), board=str(e.get("board", ""))[:4], nrows=len(rr), loc={y: v for y, v in per.items() if v}, rows=sorted(per)))
json.dump(rows_out, open("work/audit6m_rh.json", "w"))
print(len(rows_out), "entries;", sum(1 for r in rows_out if r["loc"]), "with local extras;", sum(1 for r in rows_out if r["nrows"] <= 1), "<=1 raw row;", sum(1 for r in rows_out if r["nrows"] == 0), "no raw")
for r in rows_out:
    if r["loc"]: print(r)
