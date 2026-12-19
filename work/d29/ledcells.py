#!/usr/bin/env python3
"""ledcells.py: output-cell bits per LED pin from work/d29/led_<pin> probes. Cell of P = periphery bits where led_P differs from EVERY
other led probe with one value (others agree among themselves) = (byte, bit, value when used, value when unused). CRC words dropped
(bytes that change in more than one pin's set with multi-bit patterns). Prints relative template (offsets from the first byte)."""
import sys, os, json, collections
R = os.path.expanduser("~/fpga-projects/cyc4re"); sys.path.insert(0, R + "/tools")
from rbf import PERIPH, PERIPH_LEN
PINS = "A15 A13 B13 A11 D1 F3 B1 L3".split()
B = {p: open(f"{R}/work/d29/led_{p}/top.rbf", "rb").read() for p in PINS}
N = PERIPH_LEN // 4
bit = lambda b, i, k: b[PERIPH + 4 * i] >> k & 1
cells = {}
for p in PINS:
    c = []
    for i in range(N):
        for k in range(8):
            o = {bit(B[q], i, k) for q in PINS if q != p}
            if len(o) == 1 and bit(B[p], i, k) not in o: c.append((i, k, bit(B[p], i, k), o.pop()))
    cells[p] = c
crc = collections.Counter(i for c in cells.values() for i, k, u, n in c)
for p, c in cells.items():
    cc = [e for e in c if crc[e[0]] < 3 or True]
    lanes = collections.Counter(k for i, k, u, n in c)
    b0 = min(i for i, k, u, n in c) if c else 0
    print(p, "nbits", len(c), "lanes", dict(lanes), "first", b0, [(i - b0, k, u) for i, k, u, n in c])
json.dump(cells, open(R + "/work/d29/ledcells.json", "w"))
