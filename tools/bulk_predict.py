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
R4S = json.load(open("fuzz/r4_mux_slots.json"))
BADC = collections.Counter()
def place(n):
    """node -> (LAB x, y, frames, first bit) of its mux"""
    t, x, y, i = n
    if t == "LOCAL_INTERCONNECT" and i < 38: f, b = LI[i]; return x, y, range(f, f + (4 if f == -16 else 3)), b
    if t == "C4" and i < 12: return (x + 1, y - 1, range(-16, -12), C4B[i] - 2) if x + 1 in CB else (x, y - 1, range(19, 23), C4B[i] - 2)
    if t == "C4" and i < 24: b = [0, 6, 12, 16, 22, 26, 40, 46, 50, 56, 62, 66][i - 12]; return (x + 1, y + 4, range(-16, -12), b) if x + 1 in CB else (x, y + 4, range(19, 23), b)
    if t == "R4" and i < 34:
        b = R4S[f"{i},{(x + y) % 4}"]; return (x, y, range(-19, -16), b) if i < 17 else (x + 3, y, range(13, 16), b)
def codes(D):
    win, src = load(D); cache = {}
    for n, a in src.items():
        p = place(n)
        if not p or p[0] not in CB or p[1] not in RW: continue
        x, y, fr, b = p
        if (x, y) not in cache: cache[x, y] = win(x, y)
        w = cache[x, y]; yield n, a, tuple((f - fr[0], k) for f in fr for k in (0, 1) if w[f - B.FLO, b + k - B.DLO])
def group(n):
    """the part of the LAB coordinate the code depends on: R4, C4: (column + row) mod 4; local lines: column mod 8, row mod 4 (not for a LE buffer source: column mod 8 only)"""
    return (n[1] + n[2]) % 4 if n[0] != "LOCAL_INTERCONNECT" else (n[1] % 8, n[2] % 4)
key = lambda n, a: (n[0], n[3], group(n), a[0], a[1] - n[1], a[2] - n[2], a[3])
if __name__ == "__main__":
    T = collections.defaultdict(collections.Counter); R = collections.defaultdict(collections.Counter)
    for D in sys.argv[1].split(","):
        for n, a, c in codes(D): T[key(n, a)][c] += 1; k = key(n, a); R[k[:2] + k[3:]][c] += 1
    for t in ("LOCAL_INTERCONNECT", "C4", "R4"):
        r = [c for k, c in T.items() if k[0] == t and sum(c.values()) > 1]; q = [c for k, c in R.items() if k[0] == t and sum(c.values()) > 1]
        print(t, "keys", sum(k[0] == t for k in T), "seen twice+", len(r), "always one code", sum(len(c) == 1 for c in r), "| without the group:", len(q), sum(len(c) == 1 for c in q),
              "| code sizes", dict(collections.Counter(len(x) for k, c in T.items() if k[0] == t for x in c)))
    n_ = collections.Counter(); bad = []
    for n, a, c in codes(sys.argv[2]):
        k = key(n, a)
        if k not in T: n_[n[0], "not seen in training"] += 1; continue
        ok = T[k].most_common(1)[0][0] == c; n_[n[0], "right" if ok else "WRONG"] += 1
        if not ok: BADC[n[0], "x", n[1]] += 1; BADC[n[0], "y", n[2]] += 1; bad.append((n, a, c, dict(T[k])))
    print("test", dict(n_)); [print("  ", b) for b in bad[:8]]; print("wrong, most common places", BADC.most_common(14))
    if "--save" in sys.argv: json.dump([[list(k), [[list(map(list, c)), m] for c, m in v.items()]] for k, v in sorted(T.items(), key=str)], open(sys.argv[sys.argv.index("--save") + 1], "w"), separators=(",", ":"))
