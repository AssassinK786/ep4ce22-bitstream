#!/usr/bin/env python3
"""D24: learn the LOCAL_INTERCONNECT and C4 multiplexer codes from some full Quartus designs and predict them in another one.
usage: bulk_predict.py TRAIN[,TRAIN...] TEST [--save FILE]
key = (dest type, dest index, group of the LAB, source type, source offset, source index); the code = bits of the mux that are 1, as (frame, bit) from the start of the mux."""
import sys, json, collections, os
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path[:0] = ["tools", "tools/cv38"]
import bulk_mux as B
from bulk_mux import load, CB, RW
B.FLO, B.FHI, B.DLO, B.DHI = -26, 34, -4, 76
C4B = [0, 4, 10, 16, 20, 26, 40, 44, 50, 56, 60, 66]              # rows of the twelve C4 muxes of a LAB (bits b-2, b-1)
LI = [(13, b) for b in (0, 4, 8, 12, 16, 20, 24, 28, 36, 40, 44, 48, 56, 60, 64)] + [(-19, b) for b in (-2, 2, 6, 14, 18, 22, 26, 38, 42, 46, 50, 54, 58, 62, 66)] + [(-16, b) for b in (4, 10, 20, 28, 36, 44, 52, 60)]
R24P = [-2, 2, 6, 10, 14, 18, 22, 26, 39, 43, 47, 51, 55, 59, 63, 67]; C16P = [1, 5, 9, 13, 17, 21, 25, 29, 36, 40, 44, 48, 52, 56, 60, 64]
R4S = json.load(open("fuzz/r4_mux_slots.json"))
# 6v: wires cut short by the chip edge (row 0, column 0) or by the JTAG block (columns 1..8, rows 18..21 have no LABs) carry other numbers.
# canon() gives the name the wire would have without the cut: the position counted from its driver LAB and its normal index.
BOT = {0: (3, 2, 1, 4), 1: (1, 4, 3, 2), 2: (2, 1, 4, 3), 3: (4, 3, 2, 1)}       # row 0: column % 4 -> driver row for index % 4
LEFT = {0: (2, 1, 0, 3), 1: (2, 1, 0, 3), 2: (3, 2, 1, 0), 3: (3, 2, 1, 0)}       # column 0: row % 4 -> driver column for index % 4
LEFT9 = {2: (2, 1, 0, 3), 3: (2, 1, 0, 3), 0: (1, 0, 3, 2), 1: (1, 0, 3, 2)}                         # column 9, rows 18..21
H21 = {0: (23, 24), 1: (24, 23), 2: (24, 23), 3: (24, 23)}; H17 = {0: (22, 25), 1: (25, 22), 2: (22, 25), 3: (22, 25)}
C16B = {}        # row 0: (index, column % 8) -> driver row of a C16 cut by the bottom edge, filled by learn_clip()
def learn_clip(Ds):
    from bulk_learn import edges
    c = collections.defaultdict(collections.Counter)
    for D in Ds:
        for a, b in edges(f"{D}/top.rcf"):
            if b[0] == "C16" and b[2] == 0 and a[0] in ("R4", "R24"): c[b[3], b[1] % 8][a[2]] += 1
    C16B.update({k: v.most_common(1)[0][0] for k, v in c.items()})
def r24dir(x, y): return "R" if (x % 2 == 0) == (y % 4 < 2) else "L"
def canon(n):
    t, x, y, i = n
    if t == "R24" and x == 0 and i >= 12:                     # cut by the left edge: driver column 1..24
        D = 2 * ((i - 13) % 12) + 1 + (y % 4 >= 2); return t, D - 24, y, 0
    if t == "C16" and y == 0 and (i, x % 8) in C16B and (i >= 2 or C16B[i, x % 8] not in (-1, 16)):
        return t, x, C16B[i, x % 8] - 16, 1
    if t == "C4":
        if y == 0: return t, x, BOT[x % 4][i % 4] - 4, 12 + i // 4
        if x <= 8 and y == 21 and i < 24: return t, x, H21[x % 4][i % 2] - 4, 12 + i // 2
        if x <= 8 and y == 17 and 12 <= i < 36: return t, x, H17[x % 4][i % 2] - 4, 12 + (i - 12) // 2
    if t == "R4" and i >= 68 and (x == 0 or x == 9 and 18 <= y <= 21): return t, x + (LEFT9 if x else LEFT)[y % 4][i % 4] - 3, y, 17 + (i - 68) // 4
    return n
def place(n):
    """node (normal name, see canon) -> (LAB x, y, frames, first bit) of its mux"""
    t, x, y, i = n
    if t == "LOCAL_INTERCONNECT" and i < 38: f, b = LI[i]; return x, y, range(f, f + (4 if f == -16 else 3)), b
    if t == "C4" and i < 12: return (x + 1, y - 1, range(-16, -12), C4B[i] - 2) if x + 1 in CB else (x, y - 1, range(19, 23), C4B[i] - 2)
    if t == "C4" and i < 24: b = [0, 6, 12, 16, 22, 26, 40, 46, 50, 56, 62, 66][i - 12]; return (x + 1, y + 4, range(-16, -12), b) if x + 1 in CB else (x, y + 4, range(19, 23), b)
    if t == "R24" and i == 0:                                                          # 6v: one R24 driver per LAB, frame -23 (one of 16) and frames -22..-20
        X = x if r24dir(x, y) == "R" else x + 24
        # 6x/6y: on by default since 6y (R24W=0 disables); adds the second R24 mux block (inputs from R24/C16): frame -27 x R24P + bit 30 of frames -26/-25/-24
        return X, y, None, [(-23, b) for b in R24P] + [(f, 30) for f in (-22, -21, -20)] + \
            ([(f, 30) for f in (-26, -25, -24)] if os.environ.get("R24W", "1") != "0" else []) + \
            ([(-27, b) for b in R24P] if os.environ.get("R24W") == "27" else [])   # frame -27 is noisy in training (other config?)
    if t == "C16" and i in (0, 1):                                                     # 6v: index 0 is driven from the row below, 1 from 16 rows above; frame 12 (one of 16) and frames 13..15
        return x, y - 1 if i == 0 else y + 16, None, [(12, b) for b in C16P] + [(f, 35) for f in (13, 14, 15)]
    if t == "R4" and i < 34:
        b = R4S[f"{i},{(x + y) % 4}"]; return (x, y, range(-19, -16), b) if i < 17 else (x + 3, y, range(13, 16), b)
def codes(D):
    win, src = load(D); cache = {}
    for n, a in src.items():
        p = place(canon(n))
        if not p or p[0] not in CB or p[1] not in RW: continue
        x, y, fr, b = p
        if n[0] == "C4" and n[1] <= 8 and (18 <= y <= 21 or n[2] == 22 and n[3] >= 12 and a[0] == "C4" and a[2] <= 17): continue   # driven by a repeater inside the JTAG block: position of its bits unknown
        if (x, y) not in cache: cache[x, y] = win(x, y)
        w = cache[x, y]
        if fr is None: yield n, a, tuple(q for q in b if w[q[0] - B.FLO, q[1] - B.DLO]); continue
        yield n, a, tuple((f - fr[0], k) for f in fr for k in (0, 1) if w[f - B.FLO, b + k - B.DLO])
def rel(n, a):
    """source position relative to the (normal-name) destination; rows 18..21 are left out for a wire that passes the JTAG block"""
    dy = a[2] - n[2]
    if n[1] <= 8 or a[1] <= 8:
        up = lambda q: q[0] == "C4" and q[3] < 12 and q[2] <= 17; dn = lambda q: q[0] == "C4" and q[3] >= 12 and q[2] >= 18
        if a[0] == "C4":
            ny = n[2] - 1 if n[0] == "C4" and n[3] < 12 else n[2] + 4 if n[0] == "C4" else n[2]      # row of the mux
            if up(a) and ny >= 22: dy += 4
            if dn(a) and ny <= 17: dy -= 4
    return a[1] - n[1], dy
_LONG = (lambda n: (n[1], n[2] % 4), lambda n: (n[1] % 16, n[2] % 4), lambda n: (n[1] % 8, n[2] % 4), lambda n: (n[1] % 2, n[2] % 2))   # 6v: the M9K/DSP columns break the period
LEVELS = {"R24": _LONG, "C16": _LONG,
          "LOCAL_INTERCONNECT": (lambda n: (n[1] % 8, n[2] % 4),),
          "C4": (lambda n: (n[1] % 8, n[2] % 4), lambda n: (n[1] % 4, n[2] % 4), lambda n: (n[1] + n[2]) % 4),
          "R4": (lambda n: (n[1] % 4, n[2] % 4), lambda n: (n[1] + n[2]) % 4)}
def keys(n, a):
    """lookup keys, finest first"""
    n, a = canon(n), canon(a); dx, dy = rel(n, a)
    if a[0] == "C4" and a[1] <= 8 and a[2] == 22: a = ("C4H",) + a[1:]        # wire that starts inside the JTAG block: its normal index is not known
    return [(n[0], n[3], l, g(n), a[0], dx, dy, a[3]) for l, g in enumerate(LEVELS[n[0]])]
def learn(Ds):
    T = collections.defaultdict(collections.Counter)
    for D in Ds:
        for n, a, c in codes(D):
            for k in keys(n, a): T[k][c] += 1
    return T
def lookup(T, n, a, least=1):
    """(code, times seen, times another code was seen) from the finest key that was seen; None = never seen"""
    for k in keys(n, a):
        if k in T:
            c, m = T[k].most_common(1)[0]
            if sum(T[k].values()) >= least: return c, m, sum(T[k].values()) - m
# 6u key, kept for work/bulk/all.json (written by the 6u version) and tools/bulk_vs_board.py
def group(n):
    return (n[1] + n[2]) % 4 if n[0] != "LOCAL_INTERCONNECT" else (n[1] % 8, n[2] % 4)
key = lambda n, a: (n[0], n[3], group(n), a[0], a[1] - n[1], a[2] - n[2], a[3])
if __name__ == "__main__":
    learn_clip(sys.argv[1].split(",")); T = learn(sys.argv[1].split(",")); n_ = collections.Counter(); bad = []
    for t in ("LOCAL_INTERCONNECT", "C4", "R4", "R24", "C16"):
        for l in range(len(LEVELS[t])):
            r = [c for k, c in T.items() if k[0] == t and k[2] == l]; q = [c for c in r if sum(c.values()) > 1]
            print(t, "level", l, "keys", len(r), "seen twice+", len(q), "always one code", sum(len(c) == 1 for c in q))
    for n, a, c in codes(sys.argv[2]):
        r = lookup(T, n, a); w = "not seen in training" if not r else "right" if r[0] == c else "WRONG"; n_[n[0], w] += 1
        if w == "WRONG": bad.append((n, a, canon(n), canon(a), c, dict(T[next(k for k in keys(n, a) if k in T)])))
    print("test", {f"{a} {b}": v for (a, b), v in sorted(n_.items())}); tot = collections.Counter()
    for (a, b), v in n_.items(): tot[b] += v
    print("total", dict(tot)); [print("  ", b) for b in bad[:int(os.environ.get("SHOW", 40))]]
    if "--save" in sys.argv: json.dump([[list(k), [[list(map(list, c)), m] for c, m in v.items()]] for k, v in sorted(T.items(), key=str)], open(sys.argv[sys.argv.index("--save") + 1], "w"), separators=(",", ":"))
