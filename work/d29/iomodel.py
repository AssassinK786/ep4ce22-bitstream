#!/usr/bin/env python3
"""iomodel.py IN.rbf OUT.rbf [setting...] : write the I/O-cell periphery bits of the echo pins from the D29 I/O model
(work/d29/io_* probes: D11 in, C11 out, LVTTL defaults = io_base; each setting = linear XOR delta on the owned bits).
Owned bits = union over all one-setting probes of the bits that changed for that pin (periphery logical bytes, x4 copies)."""
import sys, glob, os
R = os.path.expanduser("~/fpga-projects/cyc4re"); sys.path.insert(0, R + "/tools")
from rbf import Rbf, PERIPH, PERIPH_LEN
L = lambda p: open(p, "rb").read()
base = L(R + "/work/d29/io_base/top.rbf")
own = {}
for f in glob.glob(R + "/work/d29/io_*/top.rbf"):
    v = f.split("/")[-2][3:]
    if "+" in v or v in ("base", "out_tri"): continue        # out_tri also touches M1's cell (its OE pin)
    b = L(f)
    for i in range(PERIPH_LEN // 4):
        x = base[PERIPH + 4 * i] ^ b[PERIPH + 4 * i]
        if x: own[i] = own.get(i, 0) | x
def delta(s):
    b = L(R + f"/work/d29/io_{s}/top.rbf"); return {i: base[PERIPH + 4 * i] ^ b[PERIPH + 4 * i] for i in own}
if __name__ == "__main__":
    rb = Rbf.load(sys.argv[1]); val = {i: base[PERIPH + 4 * i] & m for i, m in own.items()}
    for s in sys.argv[3:]:
        for i, x in delta(s).items(): val[i] ^= x & own[i]
    n = 0
    for i, m in own.items():
        for j in range(4):
            o = PERIPH + 4 * i + j; nv = (rb.d[o] & ~m) | val[i]
            n += bin(rb.d[o] ^ nv).count("1"); rb.d[o] = nv
    rb.fix_crcs(); rb.save(sys.argv[2]); print("owned bytes", sorted(own), "bits changed", n)
