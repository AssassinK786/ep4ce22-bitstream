#!/usr/bin/env python3
"""nodebits.py TYPE X Y I : D34-2l-b. Bits (anywhere in the image) that are 1 in every training design where node (TYPE,X,Y,I) is driven
and 0 in every design where it is not driven; per source, bits common to all designs with that source."""
import sys, os, collections, numpy as np
os.chdir(os.path.expanduser("~/fpga-projects/cyc4re")); sys.path[:0] = ["tools", "tools/cv38"]
from rbf import F0, FLEN
from bulk_learn import edges
n = (sys.argv[1], *map(int, sys.argv[2:5]))
Ds = open("work/d34/train_d34.txt").read().split()
on = []; off = None; bysrc = collections.defaultdict(list)
for D in Ds:
    a = np.unpackbits(np.frombuffer(open(D + "/top.rbf", "rb").read()[F0:], dtype=np.uint8), bitorder="little").astype(bool)
    src = [tuple(u) for u, v in edges(D + "/top.rcf") if tuple(v) == n]
    if src: on.append(a); bysrc[src[0]].append(a)
    else: off = a if off is None else off | a
A = np.logical_and.reduce(on); idx = np.nonzero(A & ~off)[0]
f = lambda i: (int(i // 8 // FLEN), int(i // 8 % FLEN), int(i % 8))
print(n, "driven in", len(on), "designs; bits on-always/off-never:", [f(i) for i in idx if i // 8 % FLEN < 296])
for s, L in bysrc.items():
    if len(L) < 2: continue
    B = np.logical_and.reduce(L); print("  src", s, len(L), [f(i) for i in np.nonzero(B & ~off)[0] if i // 8 % FLEN < 296])
