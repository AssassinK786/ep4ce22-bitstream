#!/usr/bin/env python3
"""wordfit.py W LO HI : fit periphery 16-bit word (logical bytes W, W+1) as an affine GF(2) function of the periphery bits in
logical bytes LO..HI (excluding W, W+1), over all rbf files under work/. Leave-10%-out check. Prints the bits with nonzero weight."""
import sys, os, glob, random
R = os.path.expanduser("~/fpga-projects/cyc4re"); sys.path.insert(0, R + "/tools")
from rbf import PERIPH, SIZE
W, LO, HI = map(int, sys.argv[1:4])
files = sorted(set(glob.glob(R + "/work/*.rbf") + glob.glob(R + "/work/*/top.rbf") + glob.glob(R + "/work/*/*/top.rbf")))
rows = set()
for f in files:
    b = open(f, "rb").read()
    if len(b) != SIZE: continue
    x = tuple(b[PERIPH + 4 * i] for i in range(LO, HI + 1) if i not in (W, W + 1)); y = b[PERIPH + 4 * W] | b[PERIPH + 4 * W + 4] << 8
    rows.add((x, y))
rows = list(rows); random.seed(1); random.shuffle(rows)
idx = [i for i in range(LO, HI + 1) if i not in (W, W + 1)]
def vec(x): v = 1
for_bits = [(i, k) for i in idx for k in range(8)]
def tobits(x):
    v = 1                                           # bit 0 = constant
    for j, byte in enumerate(x):
        v |= byte << (1 + 8 * j)
    return v
def solve(rs):
    # Gaussian elimination per output bit: find w with parity(w & v) = y_bit
    sol = []
    for ob in range(16):
        piv = {}
        for x, y in rs:
            v = tobits(x); t = (y >> ob) & 1
            while v:
                h = v.bit_length() - 1
                if h in piv: pv, pt = piv[h]; v ^= pv; t ^= pt
                else: piv[h] = (v, t); break
            else:
                if t: return None, ob                   # inconsistent
        w = 0                                           # back-substitute (free vars = 0)
        for h in sorted(piv):
            pv, pt = piv[h]; s = pt ^ (bin(pv & w & ~(1 << h)).count("1") & 1)
            if s: w |= 1 << h
        sol.append(w)
    return sol, None
n = len(rows); k = n * 9 // 10
sol, bad = solve(rows[:k])
print("files", len(files), "distinct rows", n)
if sol is None: print("inconsistent at output bit", bad); sys.exit()
ok = sum(all(((y >> ob) & 1) == (bin(sol[ob] & tobits(x)).count("1") & 1) for ob in range(16)) for x, y in rows[k:])
print(f"held-out {ok}/{n - k}")
used = sorted({b for w in sol for b in range(1, w.bit_length()) if w >> b & 1})
print("bits with weight:", [(idx[(b - 1) // 8], (b - 1) % 8) for b in used][:80], "const", [w & 1 for w in sol])
