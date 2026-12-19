#!/usr/bin/env python3
"""iotile2.py: IO-tile hop codes = (bits set in every probe with the edge) - (bits set in EVERY probe), inside the IO-row window of the
dest column (frames CB[x]-20..+20, lines RW[33]-20..-1). Fixes iotile.py, which subtracted the bits of all probes without the edge and so
lost code bits that two routes share (e.g. (1875,291,0) of C4 (38,33) 1 -> IO LI (39,34) 9). Updates work/d29/iotile.json (IO-tile keys)."""
import os, sys, json, glob, collections
R = os.path.expanduser("~/fpga-projects/cyc4re"); sys.path.insert(0, R + "/work/d29")
import ioroute as I, bulk_learn
from iolearn import ones
P = [d for d in sorted(glob.glob(R + "/work/d29/iop_*")) if os.path.exists(d + "/top.rcf")]
S = {d: ones(d + "/top.rbf") for d in P}; BASE = set.intersection(*S.values())
E = {d: bulk_learn.edges(d + "/top.rcf") for d in P}
obs = collections.defaultdict(collections.Counter)
for e in set().union(*E.values()):
    u, w = e
    left = w[1] == 0 and w[2] in I.RW                      # 6z10: left IO column: frames 0..48, lines around the row
    if not left and (not (w[2] == 34 or w[0] == "BLOCK_INPUT_MUX") or w[1] not in I.CB): continue
    ws = [d for d in P if e in E[d]]; inter = set.intersection(*(S[d] for d in ws)) - BASE
    b0 = I.LIN(*I.RW[w[2] if left else 33]); rel = []
    for f, b, k in inter:
        L = I.LIN(b, k) - b0
        if left:
            if f <= 80 and abs(L) <= 70: rel.append((f, L))
        elif abs(f - I.CB[w[1]]) <= 20 and -20 <= L <= -1: rel.append((f - I.CB[w[1]], L))
    obs[I.iokey(u, w)][tuple(sorted(rel))] += len(ws)
T = json.load(open(R + "/work/d29/iotile.json"))
for k, c in obs.items():
    if len(c) == 1: T[k] = [list(x) for x in next(iter(c))]
    else: print("conflict", k, dict(c)); T.pop(k, None)
json.dump(T, open(R + "/work/d29/iotile.json", "w"), indent=0)
print("IO-tile keys", len(obs))
