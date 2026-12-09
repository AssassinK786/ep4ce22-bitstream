#!/usr/bin/env python3
"""6m step A: audit col_vert_37/38/39 entries against the raw natiso data (work/cvn_<X>_*).
For every entry (chain, x) list the measured dest rows, per-row cleaned code vs entry bits (extras/missing) and classify."""
import os, sys, glob, json, collections
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.chdir(R); sys.path.insert(0, "tools")
from wire_harvest import LIN
G = json.load(open("fuzz/lab_grid.json")); RW = {int(k): tuple(v) for k, v in G["row"].items()}
TOP = LIN(*RW[max(RW)])
ARTS = {37: {(23, -2), (25, -1)}, 39: {(-16, -1), (-15, -1), (-16, 2), (-15, 3)}, 38: {(19, -2), (21, -1)}}
out = {}
for X in (37, 38, 39):
    res = []
    for p in glob.glob(f"work/cvn_{X}_*/result.json"):
        if os.path.basename(os.path.dirname(p)).count("_") != 4: continue
        r = json.load(open(p))
        if r["chain"] and r["code"] is not None and r["chain"][0][0] == "LE_BUFFER" and r["chain"][-1][0] == "LOCAL_INTERCONNECT":
            r["L0"] = LIN(*RW[r["yd"]]); res.append(r)
    n = collections.Counter(r["yd"] for r in res); cnt = collections.defaultdict(collections.Counter)
    for r in res:
        for b in map(tuple, r["code"]): cnt[r["yd"]][b] += 1
    cl = lambda r: frozenset(b for b in map(tuple, r["code"]) if b not in ARTS[X] and b[1] + r["L0"] >= TOP)
    by = collections.defaultdict(list)
    for r in res: by[json.dumps(r["chain"])].append(r)
    ents = json.load(open(f"fuzz/col_vert_{X}.json"))
    for i, e in enumerate(ents):
        o = by.get(json.dumps(e["chain"]), []); bits = frozenset(map(tuple, e["bits"]))
        rows = {}
        for r in o:
            c = cl(r); y = r["yd"]
            com = {b for b in c - bits if cnt[y][b] >= 0.25 * n[y]}
            rows.setdefault(y, []).append((sorted(c - bits - com), sorted(bits - c), sorted(com), r["sn"]))
        per = {}
        for y, L in rows.items():
            # extras that are present in all natiso results of this row (slot independent)
            ex = frozenset.intersection(*[frozenset(map(tuple, l[0])) for l in L]); ms = frozenset.intersection(*[frozenset(map(tuple, l[1])) for l in L])
            per[y] = (sorted(ex), sorted(ms), len(L))
        out[(X, i)] = (e, per)
json.dump({f"{k[0]}:{k[1]}": {"per": {str(y): v for y, v in per.items()}} for k, (e, per) in out.items()}, open("work/audit6m.json", "w"))
# classification
tab = []
for (X, i), (e, per) in sorted(out.items()):
    if not e.get("validated"): continue
    rows = sorted(per); ph = collections.defaultdict(list)
    for y in rows: ph[y % 4].append(y)
    rowext = {y: per[y][0] for y in rows if per[y][0]}
    cls = []
    if not rows: cls.append("noraw")
    elif len(rows) == 1: cls.append("single-row")
    if rowext and e.get("row") is None: cls.append("extras")
    # same-phase rows with different extras
    for p, ys in ph.items():
        if len(ys) > 1 and len({json.dumps(per[y][0]) for y in ys}) > 1: cls.append(f"phase{p}-differs")
    tab.append((X, i, e.get("phase"), e.get("row"), rows, rowext, cls, e.get("board", "")[:4], e.get("method")))
cc = collections.Counter(); 
for t in tab:
    for c in (t[6] or ["clean"]): cc[(t[0], c.split("-")[-1] if c.startswith("phase") else c)] += 1
print(len(tab), "validated entries"); print(sorted(cc.items()))
json.dump(tab, open("work/audit6m_tab.json", "w"))

# ---- local (frame-range) significant extras per row, tested rows
import re
LOCAL = {38: lambda b: 12 <= b[0] <= 22 and -400 <= b[1] <= 400, 37: lambda b: -25 <= b[0] <= 26 and -400 <= b[1] <= 400, 39: lambda b: -25 <= b[0] <= 26 and -400 <= b[1] <= 400}
jobs = {}
for f in glob.glob("tools/cv3*/jobs*.txt") + glob.glob("tools/rh/jobs*.txt"):
    for l in open(f):
        p = l.split()
        if len(p) >= 4 and p[3].isdigit(): jobs.setdefault(p[0], set()).add(int(p[3]))
rep = []
for (X, i), (e, per) in sorted(out.items()):
    if not e.get("validated"): continue
    m = re.search(r"(cv3\d_\w+?)(?:_open)?\b", e.get("board", "") or "")
    des = m.group(1) if m else None
    if e.get("row") is not None: tested = {e["row"]} if str(e.get("board", "")).startswith("PASS") else set()
    else: tested = set(jobs.get(des, [])) if des else set()
    per = {y: v for y, v in per.items() if e.get("phase") is None or y % 4 == e["phase"]}
    if e.get("row") is not None: per = {y: v for y, v in per.items() if y == e["row"]}
    loc = {y: [b for b in v[0] if LOCAL[X](tuple(b))] for y, v in per.items()}
    rep.append(dict(X=X, i=i, phase=e.get("phase"), row=e.get("row"), rows=sorted(per), board=str(e.get("board", ""))[:4], des=des, tested=sorted(tested), loc={y: l for y, l in loc.items() if l}, nrows=len(per)))
json.dump(rep, open("work/audit6m_rep.json", "w"))
c = collections.Counter()
for r in rep:
    t = r["tested"]; lo = r["loc"]
    k = ("noraw" if not r["rows"] else "single" if r["nrows"] == 1 else "") + ("|local-extras" if lo else "|core-only") + ("|tested-row-has-extras" if any(int(y) in t for y in lo) else "") + ("|tested-unknown" if not t and r["board"] == "PASS" else "")
    c[(r["X"], k)] += 1
for k, v in sorted(c.items()): print(k, v)
