#!/usr/bin/env python3
"""6t: correct a row-specific code against Quartus's bitstream of the same placement and route (qcheck2.py, work/<name>_q/top.rbf).
A code bit stays if Quartus has it set, moves by one position if Quartus has the neighbour (same frame) set and not this one, else it is
dropped. Needed for chains near the gap between rows 20 and 21, where forced_iso's row-relative positions are off by one.
usage: tools/cv38/qfix.py NAME IDX ROW 'BITSJSON'  -> corrected bits"""
import sys, json, os
os.chdir(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))); sys.path.insert(0, "tools")
from rbf import Rbf, F0, FLEN
from rlabel import relbyte
n, i, r, bits = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), json.loads(sys.argv[4])
G = json.load(open("fuzz/lab_grid.json")); RW = G["row"][str(r)]; CB = G["col"]["38"]
Q = Rbf.load(f"work/{n}_q/top.rbf").d
def q(df, db):
    b, l = relbyte(*RW, db); return 0 <= l < 8 and (Q[F0 + FLEN * (CB + df) + b] >> l) & 1
out, moved, drop = [], [], []
for df, db in bits:
    c = [x for x in (db, db - 1, db + 1) if q(df, x)]
    if not c: drop.append([df, db]); continue
    if c[0] != db: moved.append([[df, db], [df, c[0]]])
    out.append([df, c[0]])
print(json.dumps(out)); print("moved", moved, "dropped", drop, file=sys.stderr)
