#!/usr/bin/env python3
"""6v: board test of routing codes taken only from the chip-wide table (tools/bulk_predict.py).
A Quartus design (register chain, one register per LAB, tools: work/bulk_board/chain) is rerouted: every register-to-register
net gets a new path over wires the design does not use, from the source LE buffer to the same LOCAL_INTERCONNECT line, with every
multiplexer code looked up in the table. The old path's multiplexers are cleared.
usage: bulk_board.py DESIGN_DIR TRAIN[,TRAIN...] NAME [--zhop K]   -> work/NAME_open.rbf, work/NAME_paths.json
  --zhop K: Z control, the new path of hop K loses the code of its first wire after the LE buffer (expected FAIL); --ztype R24: of its first R24 instead."""
import sys, os, json, re, collections
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path[:0] = ["tools", "tools/cv38"]
import bulk_predict as P
from bulk_mux import CB, RW
from bulk_learn import edges
from wire_harvest import LIN
from rbf import Rbf, F0, FLEN

D, TRAIN, NAME = sys.argv[1], sys.argv[2].split(","), sys.argv[3]
ZHOP = int(sys.argv[sys.argv.index("--zhop") + 1]) if "--zhop" in sys.argv else None
ZTYPE = sys.argv[sys.argv.index("--ztype") + 1] if "--ztype" in sys.argv else None     # drop the code of the first wire of this type instead
MAXLEN = int(os.environ.get("MAXLEN", 4))
TYPES = os.environ.get("TYPES", "C4,R4").split(",")
P.learn_clip(TRAIN); T = P.learn(TRAIN)
INV = {LIN(b, l): (b, l) for b in range(1, 296) for l in range(8)}

def region(n):
    """absolute (frame, byte, bit) of all bits of the multiplexer of node n, or None"""
    p = P.place(P.canon(n))
    if not p or p[0] not in CB or p[1] not in RW: return None
    x, y, fr, b = p
    pos = list(b) if fr is None else [(f, b + k) for f in fr for k in (0, 1)]
    base = LIN(*RW[y]); out = []
    for f, db in pos:
        q = INV.get(base + db)
        if q is None: return None
        out.append((CB[x] + f, q[0], q[1]))
    return out, pos

def codebits(n, c):
    p = P.place(P.canon(n)); x, y, fr, b = p
    reg, pos = region(n)
    rel = list(c) if fr is None else [(fr[0] + f, b + k) for f, k in c]
    return [reg[pos.index(r)] for r in rel]

# source candidates of a destination, from the finest table level only, codes that never disagreed and were seen at least twice
# (finest level first; a coarser key only for a source that no finer key covers, and only if it never disagreed either)
IDX = collections.defaultdict(list); BAD = set()
for k, cnt in T.items():
    c, m = cnt.most_common(1)[0]
    if len(cnt) == 1 and m >= int(os.environ.get("LEAST", 2)) and c: IDX[k[:4]].append((k[4], k[5], k[6], k[7], c, m))
    else: BAD.add(k)

def ok_node(n):
    t, x, y, i = n
    if t == "LE_BUFFER": return True
    return t in TYPES and 10 <= x <= 52 and 2 <= y <= 32 and P.canon(n) == n and region(n) is not None

def sources(v):
    seen = set()
    for l, lv in enumerate(P.LEVELS[v[0]][:int(os.environ.get("LEVELS", 9))]):
        for st, dx, dy, si, c, m in IDX.get((v[0], v[3], l, lv(v)), ()):
            u = (st, v[1] + dx, v[2] + dy, si)
            if u in seen or any((v[0], v[3], f, P.LEVELS[v[0]][f](v), st, dx, dy, si) in BAD for f in range(l)): continue
            seen.add(u)
            if ok_node(u): yield u, c, m

nets = []                                   # (source LE buffer, [nodes...], dest LI) per register net
cur = []
for l in open(f"{D}/top.rcf"):
    if l.startswith("signal_name"): cur = []; name = l.split()[2]
    m = re.match(r"\s*(\w+):X(\d+)Y(\d+)S\d+I(\d+);", l)
    if m: cur.append((m[1], int(m[2]), int(m[3]), int(m[4])))
    if "dest = ( r[" in l and name.startswith("r["): nets.append((name, cur[:]))
used = set()
for a, b in edges(f"{D}/top.rcf"): used |= {a, b}
taken = set(used)
rb = Rbf.load(f"{D}/top.rbf"); keep = collections.Counter()
for n in used:
    r = region(n)
    if r: keep.update(set(r[0]))
plan = []
ONLY = os.environ.get("HOPS")                    # reroute only these hops (comma list of register numbers), the others keep the Quartus route
for name, path in sorted(nets, key=lambda q: int(re.search(r"\d+", q[0])[0])):
    S, L = path[0], path[-1]
    assert S[0] == "LE_BUFFER" and L[0] == "LOCAL_INTERCONNECT", path
    # backward breadth-first search from the LI line to the source LE buffer over free wires
    prev = {L: None}; front = [L]; found = None
    for depth in range(MAXLEN):
        nxt = []
        for v in front:
            for u, c, m in sources(v):
                if u == S and depth >= 1 and v not in path[1:-1] : found = (u, v, c); break
                if u in prev or u in taken or u[0] == "LE_BUFFER": continue
                prev[u] = (v, c); nxt.append(u)
            if found: break
        if found: break
        front = nxt
    if not found: print(name, "no new path", path); continue
    u, v, c = found; chain = [(u, v, c)]
    while v != L:
        w, c2 = prev[v]; chain.append((v, w, c2)); v = w
    # chain: (source, dest, code of dest's mux for that source)
    newn = [d for _, d, _ in chain]
    if any(n in taken for n in newn[:-1]): print(name, "clash"); continue
    taken |= set(newn)
    if ONLY and name[2:-1] not in ONLY.split(","): continue
    plan.append((name, path, chain))
    print(name, "old", [f"{n[0][:2]}{n[1]},{n[2]}:{n[3]}" for n in path], "new", [f"{d[0][:2]}{d[1]},{d[2]}:{d[3]}" for _, d, _ in chain])

# edit: clear old multiplexers (except bits other used nodes need), then write the new codes
setb, clr = set(), set()
newnodes = {d for _, _, ch in plan for _, d, _ in ch}
need = collections.Counter()
for n in (used - {d for _, p, _ in plan for d in p[1:]}) | newnodes:
    r = region(n)
    if r: need.update(set(r[0]))
for name, path, chain in plan:
    for n in path[1:]:
        if region(n): clr |= set(region(n)[0])          # an old wire with an unknown multiplexer stays; the LI line is rewritten anyway
    for k, (u, d, c) in enumerate(chain):
        clr |= set(region(d)[0])
        if ZHOP is not None and name == f"r[{ZHOP}]" and (d[0] == ZTYPE and all(q[1][0] != ZTYPE for q in chain[:k]) if ZTYPE else k == 0): continue
        setb |= set(codebits(d, c))
conf = (clr - setb) & set(need)
for f, b, ln in clr:
    o = F0 + FLEN * f + b; rb.d[o] &= ~(1 << ln)
for f, b, ln in setb:
    o = F0 + FLEN * f + b; rb.d[o] |= 1 << ln
rb.fix_crcs(); open(f"work/{NAME}_open.rbf", "wb").write(rb.d)
json.dump([[nm, p, [[u, d, c] for u, d, c in ch]] for nm, p, ch in plan], open(f"work/{NAME}_paths.json", "w"))
print("hops rerouted", len(plan), "of", len(nets), "codes written", sum(len(ch) for _, _, ch in plan), "bits set", len(setb), "cleared", len(clr),
      "| cleared bits inside the multiplexer area of another used wire:", len(conf), "| by type", dict(collections.Counter(d[0] for _, _, ch in plan for _, d, _ in ch)))
# 6v check: bits that were 1 in the Quartus bitstream and are 0 now must be bits of the old paths' own codes (read from the Quartus bitstream)
q = Rbf.load(f"{D}/top.rbf").d; oldcode = set()
for name, path, chain in plan:
    for n in path[1:]:
        r = region(n)
        if r: oldcode |= {p for p in r[0] if q[F0 + FLEN * p[0] + p[1]] >> p[2] & 1}
lost = [(f, b, ln) for f in range(2386) for b in range(1, 296) for ln in range(8)
        if (q[F0 + FLEN * f + b] >> ln & 1) and not (rb.d[F0 + FLEN * f + b] >> ln & 1) and (f, b, ln) not in oldcode]
print("1-bits cleared that belong to no old path code:", len(lost), lost[:10])
# 6v check 2: bits set inside the multiplexer area of a wire that stays in use (not rerouted, not new) would add a second input there
stay = used - {d for _, p, _ in plan for d in p[1:]} - newnodes
own = collections.defaultdict(list)
for n in stay:
    r = region(n)
    if r:
        for p in r[0]: own[p].append(n)
clash = [(p, own[p]) for p in setb if p in own]
print("bits set inside the multiplexer of a wire still in use:", len(clash), clash[:6])
