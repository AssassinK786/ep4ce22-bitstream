#!/usr/bin/env python3
"""probecodes.py: exact-link codes for hops the tables do not cover, read from the iop probes that use them:
 ordinary dest wires: the dest mux region (bulk_predict.place) in each probe with the link (must agree across probes);
 left-IO-column dests: (bits of the probes with the link) - (bits of every probe), inside the left window.
-> work/d29/probecodes.json {"u|v": [[f,b,k],...]}; ioroute.code uses it as the last resort."""
import os, sys, json, glob, collections
R = os.path.expanduser("~/fpga-projects/cyc4re"); sys.path.insert(0, R + "/work/d29")
import ioroute as I, bulk_learn
I.PC = {}  # learn from the tables only, never from an older probecodes.json
from iolearn import ones
from rbf import Rbf
P = [d for d in sorted(glob.glob(R + "/work/d29/iop_*")) if os.path.exists(d + "/top.rcf")]
E = {d: bulk_learn.edges(d + "/top.rcf") for d in P}
need = {e for d in P for e in E[d] if I.code(*e) is None and "CLK" not in e[0][0] + e[1][0]}
S = {}; BASE = None
out = {}
for u, v in need:
    ws = [d for d in P if (u, v) in E[d]]; codes = set()
    reg = None
    try: reg = I.P.place(I.P.canon(v))
    except Exception: pass
    if v[1] != 0 and reg and reg[0] in I.CB and reg[1] in I.RW:
        x, y, fr, b = reg; pos = list(b) if fr is None else [(f, b + k) for f in fr for k in (0, 1)]
        base = I.LIN(*I.RW[y])
        for d in ws:
            rb = Rbf.load(d + "/top.rbf")
            codes.add(tuple(sorted((I.CB[x] + f,) + I.INV[base + db] for f, db in pos if base + db in I.INV and rb.get_bit(I.CB[x] + f, *I.INV[base + db]))))
    elif v[1] == 0:
        for d in P + ws:
            if d not in S: S[d] = ones(d + "/top.rbf")
        if BASE is None: BASE = set.intersection(*(S[d] for d in P))
        inter = set.intersection(*(S[d] for d in ws)) - BASE; b0 = I.LIN(*I.RW[v[2]])
        codes.add(tuple(sorted(c for c in inter if c[0] <= 80 and abs(I.LIN(c[1], c[2]) - b0) <= 70)))
    if len(codes) == 1 and next(iter(codes)): out[f"{u}|{v}"] = [list(c) for c in next(iter(codes))]
    print(u, "->", v, "probes", len(ws), "codes", [len(c) for c in codes])
json.dump(out, open(R + "/work/d29/probecodes.json", "w"))
# pass 2: hops still unknown -> bits unique to the probes using the link (absent from every other probe), near the dest tile
U = [(u, v) for u, v in need if f"{u}|{v}" not in out]
for u, v in U:
    ws = [d for d in P if (u, v) in E[d]]
    for d in P:
        if d not in S: S[d] = ones(d + "/top.rbf")
    others = set().union(*(S[d] for d in P if d not in ws))
    x, y = v[1], v[2]
    if x not in I.CB or y not in I.RW: continue
    b0 = I.LIN(*I.RW[y]); f0 = I.CB[x]
    cand = set.intersection(*(S[d] for d in ws)) - others
    near = sorted(c for c in cand if f0 - 60 <= c[0] <= f0 + 60 and abs(I.LIN(c[1], c[2]) - b0) <= 44)
    print("pass2", u, "->", v, len(ws), near)
    if near: out[f"{u}|{v}"] = [list(c) for c in near]
json.dump(out, open(R + "/work/d29/probecodes.json", "w"))
