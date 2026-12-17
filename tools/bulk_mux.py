#!/usr/bin/env python3
"""D24: multiplexer bits of every routing node type from full Quartus designs. A bit belongs to the mux of node (type, index) when it is 0 at every
LAB where that node is unused and 1 at some LABs where it is used; the code of a source is then the mux bits seen with that source.
usage: bulk_mux.py TRAIN_DIR[,DIR...] [TEST_DIR]   -> fuzz-style model in work/bulk/mux.json"""
import sys, json, collections, os, numpy as np
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path[:0] = ["tools", "tools/cv38"]
from rbf import Rbf, F0, FLEN
from wire_harvest import LIN
from bulk_learn import edges, CB, RW
FLO, FHI, DLO, DHI = -24, 48, -80, 160
def load(D):
    d = np.frombuffer(bytes(Rbf.load(f"{D}/top.rbf").d), dtype=np.uint8); nf = (len(d) - F0) // FLEN
    M = d[F0:F0 + nf * FLEN].reshape(nf, FLEN); L = np.array([[LIN(b, k) for k in range(8)] for b in range(1, 296)]); off = 200
    A = np.zeros((nf + 120, L.max() + 2 * off + 400), dtype=np.uint8)
    for k in range(8): A[60:60 + nf, L[:, k] + off] = M[:, 1:296] >> k & 1
    win = lambda x, y: A[60 + CB[x] + FLO:60 + CB[x] + FHI, LIN(*RW[y]) + off + DLO:LIN(*RW[y]) + off + DHI]
    E = edges(f"{D}/top.rcf"); src = {}
    for a, b in E: src.setdefault(b, a)
    return win, src
def samples(Ds):
    """(type, index) -> list of (window, source or None) over all LABs"""
    for D in Ds:
        win, src = load(D)
        yield D, win, src
if __name__ == "__main__":
    tr = [load(D) for D in sys.argv[1].split(",")]; LABS = sorted({(k[1], k[2]) for _, s in tr for k in s if k[0] == "LOCAL_INTERCONNECT" and k[1] in CB and k[2] in RW}); print("LABs", len(LABS))
    W = [np.stack([w(x, y) for x, y in LABS]) for w, _ in tr]; model = {}; st = collections.Counter()
    for typ, N in (("LOCAL_INTERCONNECT", 38), ("C4", 24), ("R4", 37)):
        for i in range(N):
            used = [np.array([(typ, x, y, i) in s for x, y in LABS]) for _, s in tr]
            U = np.concatenate([w[u] for w, u in zip(W, used)]); Z = np.concatenate([w[~u] for w, u in zip(W, used)])
            if len(U) < 5 or len(Z) < 5: st[typ, "too few"] += 1; print(typ, i, "used", len(U), "unused", len(Z)); continue
            z = Z.mean(0); u = U.mean(0); m = (z < .05) & (u > .04) & (u > 4 * z)
            pos = [(int(a) + FLO, int(b) + DLO) for a, b in zip(*np.nonzero(m))]
            S = collections.defaultdict(collections.Counter)
            for (w, s), WW in zip(tr, W):
                for q, (x, y) in enumerate(LABS):
                    a = s.get((typ, x, y, i))
                    if a: S[(x, a[0], a[1] - x, a[2] - y, a[3])][tuple(p for p in pos if WW[q][p[0] - FLO, p[1] - DLO])] += 1
            model[(typ, i)] = (pos, S); rep = [c for c in S.values() if sum(c.values()) > 1]
            st[typ, "keys"] += len(S); st[typ, "repeated"] += len(rep); st[typ, "one code"] += sum(len(c) == 1 for c in rep)
            print(typ, i, "used", len(U), "unused", len(Z), "mux bits", pos, "repeated keys", len(rep), "consistent", sum(len(c) == 1 for c in rep))
    print(dict(st))
    json.dump([[list(k), v[0], [[list(a), [[list(map(list, t)), n] for t, n in c.items()]] for a, c in v[1].items()]] for k, v in model.items()], open("work/bulk/mux.json", "w"))
