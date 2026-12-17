#!/usr/bin/env python3
"""D24: compare the chip-wide table (work/bulk/all.json) with the codes proven on the board (fuzz/col_vert_*.json, core or short codes): the local-line bits of every LE buffer -> C4 -> line chain."""
import sys, json, collections; sys.argv = sys.argv[:1]; sys.path[:0] = ["tools", "tools/cv38"]
from bulk_predict import place, key
from universal import code, isl
T = {tuple(tuple(q) if isinstance(q, list) else q for q in k): max(v, key=lambda t: t[1])[0] for k, v in json.load(open("work/bulk/all.json"))}
for c in (34, 35, 36, 37, 38, 39, 41):
    n = collections.Counter(); ex = []
    for i, e in enumerate(json.load(open(f"fuzz/col_vert_{c}.json"))):
        b = code(e); h = e["chain"]
        if e.get("validated") is False or not b or len(h) != 3 or "PASS" not in str(e.get("board")): continue
        for r in e["rows"][:1]:
            d = ("LOCAL_INTERCONNECT", c, r, h[2][3]); k = key(d, ("C4", c + h[1][1], r + h[1][2], h[1][3]))
            if k not in T: n["not in table"] += 1; continue
            _, _, fr, b0 = place(d); p = {(fr[0] + f, b0 + q) for f, q in T[k]}; m = {x for x in b if isl(x)}
            n["same" if p == m else "differs"] += 1
            if p != m: ex.append((i, r, h, sorted(p), sorted(m)))
    print(c, dict(n)); [print("   ", x) for x in ex[:3]]
