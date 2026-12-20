#!/usr/bin/env python3
"""labctl.py: D34-2l. Mux bits of LAB control nodes (BLK_CLK_LIM i, LAB_CONTROL_MUX i) from the training designs (work/d34/train_d34.txt):
a bit belongs to node n's mux when it is 0 at every LAB where n is unused; code of (src -> n) = bits set at every LAB where n is fed by src
(relative window, bulk_mux.load). Keys: (dst type, dst idx, src type, src idx, x%4?) -> code; written to work/d34/labctl.json."""
import os, sys, json, collections, numpy as np
os.chdir(os.path.expanduser("~/fpga-projects/cyc4re")); sys.path[:0] = ["tools", "tools/cv38"]
from bulk_mux import load, FLO, DLO
from bulk_learn import CB, RW
TYPES = ("BLK_CLK_LIM", "LAB_CONTROL_MUX")
Ds = open("work/d34/train_d34.txt").read().split()
unused_or = {}; used_and = {}; nused = collections.Counter(); ndes = collections.defaultdict(set)
for D in Ds:
    win, src = load(D)
    labs = sorted({(k[1], k[2]) for k in src if k[0] == "LOCAL_INTERCONNECT" and k[1] in CB and k[2] in RW})
    users = {}
    for n, a in src.items():
        if (n[0] in TYPES or (n[0] == "LOCAL_INTERCONNECT" and a[0] == "BLK_CLK_LIM")) and (n[1], n[2]) in set(labs): users[(n[0], n[3], n[1], n[2])] = a
    for (t, i, x, y), a in users.items():
        k = (t, i, a[0], a[3], a[1] - x, a[2] - y)
        w = win(x, y).astype(bool)
        used_and[k] = w if k not in used_and else used_and[k] & w; nused[k] += 1; ndes[k].add(D)
    li_used = {(k[1], k[2], k[3]) for k in src if k[0] == "LOCAL_INTERCONNECT"}
    for t, N in (("BLK_CLK_LIM", 8), ("LAB_CONTROL_MUX", 8), ("LOCAL_INTERCONNECT", 38)):
        for i in range(N):
            for x, y in labs[::3]:
                if (t, i, x, y) not in users and not (t == "LOCAL_INTERCONNECT" and (x, y, i) in li_used):
                    w = win(x, y).astype(bool); unused_or[(t, i)] = w if (t, i) not in unused_or else unused_or[(t, i)] | w
    print("done", D, len(users), file=sys.stderr)
out = {}
for k, A in used_and.items():
    U = unused_or.get(k[:2]); 
    if U is None: continue
    b = np.argwhere(A & ~U)
    out["|".join(map(str, k))] = {"n": nused[k], "designs": len(ndes[k]), "bits": [[int(f) + FLO, int(l) + DLO] for f, l in b]}
json.dump(out, open("work/d34/labctl.json", "w"), indent=0)
for k, v in sorted(out.items(), key=lambda kv: -kv[1]["n"])[:12]: print(k, v["n"], v["designs"], v["bits"])
