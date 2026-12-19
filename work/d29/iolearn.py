#!/usr/bin/env python3
"""iolearn.py: IO route codes from work/d29/iop_* probes (rcf + rbf).
For every edge e with an IO-side endpoint (IO_DATAIN source, BLOCK_INPUT_MUX dest, or a node in the IO rows/columns y in {0,34}, x in {0,53}):
  code(e) = (bits set in EVERY probe containing e) - (bits set in ANY probe not containing e)   [CRAM 1-bits, CRC bytes excluded]
Writes work/d29/iocodes.json {"src|dst": {"bits": [[f,b,k],...], "n": probes}} and prints a summary. Leave-one-probe-out check:
for each probe, rebuild codes without it, check its IO edges' code bits are set in it and that no code bit of an absent edge is set."""
import os, sys, glob, json, collections
R = os.path.expanduser("~/fpga-projects/cyc4re"); sys.path[:0] = [R + "/tools", R + "/tools/cv38"]
from bulk_learn import edges
from rbf import F0, FLEN
def ones(p):
    d = open(p, "rb").read(); s = set()
    for f in range(2400):
        o = F0 + FLEN * f
        if o + FLEN > len(d): break
        for b in range(1, 296):
            v = d[o + b]
            if v:
                for k in range(8):
                    if v >> k & 1: s.add((f, b, k))
    return s
def io_edge(a, b):
    edge = lambda n: n[2] in (0, 34) or n[1] in (0, 53)
    return a[0] == "IO_DATAIN" or b[0] == "BLOCK_INPUT_MUX" or edge(a) or edge(b)
if __name__ == "__main__":
  exec(compile('''P = sorted(d for d in glob.glob(R + "/work/d29/iop_*") if os.path.exists(d + "/top.rcf") and os.path.exists(d + "/top.rbf"))
S = {d: ones(d + "/top.rbf") for d in P}
E = {d: {(a, b) for a, b in edges(d + "/top.rcf") if io_edge(a, b)} for d in P}
def learn(ps):
    allE = set().union(*(E[d] for d in ps)); C = {}
    for e in allE:
        w = [d for d in ps if e in E[d]]; wo = [d for d in ps if e not in E[d]]
        I = set.intersection(*(S[d] for d in w)); U = set().union(*(S[d] for d in wo)) if wo else set()
        C[e] = (I - U, len(w), len(wo))
    return C
C = learn(P)
key = lambda e: "|".join(f"{n[0]}:{n[1]},{n[2]},{n[3]}" for n in e)
json.dump({key(e): {"bits": sorted(map(list, c)), "n": n, "n_without": m} for e, (c, n, m) in C.items()}, open(R + "/work/d29/iocodes.json", "w"))
print("probes", len(P), "IO edges", len(C))
for e, (c, n, m) in sorted(C.items(), key=lambda t: -t[1][1])[:60]: print(f"{key(e):70s} n={n:2d} without={m:2d} bits={len(c)}")
ok = tot = 0
for d in P:
    c = learn([q for q in P if q != d]); bad = []
    for e in E[d]:
        if e in c and c[e][2] > 0: tot += 1; ok += c[e][0] <= S[d]
    for e, (cc, n, m) in c.items():
        if e not in E[d] and m > 0 and cc and cc <= S[d]: bad.append(key(e))
    if bad: print("LOO", os.path.basename(d), "absent edge's code fully set:", bad[:3])
print(f"LOO: present IO edges with learnable code fully set {ok}/{tot}")
''', 'iolearn', 'exec'))
