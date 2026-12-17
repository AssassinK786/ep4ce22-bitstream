#!/usr/bin/env python3
"""6t/D24: "core" codes of the other columns: driver pair from the column-38 table (universal.py), line bits = the bits of the raw code at the
line's own position (the position depends on the line alone). usage: core_other.py [--write] [-v]"""
import json, sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from universal import learn, code, isl, small
DRV, _ = learn([38]); POS = collections.defaultdict(collections.Counter)
for c in (37, 38, 39):
    for e in json.load(open(f"fuzz/col_vert_{c}.json")):
        b = code(e)
        if e.get("validated") is not False and b:
            for x in b:
                if isl(x): POS[e["chain"][-1][3]][(x[0] > 0, x[1])] += 1
for c in (34, 35, 36, 39, 41):
    F = f"fuzz/col_vert_{c}.json"; raw = open(F).read(); d = json.loads(raw); n = collections.Counter()
    for i, e in enumerate(d):
        e.pop("core", None)
        if e.get("validated") is False or code(e) and len(e["bits"]) <= 5 and len(e["rows"]) > 1: n["short, kept"] += 1; continue
        h = e["chain"]; R_ = {tuple(x) for x in e["bits"]}; l = h[-1][3]
        if len(h) != 3 or l not in POS: n["other shape"] += 1; continue
        k = (h[0][3], h[1][1], h[1][3])
        dr = {(a, b - 70 * h[0][2]) for a, b in DRV[k].most_common(1)[0][0]} if k in DRV else {x for x in R_ if not isl(x) and not small(x) and abs(x[1]) < 270 and x not in {(16, 0), (18, 0), (-18, -6), (-17, -5)}}
        (sg, t), _ = POS[l].most_common(1)[0]
        li = {x for x in R_ if isl(x) and (x[0] > 0) == sg and abs(x[1] - t) <= 1}
        ok = len(dr) == 2 and dr <= R_ and 1 <= len(li) <= 2
        n["core" if ok else "no core"] += 1
        if ok: e["core"] = [list(x) for x in sorted(dr | li)]
        elif "-v" in sys.argv: print(c, i, [q[3] for q in h], "dr", sorted(dr), "li", sorted(li), "t", t, "raw", sorted(x for x in R_ if not small(x)))
    print(c, dict(n))
    if "--write" in sys.argv:
        for kw in ({"indent": 1}, {"indent": 0}, {"indent": 2}, {}, {"separators": (",", ":")}):
            if json.dumps(json.loads(raw), **kw) == raw.rstrip("\n"): break
        else: sys.exit("layout " + F)
        open(F, "w").write(json.dumps(d, **kw) + ("\n" if raw.endswith("\n") else ""))
