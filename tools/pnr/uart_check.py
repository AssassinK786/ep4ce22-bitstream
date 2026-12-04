#!/usr/bin/env python3
"""UART end-to-end check of a pnr_uart* board file: (1) read the ROM words back out of the .rbf through the measured M9K init
map (fuzz/m9k_init33.json), (2) run the design's behaviour (phase-accumulator baud tick K, 8-bit address counter, address
register in the M9K, MQ7 and TX registers) clock by clock for N clocks, (3) decode the TX line with an ideal UART receiver at the
nominal baud rate (sampling mid-bit) and print the text.  usage: uart_check.py file.rbf K NBITS BAUD [clocks]"""
import sys, os, json
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, R + "/tools")
from rbf import F0, FLEN
rbf, K, NB, BAUD = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4])
N = int(sys.argv[5]) if len(sys.argv) > 5 else 600000
d = open(rbf, "rb").read()
words = [0] * 256
for key, (f, b, k, inv) in json.load(open(R + "/fuzz/m9k_init33.json")).items():
    a, bit = map(int, key.split(","))
    words[a] |= (((d[F0 + FLEN * f + b] >> k) & 1) ^ inv) << bit
acc = ep = t = a = 0
areg = 0; q7 = 0; mq = 0; tx = 0
line = []
M = (1 << NB) - 1
for c in range(N):
    nacc = (acc + K) & M; nep = (acc >> (NB - 1)) & 1; nt = ((acc >> (NB - 1)) & 1) & (1 - ep)
    na = (a + 1) & 255 if t else a
    ntx = mq; nmq = (words[areg] >> 7) & 1; nareg = a          # M9K registers the address; q combinational; MQ7 reg; TX reg
    acc, ep, t, a, areg, mq, tx = nacc, nep, nt, na, nareg, nmq, ntx
    line.append(tx)
# ideal receiver
per = 50e6 / BAUD
out = []; i = 0
while i < len(line) - 12 * per:
    if line[i] == 1 and line[i + 1] == 0:                       # falling edge = start bit
        s = i + 1
        bits = [line[int(s + per * (k + 0.5))] for k in range(10)]
        if bits[0] == 0 and bits[9] == 1:
            out.append(sum(b << j for j, b in enumerate(bits[1:9])))
            i = int(s + per * 9.5); continue
    i += 1
txt = bytes(out).decode("latin1")
print("ROM words nonzero:", sum(1 for w in words if w), " decoded bytes:", len(out))
print(repr(txt[:64]))
exp = b"DE0 open flow\r\n"
print("OK" if txt.encode("latin1").startswith(exp * 3) else "MISMATCH")
