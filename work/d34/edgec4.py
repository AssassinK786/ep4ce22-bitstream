#!/usr/bin/env python3
"""edgec4.py : D34-2l-e. Mux codes of bottom-edge C4 wires (row y = 1, index >= 24), which bulk_predict.place() cannot place.
Per (x, y, i, source type, dx, dy, index) seen in >= 2 training designs (work/d34/train_d34.txt): bits in frames CB[x]+13..+22 (the C4 right-side
frames 19..22 and their neighbours; frame +12 belongs to the R24/C16 block) that are 1 in every design driving that node from that source and 0 in
every design where the node is undriven. Output work/d34/edgec4.json: key -> {"designs": n, "bits": [[dframe, byte, bit]]}"""
import os, sys, json, collections, numpy as np
W = os.path.expanduser("~/fpga-projects/cyc4re"); os.chdir(W); sys.path[:0] = ["tools", "tools/cv38"]
from rbf import F0, FLEN
from bulk_learn import edges
from bulk_mux import CB
Ds = open("work/d34/train_d34.txt").read().split()
S = collections.defaultdict(list); drv = collections.defaultdict(set); allD = {}
for D in Ds:
    E = [(tuple(u), tuple(v)) for u, v in edges(D + "/top.rcf")]
    for u, v in E:
        if v[0] == "C4" and v[2] == 1 and v[3] >= 24 and v[1] in CB: S[(v, u[0], u[1] - v[1], u[2] - v[2], u[3])].append(D); drv[v].add(D)
def ld(D):
    if D not in allD: allD[D] = np.unpackbits(np.frombuffer(open(D + "/top.rbf", "rb").read()[F0:], dtype=np.uint8), bitorder="little").astype(bool)
    return allD[D]
out = {}
for (v, st, dx, dy, si), L in S.items():
    if len(L) < 2: continue
    lo = (CB[v[1]] + 13) * FLEN * 8; hi = (CB[v[1]] + 23) * FLEN * 8
    on = np.logical_and.reduce([ld(D)[lo:hi] for D in L])
    off = np.logical_or.reduce([ld(D)[lo:hi] for D in Ds if D not in drv[v]])
    idx = np.nonzero(on & ~off)[0]
    bits = [[int(i // 8 // FLEN) + 13, int(i // 8 % FLEN), int(i % 8)] for i in idx if i // 8 % FLEN < 296]
    if not 1 <= len(bits) <= 4: continue   # noisy keys (few samples) are not a clean code
    out[f"{v[1]},{v[2]},{v[3]}|{st},{dx},{dy},{si}"] = {"designs": len(L), "bits": bits}
    print(v, st, dx, dy, si, len(L), bits)
json.dump(out, open("work/d34/edgec4.json", "w"), indent=0)
