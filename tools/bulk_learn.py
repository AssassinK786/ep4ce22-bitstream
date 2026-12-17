#!/usr/bin/env python3
"""D24: learn routing codes for the whole chip from one full Quartus design (top.rcf from quartus_cdb --back_annotate=routing + top.rbf).
usage: bulk_learn.py DIR   -> prints consistency of the local-line codes"""
import sys, re, json, collections, os
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path[:0] = ["tools", "tools/cv38"]
from rbf import Rbf, F0, FLEN
from rlabel import relbyte
from universal import code, isl
G = json.load(open("fuzz/lab_grid.json")); CB = {int(k): v for k, v in G["col"].items()}; RW = {int(k): v for k, v in G["row"].items()}
NODE = re.compile(r"\s*(\w+):X(\d+)Y(\d+)S(\d+)I(\d+);")
def edges(path):
    """(source node, dest node) pairs. A wire that branches is written 'label = L, NODE;'; 'branch_point = L;' continues from it."""
    E, lab, prev = set(), {}, None
    for l in open(path):
        if l.startswith("signal_name"): lab, prev = {}, None; continue
        m = re.match(r"\s*branch_point\s*=\s*([^;,\s]+)", l)
        if m: prev = lab.get(m[1]); assert prev, l; continue
        m = re.match(r"\s*(?:label\s*=\s*([^,;\s]+)\s*,\s*)?(\w+):X(\d+)Y(\d+)S(\d+)I(\d+);", l)
        if m:
            n = (m[2], int(m[3]), int(m[4]), int(m[6]))
            if prev: E.add((prev, n))
            prev = n
            if m[1]: lab[m[1]] = n
        elif not l.strip() or l.startswith("}"): prev = None
    return E
def getter(path):
    d = Rbf.load(path).d
    def bit(x, y, df, db):
        b, ln = relbyte(*RW[y], db)
        return d[F0 + FLEN * (CB[x] + df) + b] >> ln & 1 if 0 <= ln < 8 else 0
    return bit
if __name__ == "__main__":
    D = sys.argv[1]; E = edges(f"{D}/top.rcf"); bit = getter(f"{D}/top.rbf")
    k = collections.Counter((a[0], b[0]) for a, b in E); print(len(E), "edges", k.most_common(14))
    POS = collections.defaultdict(collections.Counter)
    for c in (37, 38, 39):
        for e in json.load(open(f"fuzz/col_vert_{c}.json")):
            b = code(e)
            for x in b or []:
                if isl(x): POS[e["chain"][-1][3]][(x[0] > 0, x[1])] += 1
    print("lines with a known position:", len(POS), sorted(POS))
    T = collections.defaultdict(collections.Counter)
    for a, b in E:
        if b[0] != "LOCAL_INTERCONNECT" or b[1] not in CB or b[2] not in RW or b[3] not in POS or a[0] not in ("C4", "R4", "LE_BUFFER"): continue
        (sg, t), _ = POS[b[3]].most_common(1)[0]
        fr = (13, 14, 15) if sg else (-19, -18, -17, -16, -15, -14, -13)
        w = tuple((df, db) for df in fr for db in (t - 1, t, t + 1) if bit(b[1], b[2], df, db))
        T[(b[1], a[0], a[1] - b[1], a[2] - b[2], a[3], b[3])][w] += 1
    n = collections.Counter(); bysz = collections.Counter()
    for key, c in T.items():
        m, q = c.most_common(1)[0]; s = sum(c.values())
        if s >= 2: n[(key[1], "same" if q == s else "differs")] += 1
        bysz[(key[1], len(m))] += 1
    print("keys", len(T), "seen twice or more:", dict(n)); print("bits per code", sorted(bysz.items()))
    ex = [(k_, dict(c)) for k_, c in T.items() if len(c) > 1 and sum(c.values()) >= 4][:8]
    for e in ex: print("  ", e)
