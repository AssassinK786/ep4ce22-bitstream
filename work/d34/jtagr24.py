#!/usr/bin/env python3
"""jtagr24.py: D34-2l-b. For R24 nodes named (9, y, i), y = 18..21 (renumbered inside the JTAG rows), find the mux column: per (node, source)
with >= 2 training designs, the bits common to them and absent where the node is undriven; a code (CB[X]-23, line) + (CB[X]-21/-20, line) gives X.
Writes work/d34/jtagr24.json {"y,i": {"X": X, "codes": {src_key: [[f_rel, line_rel], ...]}}} (frames rel. to CB[X], lines rel. to LIN(RW[y]))."""
import os, sys, json, collections, numpy as np
os.chdir(os.path.expanduser("~/fpga-projects/cyc4re")); sys.path[:0] = ["tools", "tools/cv38"]
from rbf import F0, FLEN
from bulk_learn import edges
from bulk_mux import CB, RW
from wire_harvest import LIN
Ds = open("work/d34/train_d34.txt").read().split()
IMG = {}; DRV = collections.defaultdict(dict)
for D in Ds:
    IMG[D] = np.unpackbits(np.frombuffer(open(D + "/top.rbf", "rb").read()[F0:], dtype=np.uint8), bitorder="little").astype(bool)
    for u, v in edges(D + "/top.rcf"):
        v = tuple(v)
        if v[0] == "R24" and v[1] == 9 and 18 <= v[2] <= 21: DRV[v][D] = tuple(u)
COL = {f: x for x, c in CB.items() for f in [c - 23]}
out = {}
for n, dd in DRV.items():
    off = np.logical_or.reduce([IMG[D] for D in Ds if D not in dd])
    bys = collections.defaultdict(list)
    for D, s in dd.items(): bys[s].append(D)
    for s, L in bys.items():
        if len(L) < 2: continue
        B = np.logical_and.reduce([IMG[D] for D in L]) & ~off
        bits = [(int(i // 8 // FLEN), int(i // 8 % FLEN), int(i % 8)) for i in np.nonzero(B)[0] if i // 8 % FLEN < 296]
        xs = sorted({COL[b[0]] for b in bits if b[0] in COL})
        xs = [x for x in xs if any(CB[x] - 21 <= b[0] <= CB[x] - 20 for b in bits)]
        if len(xs) == 1: bits = [b for b in bits if CB[xs[0]] - 23 <= b[0] <= CB[xs[0]] - 20]
        if len(bits) == 2 and len(xs) == 1:
            X = xs[0]; base = LIN(*RW[n[2]])
            rel = [[b[0] - CB[X], LIN(b[1], b[2]) - base] for b in bits]
            e = out.setdefault(f"{n[2]},{n[3]}", {"X": X, "codes": {}})
            if e["X"] != X: e["conflict"] = True
            e["codes"][f"{s[0]},{s[1]-n[1]},{s[2]-n[2]},{s[3]}"] = [rel, len(L)]
json.dump(out, open("work/d34/jtagr24.json", "w"), indent=0)
for k, v in sorted(out.items()): print(k, "X", v["X"], "conflict" if v.get("conflict") else "", len(v["codes"]), "codes")
