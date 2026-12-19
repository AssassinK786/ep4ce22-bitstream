#!/usr/bin/env python3
"""iodiff.py BASE VAR... : periphery differences as logical bytes (PERIPH + 4*i, x4 copies), with the byte values, + CRAM bit count."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rdiff import diff, load, dec, PERIPH
from rbf import PERIPH_LEN, F0
def pbytes(d):
    return {i: d[PERIPH + 4 * i] for i in range(PERIPH_LEN // 4)} if True else None
b = load(sys.argv[1]); pb = pbytes(b)
for v in sys.argv[2:]:
    a = load(v); pa = pbytes(a)
    ch = [(i, f"{pb[i]:08b}->{pa[i]:08b}") for i in pb if pb[i] != pa[i]]
    cr = [e for e in diff(b, a) if e[0] == "cram"]
    print(os.path.basename(os.path.dirname(v)) or v, "periph", ch, "| cram", len(cr), [dec(*e[1:4]) + (e[4],) for e in cr][:12])
