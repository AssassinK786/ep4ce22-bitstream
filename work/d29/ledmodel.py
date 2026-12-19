#!/usr/bin/env python3
"""ledmodel.py IN OUT PIN... : write output-cell bits for LED pins from the D29b model: template offsets/values (common to all 8 LED probes)
at the pin's (base byte, bit lane) from work/d29/ledcells.json (location only; the F3 cell is shifted around the CRC word: its own offsets)."""
import sys, os, json
R = os.path.expanduser("~/fpga-projects/cyc4re"); sys.path.insert(0, R + "/tools")
from rbf import Rbf, PERIPH
T = [(0, 1), (8, 0), (9, 0), (11, 0), (16, 1), (18, 1), (21, 1), (26, 1), (27, 1), (28, 1)]
C = json.load(open(R + "/work/d29/ledcells.json"))
def loc(p):
    c = [e for e in C[p] if e[1] == max(set(x[1] for x in C[p]), key=[x[1] for x in C[p]].count)]   # main lane
    b = min(e[0] for e in c); lane = c[0][1]
    offs = sorted(e[0] - b for e in c)
    return b, lane, offs
if __name__ == "__main__":
    rb = Rbf.load(sys.argv[1]); n = 0
    for p in sys.argv[3:]:
        b, lane, offs = loc(p)
        vals = [v for o, v in T]                      # template values in offset order
        assert len(offs) == len(vals), (p, offs)
        for o, v in zip(offs, vals):
            for j in range(4):
                a = PERIPH + 4 * (b + o) + j; nv = (rb.d[a] & ~(1 << lane)) | (v << lane); n += rb.d[a] != nv; rb.d[a] = nv
    rb.fix_crcs(); rb.save(sys.argv[2]); print("LED cell bytes changed", n)
