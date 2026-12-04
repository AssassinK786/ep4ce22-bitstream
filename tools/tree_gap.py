#!/usr/bin/env python3
"""Spine-frame bits of a clk_rows.py lset tree: the vote (R8/E1/J15) drops clock bits that do not depend on the
pin, and LAB-relative rules of column-37 LABs land in the 4 frames between columns 37 and 38 (1836..1837; 1833..1835 are column 37 frames df 14..16).
For the tree's own LAB set the Quartus R8 tree build is exact there: add every position in frames 1836..1837
where the given open-flow rbf differs from that build as table "R8_gap_frames" of the tree file.
usage: tree_gap.py TREEFILE(fuzz/...) TREEBUILD_DIR OUR.rbf   (then re-run emit.py)"""
import sys, json, os
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + "/tools")
from rbf import F0, FLEN
tp, qd, ours = sys.argv[1:4]
t = json.load(open(tp)); q = open(qd + "/top.rbf", "rb").read(); a = open(ours, "rb").read()
gap = {tuple(e[1:4]): e for e in t.get("R8_gap_frames", [])}
# optional 4th arg: a block bundle (m9k33/mul42); its own spine bits (e.g. the M9K row clock (1836,67/68/75)) are
# not tree gaps (2026-12-04: they had polluted two tree files)
skip = {tuple(e[1:4]) for e in json.load(open(sys.argv[4]))["bits"] if e[0] == "cram"} if len(sys.argv) > 4 else set()
for f in range(1836, 1838):
    for b in range(1, 296):
        x = a[F0 + FLEN * f + b] ^ q[F0 + FLEN * f + b]
        for k in range(8):
            if x >> k & 1 and (f, b, k) not in skip:
                gap[(f, b, k)] = ["cram", f, b, k, q[F0 + FLEN * f + b] >> k & 1]
t["R8_gap_frames"] = sorted(gap.values())
json.dump(t, open(tp, "w"), indent=0)
print(tp, "gap entries", len(gap), sorted(gap))
