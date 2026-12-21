#!/usr/bin/env python3
"""jtagsrc.py: D34-2l-c. Codes of hops whose SOURCE is an R24 renumbered inside the JTAG rows (9, y 18..21, i > 0), from the training designs
(bulk_predict.codes: destination mux code relative to the destination's place window). Key: dst type, dst idx, src y, src i, dx, dy, dst x, dst y%4
-> code; kept only when one code is seen in >= 2 designs. Writes work/d34/jtagsrc.json."""
import os, sys, json, collections
os.chdir(os.path.expanduser("~/fpga-projects/cyc4re")); sys.path[:0] = ["tools", "tools/cv38"]
sys.argv = ["x", "work/bulk/m10", "work/bulk_board/chain", "zz"]
import bulk_predict as P
Ds = open("work/d34/train_d34.txt").read().split()
P.learn_clip(Ds)
T = collections.defaultdict(lambda: collections.defaultdict(set)); loose = collections.defaultdict(lambda: collections.defaultdict(set))
for D in Ds:
    for n, a, c in P.codes(D):
        if a[0] == "R24" and a[1] == 9 and 18 <= a[2] <= 21 and a[3] > 0:
            T[(n[0], n[3], a[2], a[3], a[1] - n[1], a[2] - n[2], n[1], n[2] % 4)][c].add(D)
            loose[(n[0], n[3], a[2], a[3], a[1] - n[1], a[2] - n[2])][c].add(D)
out = {"|".join(map(str, k)): [list(map(list, next(iter(v)))), len(next(iter(v.values())))] for k, v in T.items() if len(v) == 1 and len(next(iter(v.values()))) >= 2}
json.dump(out, open("work/d34/jtagsrc.json", "w"), indent=0)
print("keys", len(T), "kept", len(out))
for k, v in loose.items():
    if k[0] == "C16" and k[2] == 21 and k[3] == 14: print("loose", k, {c: len(s) for c, s in v.items()})
