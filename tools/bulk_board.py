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
R0 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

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
    base = LIN(*RW[y])                                   # 6z4: bits outside the learned region (R24 half B, frame -27) placed directly
    return [reg[pos.index(r)] if r in pos else (CB[x] + r[0],) + INV[base + r[1]] for r in rel]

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
    return t in TYPES and int(os.environ.get("XMIN", 10)) <= x <= 52 and 2 <= y <= 32 and P.canon(n) == n and region(n) is not None

# 6w: EXACT=1 -> a link from or into an R24/C16 is used only if that exact pair of names occurs in a training route (the table keys
# use y % 4 and x % 8..16, but long-wire links are not periodic: e.g. R24(21,27)->R4(43,27,13) is in the table and illegal for Quartus)
EXACT = set()
if os.environ.get("EXACT"):
    for _D in TRAIN:
        for _a, _b in edges(f"{_D}/top.rcf"):
            if _a[0] in ("R24", "C16") or _b[0] in ("R24", "C16"): EXACT.add((tuple(_a), tuple(_b)))
# 6w: BAN=file -> links "T,x,y,i T,x,y,i" (source, destination) that Quartus refused in a forced route (work/d24/qforce_all.py)
BAN = set()
if os.environ.get("BAN") and os.path.exists(os.environ["BAN"]):
    for _l in open(os.environ["BAN"]):
        if _l.strip():
            _u, _v = [tuple(int(q) if q.lstrip("-").isdigit() else q for q in w.split(",")) for w in _l.split()]
            BAN.add((_u, _v))
# 6x: POSKEY=1 -> a link touching R24/C16 needs its key (src type,idx, dst type,idx, dx, dy, dst x, dst y%4) in a training route
# (work/d24/linkmodel.py: rejects 136/136 Quartus-banned long-wire links, keeps 76% of held-out training links)
POSK = set()
_pk = lambda u, v: (u[0], u[3], v[0], v[3], u[1] - v[1], u[2] - v[2], v[1], v[2] % 4)
# 6y: POSKEY=2 also keys every other link on (rel, dst x%4, dst y%4) (C4->R4: rejects 55/55 bans, keeps 99% held out)
_pk4 = lambda u, v: (u[0], u[3], v[0], v[3], u[1] - v[1], u[2] - v[2], v[1] % 4, v[2] % 4, "s")
_long = lambda u, v: u[0] in ("R24", "C16") or v[0] in ("R24", "C16")
_key = lambda u, v: _pk(u, v) if _long(u, v) else _pk4(u, v)
_K28 = {"rel": lambda u, v: (), "rel+y4": lambda u, v: (v[2] % 4,), "rel+x4y4": lambda u, v: (v[1] % 4, v[2] % 4),
        "rel+x8y4": lambda u, v: (v[1] % 8, v[2] % 4), "rel+xy4": lambda u, v: (v[1], v[2] % 4), "rel+xy": lambda u, v: (v[1], v[2])}
if os.environ.get("POSKEY") == "3":                  # 6z: key per (src type, dst type) chosen by work/d24/d28_eval.py
    _CH = json.load(open(R0 + "/work/d24/d28_keys.json"))
    _kf = lambda u, v: _K28[_CH.get(u[0] + "|" + v[0], "rel+x4y4")]
    _pk = _pk4 = _key = lambda u, v: (u[0], u[3], v[0], v[3], u[1] - v[1], u[2] - v[2]) + _kf(u, v)(u, v)
    for _D in open(R0 + "/work/d24/train_all.txt").read().split():
        for _a, _b in edges(f"{_D}/top.rcf"): POSK.add(_key(tuple(_a), tuple(_b)))
elif os.environ.get("POSKEY"):
    for _D in TRAIN:
        for _a, _b in edges(f"{_D}/top.rcf"):
            _a, _b = tuple(_a), tuple(_b)
            if _long(_a, _b): POSK.add(_pk(_a, _b))
            elif os.environ["POSKEY"] == "2": POSK.add(_pk4(_a, _b))
# 6z4: half-B table of the R24 mux from training bits (work/d24/f27.py rows): key (src type, idx, dx, dy, dst y%4) -> ((-27,p),(f,30))
B27 = {}
if os.path.exists(R0 + "/work/d24/f27_rows.json"):
    _bc = collections.defaultdict(collections.Counter)
    for _D, _a, _b, _A, _B in json.load(open(R0 + "/work/d24/f27_rows.json")):
        if -22 in _A and -21 in _A:
            _p = [q for q in _B if q not in (-26, -25, -24)]; _f = [q for q in _B if q in (-26, -25, -24)]
            if len(_p) == 1 and len(_f) == 1: _bc[(_a[0], _a[3], _a[1] - _b[1], _a[2] - _b[2], _b[2] % 4)][((-27, _p[0]), (_f[0], 30))] += 1
    B27 = {k: v.most_common(1)[0][0] for k, v in _bc.items() if len(v) == 1}
# 6z5: R24 code table (work/d24/r24key.py: key src type, idx, dx, dy, dst x, dst y%2 -> full code; LOO 99.93%), rows from the
# 22 training designs + Quartus assemblies of forced routes (work/d24/f27_rows2.json). R24C=0 disables.
R24C = {}
_rf = os.environ.get("R24ROWS", R0 + "/work/d24/f27_rows2.json")
if os.environ.get("R24C", "1") != "0" and os.path.exists(_rf):
    _rc = collections.defaultdict(collections.Counter)
    for _D, _a, _b, _A, _B in json.load(open(_rf)):
        if -22 in _A and -21 in _A:
            _p = [q for q in _B if q not in (-26, -25, -24)]; _f = [q for q in _B if q in (-26, -25, -24)]
            _c = ((-22, 30), (-21, 30), (-27, _p[0]), (_f[0], 30)) if len(_p) == 1 and len(_f) == 1 else None
        else:
            _p = [q for q in _A if q not in (-22, -21, -20)]; _f = [q for q in _A if q in (-22, -21, -20)]
            _c = ((-23, _p[0]), (_f[0], 30)) if len(_p) == 1 and len(_f) == 1 else None
        if _c: _rc[(_a[0], _a[3], _a[1] - _b[1], _a[2] - _b[2], _b[1], _b[2] % 2)][_c] += 1
    R24C = {k: v.most_common(1)[0][0] for k, v in _rc.items() if len(v) == 1}
def sources(v):
    seen = set()
    for l, lv in enumerate(P.LEVELS[v[0]][:int(os.environ.get("LEVELS", 9))]):
        for st, dx, dy, si, c, m in IDX.get((v[0], v[3], l, lv(v)), ()):
            u = (st, v[1] + dx, v[2] + dy, si)
            if u in seen or any((v[0], v[3], f, P.LEVELS[v[0]][f](v), st, dx, dy, si) in BAD for f in range(l)): continue
            seen.add(u)
            if (u, tuple(v)) in BAN: continue
            if POSK and (_long(u, tuple(v)) or os.environ["POSKEY"] in ("2", "3")) and _key(u, tuple(v)) not in POSK: continue
            if EXACT and (u[0] in ("R24", "C16") or v[0] in ("R24", "C16")) and (u, tuple(v)) not in EXACT: continue
            if v[0] == "R24":   # 6z4: R24 mux = 2 halves; selector (-22,30)+(-21,30) -> half B: one (-27,p) + one (f,30), f in -26..-24
                c = tuple(q for q in c if not (q[0] == -27 or (q[0] in (-26, -25, -24) and q[1] == 30)))
                if R24C:                                         # 6z5: full R24 code from the exact-column table; unknown key -> link not used
                    cc = R24C.get((u[0], u[3], u[1] - v[1], u[2] - v[2], v[1], v[2] % 2))
                    if cc is None: continue
                    c = cc
                elif (-22, 30) in c and (-21, 30) in c:
                    bb = B27.get((u[0], u[3], u[1] - v[1], u[2] - v[2], v[2] % 4))
                    if bb is None: continue                      # half-B code unknown for this geometry: do not use the link
                    c = c + bb
            if ok_node(u): yield u, c, m

nets = []                                   # (source LE buffer, [nodes...], dest LI) per register net
cur = []
for l in open(f"{D}/top.rcf"):
    if l.startswith("signal_name"): cur = []; name = l.split()[2]
    m = re.match(r"\s*(\w+):X(\d+)Y(\d+)S\d+I(\d+);", l)
    if m: cur.append((m[1], int(m[2]), int(m[3]), int(m[4])))
    if "dest = ( r[" in l and name.startswith("r["): nets.append((name, cur[:]))
# 6z: CONNS=1 -> every connection of the design (rcf_conns: fanout trees split per dest) that goes LE_BUFFER -> TYPES wires -> a LAB's
# LOCAL_INTERCONNECT is a routing task; all other connections (clock, I/O, LOCAL_LINE) stay as Quartus routed them
ALLC = []
if os.environ.get("CONNS"):
    sys.path.insert(0, R0 + "/work/d24"); import rcf_conns
    nets = []
    for _net, _cl in rcf_conns.conns(f"{D}/top.rcf").items():
        for _k, _c in enumerate(_cl):
            _n = [tuple(q) for q in _c["nodes"]]; ALLC.append((f"{_net}#{_k}", _n))
            if len(_n) >= 3 and _n[0][0] == "LE_BUFFER" and _n[-1][0] == "LOCAL_INTERCONNECT" and region(_n[-1]) \
               and all(q[0] in TYPES for q in _n[1:-1]):
                if any(nm.split("#")[0] == _net and nd[-1] == _n[-1] for nm, nd in nets): continue   # same LI line: one route (qforce_conns aliases)
                nets.append((f"{_net}#{_k}", _n))
used = set()
for a, b in edges(f"{D}/top.rcf"): used |= {a, b}
taken = set(used)
rb = Rbf.load(f"{D}/top.rbf"); keep = collections.Counter()
for n in used:
    r = region(n)
    if r: keep.update(set(r[0]))
plan = []
if os.environ.get("TRACE"):                              # 6z4: for the listed nets, why is Quartus's own path not offered?
    for _nm, _p in nets:
        if _nm not in os.environ["TRACE"].split(";"): continue
        for _u, _v in zip(_p, _p[1:]):
            _src = {q[0]: q for q in sources(_v)}
            _why = "ok" if _u in _src else ("BAN" if (_u, _v) in BAN else "POSKEY" if POSK and _key(_u, _v) not in POSK else
                   "no code in IDX" if not any((_u[0], _u[1] - _v[1], _u[2] - _v[2], _u[3]) == (st, dx, dy, si) or True for st, dx, dy, si, c, m in []) else "?")
            if _u not in _src:
                _idx = [e for l, lv in enumerate(P.LEVELS[_v[0]]) for e in IDX.get((_v[0], _v[3], l, lv(_v)), ()) if e[0] == _u[0] and (e[1], e[2], e[3]) == (_u[1] - _v[1], _u[2] - _v[2], _u[3])]
                _why = "BAN" if (_u, _v) in BAN else "POSKEY" if POSK and _key(_u, _v) not in POSK else ("IDX has it (half-B/B27 or ok_node/seen)" if _idx else "no table code (IDX)")
            print("TRACE", _nm, _u, "->", _v, _why)
ONLY = os.environ.get("HOPS")                    # reroute only these hops (comma list of register numbers), the others keep the Quartus route
_FIRST = os.environ.get("FIRST", "").split(",")   # 6y: route these hops first (they claim wires before the others)
for name, path in sorted(nets, key=lambda q: (q[0][2:-1] not in _FIRST, int((re.search(r"\d+", q[0]) or ["0"])[0]))):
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
    for a, n in zip(path, path[1:]):                    # 6z4: a freed R24 whose old code used half B: clear its predicted half-B bits
        if n[0] != "R24": continue
        pl = P.place(P.canon(n))
        if not pl or pl[0] not in CB or pl[1] not in RW: continue
        base = LIN(*RW[pl[1]]); ab = lambda f, db: (CB[pl[0]] + f,) + INV[base + db]
        on = lambda q: rb.d[F0 + FLEN * q[0] + q[1]] >> q[2] & 1
        if on(ab(-22, 30)) and on(ab(-21, 30)):
            bb = B27.get((a[0], a[3], a[1] - n[1], a[2] - n[2], n[2] % 4))
            if bb: clr |= {ab(f, db) for f, db in bb}
    for k, (u, d, c) in enumerate(chain):
        clr |= set(region(d)[0])
        if ZHOP is not None and name == f"r[{ZHOP}]" and (d[0] == ZTYPE and all(q[1][0] != ZTYPE for q in chain[:k]) if ZTYPE else k == 0): continue
        setb |= set(codebits(d, c))
if ALLC:                                            # 6z: never clear the multiplexer of a wire a kept connection still uses
    _planned = {nm for nm, _, _ in plan}
    _pli = {(nm.split("#")[0], p[-1]) for nm, p, _ in plan}
    _keptn = {q for nm, nd in ALLC if nm not in _planned and not (nd and (nm.split("#")[0], nd[-1]) in _pli) for q in nd}
    for n in _keptn:
        r = region(n)
        if r: clr -= set(r[0])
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
