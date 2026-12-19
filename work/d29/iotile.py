#!/usr/bin/env python3
"""iotile.py: learn IO-hop codes from work/d29/iop_* (uses iolearn's per-edge differential bits, work/d29/iocodes.json):
 - dest in the IO tile (y = 34 LOCAL_INTERCONNECT, BLOCK_INPUT_MUX): differential bits inside the IO-row window of the dest column
   (frames CB[x]-20..CB[x]+20, lines RW[33]-20..RW[33]-1), stored relative (frame - CB[x], line - LIN(RW[33])).
 - IO_DATAIN -> wire: the dest wire's mux region (bulk_predict.place), read in every probe with that edge.
key = src type|src idx|dx|dy|dst type|dst idx|dst x%2 (ioroute.iokey). Keys seen with two different codes are dropped (printed)."""
import os, sys, json, glob, collections
R = os.path.expanduser("~/fpga-projects/cyc4re"); sys.path.insert(0, R + "/work/d29")
import ioroute as I
from rbf import Rbf
C = json.load(open(R + "/work/d29/iocodes.json"))
node = lambda s: (lambda t, r: (t,) + tuple(map(int, r.split(","))))(*s.split(":"))
obs = collections.defaultdict(collections.Counter)
for k, v in C.items():
    u, w = map(node, k.split("|"))
    if not (w[2] == 34 or w[0] == "BLOCK_INPUT_MUX"): continue
    X = w[1]; b0 = I.LIN(*I.RW[33]); rel = []
    if X not in I.CB: continue
    for f, b, kk in v["bits"]:
        L = I.LIN(b, kk) - b0
        if abs(f - I.CB[X]) <= 20 and -20 <= L <= -1: rel.append((f - I.CB[X], L))
    obs[I.iokey(u, w)][tuple(sorted(rel))] += v["n"]
import bulk_learn
expl = collections.defaultdict(set)                     # IO_DATAIN edges: differential bits minus what the models explain in those probes
for d in glob.glob(R + "/work/d29/iop_*"):
    if not os.path.exists(d + "/top.rcf"): continue
    E = bulk_learn.edges(d + "/top.rcf")
    for u, w in E:
        if u[0] != "IO_DATAIN": continue
        for a2, b2 in E:
            if a2[0] == "IO_DATAIN": continue
            try: c2 = I.code(a2, b2)
            except Exception: c2 = None
            if c2: expl[(u, w)] |= set(map(tuple, c2))
for k, v in C.items():
    u, w = map(node, k.split("|"))
    if u[0] != "IO_DATAIN" or v["n_without"] == 0: continue
    bits = sorted(set(map(tuple, v["bits"])) - expl[(u, w)])
    obs[I.iokey(u, w)][("ABS",) + tuple(bits)] += v["n"]
out = {}
for k, c in obs.items():
    if len(c) == 1:
        code = next(iter(c))
        if code and code[0] == "ABS": out[k] = {"abs": [list(x) for x in code[1:]]}
        else: out[k] = [list(x) for x in code]
    else: print("conflict", k, dict(c))
json.dump(out, open(R + "/work/d29/iotile.json", "w"), indent=0)
print("keys", len(obs), "kept", len(out)); [print(" ", k, v) for k, v in sorted(out.items())]
