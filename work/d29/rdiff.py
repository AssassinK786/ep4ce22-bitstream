#!/usr/bin/env python3
"""rdiff.py A.rbf B.rbf : CRAM + periphery differences, with (column, frame offset, row, db) decode."""
import sys, os, json
R = os.path.expanduser("~/fpga-projects/cyc4re"); sys.path[:0] = [R + "/tools"]
from rbf import Rbf, F0, FLEN, PERIPH
from wire_harvest import LIN
G = json.load(open(R + "/fuzz/lab_grid.json")); CB = {int(k): v for k, v in G["col"].items()}; RW = {int(k): tuple(v) for k, v in G["row"].items()}
def dec(f, b, k):
    X = min(CB, key=lambda x: abs(CB[x] - f)); L = LIN(b, k); Y = min(RW, key=lambda y: abs(LIN(*RW[y]) - L))
    return (X, f - CB[X], Y, L - LIN(*RW[Y]))
def load(p): return open(p, "rb").read()
def diff(a, b):
    out = []
    n = min(len(a), len(b))
    for o in range(n):
        x = a[o] ^ b[o]
        if not x: continue
        for k in range(8):
            if x >> k & 1 and not (o >= F0 and (o - F0) % FLEN >= 296):
                if o >= F0 and (o - F0) // FLEN < 2400: f, bb = divmod(o - F0, FLEN); out.append(("cram", f, bb, k, b[o] >> k & 1))
                else: out.append(("raw", o, k, b[o] >> k & 1))
    return out
if __name__ == "__main__":
    A = load(sys.argv[1]); B = load(sys.argv[2]); d = diff(A, B)
    print(len(d), "bits differ (value = in B)")
    for e in d:
        print(e, dec(*e[1:4]) if e[0] == "cram" else "")
