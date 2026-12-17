#!/usr/bin/env python3
"""6t/D24: is the column-38 rule valid in every LAB column? driver pair = base(LE buffer, C4 column offset, C4) + 70*(dest row - source row ...),
line bits = f(C4, line). Learns both tables from column 38 (core / short codes) and checks them inside the raw codes of the other columns."""
import json, collections, os, sys
os.chdir(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
isl = lambda x: x[0] in (13, 14, 15) and 0 <= x[1] < 70 or x[0] in (-19, -18, -17, -16, -15, -14, -13) and 0 < x[1] < 70
small = lambda x: -12 <= x[0] <= 0
def code(e):
    b = e.get("core") or (e["bits"] if len(e["bits"]) <= 5 and all(abs(x[1]) <= 300 for x in e["bits"]) else None)
    return b and [tuple(x) for x in b if not small(x)]
def learn(cols):
    DRV, LIN = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for c in cols:
        for e in json.load(open(f"fuzz/col_vert_{c}.json")):
            b = code(e); h = e["chain"]
            if e.get("validated") is False or not b or len(h) != 3: continue
            dr = tuple(sorted((x[0], x[1] + 70 * h[0][2]) for x in b if not isl(x)))
            li = tuple(sorted(x for x in b if isl(x)))
            if len(dr) == 2: DRV[(h[0][3], h[1][1], h[1][3])][dr] += 1
            if li: LIN[(h[1][1], h[1][3], h[1][2], h[2][3])][li] += 1
    return DRV, LIN
if __name__ == "__main__":
    DRV, LIN = learn([38])
    print("column 38: drivers", len(DRV), "ambiguous", sum(len(v) > 1 for v in DRV.values()), "lines (C4, tap row, line)", len(LIN), "ambiguous", sum(len(v) > 1 for v in LIN.values()))
    for k, v in LIN.items():
        if len(v) > 1: print("   ", k, dict(v))
    for c in (34, 35, 36, 37, 39, 41):
        n = collections.Counter(); miss = []
        for i, e in enumerate(json.load(open(f"fuzz/col_vert_{c}.json"))):
            h = e["chain"]
            if e.get("validated") is False or len(h) != 3: continue
            raw = {tuple(x) for x in e["bits"]}; k = (h[0][3], h[1][1], h[1][3])
            if k not in DRV: n["driver unknown"] += 1
            else:
                p = {(a, b - 70 * h[0][2]) for a, b in DRV[k].most_common(1)[0][0]}; ok = p <= raw; n["driver ok" if ok else "driver WRONG"] += 1
                if not ok: miss.append((i, [q[3] for q in h], "D", sorted(p), sorted(x for x in raw if not isl(x) and not small(x))))
            k = (h[1][1], h[1][3], h[1][2], h[2][3])
            if k not in LIN: n["line unknown"] += 1
            else:
                ok = any(set(p) <= raw for p in LIN[k]); n["line ok" if ok else "line WRONG"] += 1
                if not ok: miss.append((i, [q[3] for q in h], "L", list(LIN[k])[:2], sorted(x for x in raw if isl(x))))
        print(c, dict(n)); [print("    ", m) for m in miss[:4]]
