#!/usr/bin/env python3
"""ioroute.py: CRAM bits of an I/O route (node list as in an rcf) from models only.
 - hops into ordinary wires / LAB LOCAL_INTERCONNECT: the chip-wide table (bulk_predict.learn on work/bulk_board/train.txt), finest level,
   codes that never disagreed (as bulk_board.sources); R24 destinations: the 6z5 R24C table.
 - hops into the IO tile (y = 34 LOCAL_INTERCONNECT, BLOCK_INPUT_MUX): work/d29/iotile.json (learned from the iop probes, iotile.py).
code(u, v) -> list of (frame, byte, bit) to set, or None if unknown."""
import os, sys, json, collections
R = os.path.expanduser("~/fpga-projects/cyc4re"); os.chdir(R); sys.path[:0] = [R + "/tools", R + "/tools/cv38"]
_argv = sys.argv; sys.argv = ["x", "work/bulk/m10", "work/bulk_board/chain", "zz"]
import bulk_predict as P
sys.argv = _argv
from bulk_mux import CB, RW
from wire_harvest import LIN
TRAIN = open(os.environ.get("IOROUTE_TRAIN", R + "/work/bulk_board/train.txt")).read().replace(",", " ").split()   # D34-2c: IOROUTE_TRAIN = list file (default unchanged)
P.learn_clip(TRAIN); T = P.learn(TRAIN)
INV = {LIN(b, l): (b, l) for b in range(1, 296) for l in range(8)}
IDX = collections.defaultdict(list); BAD = set()
for k, cnt in T.items():
    c, m = cnt.most_common(1)[0]
    if len(cnt) == 1 and m >= 2 and c: IDX[k[:4]].append((k[4], k[5], k[6], k[7], c))
    else: BAD.add(k)
R24C = {}
for _D, _a, _b, _A, _B in json.load(open(R + "/work/d24/f27_rows2.json")):
    if -22 in _A and -21 in _A:
        _p = [q for q in _B if q not in (-26, -25, -24)]; _f = [q for q in _B if q in (-26, -25, -24)]
        _c = ((-22, 30), (-21, 30), (-27, _p[0]), (_f[0], 30)) if len(_p) == 1 and len(_f) == 1 else None
    else:
        _p = [q for q in _A if q not in (-22, -21, -20)]; _f = [q for q in _A if q in (-22, -21, -20)]
        _c = ((-23, _p[0]), (_f[0], 30)) if len(_p) == 1 and len(_f) == 1 else None
    if _c: R24C.setdefault((_a[0], _a[3], _a[1] - _b[1], _a[2] - _b[2], _b[1], _b[2] % 2), set()).add(_c)
R24C = {k: next(iter(v)) for k, v in R24C.items() if len(v) == 1}
IOT = json.load(open(R + "/work/d29/iotile.json")) if os.path.exists(R + "/work/d29/iotile.json") else {}
def absbits(v, rel):
    p = P.place(P.canon(v)); x, y, fr, b = p
    base = LIN(*RW[y]); out = []
    fmin = min((fr[0] + r[0]) if fr is not None else r[0] for r in rel) if rel else 0
    fmax = max((fr[0] + r[0]) if fr is not None else r[0] for r in rel) if rel else 0   # D34-2l-d: left-side mux (frames < 0) of a bottom-edge R24 (y <= 3) starting in a non-LAB column, counted from the previous column
    cb = CB[x] if x in CB else CB[x + 1] - 35 if fmin >= 12 and x + 1 in CB else CB[x - 1] + 35 if fmax < 0 and x - 1 in CB and v[0] == "R24" and y <= 3 else CB[x]   # D34-2h/2k: right-side mux (frames >= 12) of a wire in a non-LAB column (M9K x=22, x=42), counted from the next column's base
    for r in rel:
        if fr is not None: r = (fr[0] + r[0], b + r[1])
        out.append((cb + r[0],) + INV[base + r[1]])
    return out
def iokey(u, v): return f"{u[0]}|{u[3]}|{u[1]-v[1]}|{u[2]-v[2]}|{v[0]}|{v[3]}|{v[1]%2}"
PC = json.load(open(R + "/work/d29/probecodes.json")) if os.path.exists(R + "/work/d29/probecodes.json") else {}
OVR = json.load(open(R + "/work/d29/hopcodes_t6.json")) if os.path.exists(R + "/work/d29/hopcodes_t6.json") else {}  # per-hop codes split from t6_echo's D1 route (D29e-10); preferred over lumped IO-tile codes
# D34-2h: B13 IO-tile entry of the joint route, learned from the 7 iop probes that use it (all 3 bits on in all 7; (2249,280,0) in no other probe, the other two in 2 and 5)
IOT_D34H = {"('LOCAL_INTERCONNECT', 50, 34, 14)|('BLOCK_INPUT_MUX', 50, 34, 14)": [(2249, 280, 0), (2263, 278, 0), (2266, 279, 0)]}
def code(u, v):
    if f"{tuple(u)}|{tuple(v)}" in IOT_D34H: return list(IOT_D34H[f"{tuple(u)}|{tuple(v)}"])
    if f"{tuple(u)}|{tuple(v)}" in OVR: return [tuple(x) for x in OVR[f"{tuple(u)}|{tuple(v)}"]]
    try: c = _code(u, v)
    except (KeyError, TypeError): c = None
    if not c and f"{tuple(u)}|{tuple(v)}" in PC: c = [tuple(x) for x in PC[f"{tuple(u)}|{tuple(v)}"]]
    return c
LABCTL = json.load(open(R + "/work/d34/labctl.json")) if os.path.exists(R + "/work/d34/labctl.json") else {}   # D34-2l: LAB control muxes (work/d34/labctl.py)
JR24 = json.load(open(R + "/work/d34/jtagr24.json")) if os.path.exists(R + "/work/d34/jtagr24.json") else {}   # D34-2l-b: R24 (9,y,i), y 18..21 (work/d34/jtagr24.py)
EDGEC4 = json.load(open(R + "/work/d34/edgec4.json")) if os.path.exists(R + "/work/d34/edgec4.json") else {}   # D34-2l-e: bottom-edge C4 (row 1, index >= 24) muxes (work/d34/edgec4.py)
def _jr(n):
    """(9,y,i) R24 renumbered inside the JTAG rows -> its mux column X, else None"""
    e = JR24.get(f"{n[2]},{n[3]}") if n[0] == "R24" and n[1] == 9 and 18 <= n[2] <= 21 else None
    return e["X"] if e and not e.get("conflict") else None
def _code(u, v):
    u, v = tuple(u), tuple(v)
    if v[0] == "C4" and v[2] == 1 and v[3] >= 24:             # D34-2l-e: edge-renumbered C4 as a destination, learned per node and source, >= 2 designs
        e = EDGEC4.get(f"{v[1]},{v[2]},{v[3]}|{u[0]},{u[1]-v[1]},{u[2]-v[2]},{u[3]}")
        if e and e["designs"] >= 2: return [(CB[v[1]] + f, b, k) for f, b, k in e["bits"]]
    if _jr(v) is not None:                                   # D34-2l-b: learned per (source type, dx, dy, idx), >= 2 designs
        e = JR24[f"{v[2]},{v[3]}"]["codes"].get(f"{u[0]},{u[1]-v[1]},{u[2]-v[2]},{u[3]}")
        return [(CB[_jr(v)] + f,) + INV[LIN(*RW[v[2]]) + l] for f, l in e[0]] if e else None
    if _jr(u) is not None and _jr(u) - 24 >= 0: u = ("R24", _jr(u) - 24, u[2], 0)   # D34-2l-c: as a source it is the normal R24 starting at X - 24 (7/9 training C16 hops)
    if v[0] in ("LAB_CONTROL_MUX", "BLK_CLK_LIM") or (v[0] == "LOCAL_INTERCONNECT" and u[0] == "BLK_CLK_LIM"):
        e = LABCTL.get(f"{v[0]}|{v[3]}|{u[0]}|{u[3]}|{u[1]-v[1]}|{u[2]-v[2]}")
        if not e or e["designs"] < (2 if v[0] == "LOCAL_INTERCONNECT" and v[3] in (7, 8) else 5): return None   # D34-2o: LIM->LI entries are consistent (see NOTES)
        return [(CB[v[1]] + f,) + INV[LIN(*RW[v[2]]) + l] for f, l in e["bits"]]
    if u[0] == "IO_DATAIN":
        e = IOT.get(iokey(u, v)); return [tuple(x) for x in e["abs"]] if isinstance(e, dict) else None
    if v[0] == "R24" and v[1] == 0 and u[0] in ("R4", "C4"):   # D34-2h: core wire into an R24 at x = 0: its mux code from the chip table first
        for k in P.keys(v, u):                               # finest seen key (canon names), one code only, seen >= 2 times
            if k in T:
                if len(T[k]) == 1 and next(iter(T[k].values())) >= 2:
                    try: return absbits(v, next(iter(T[k])))
                    except (KeyError, TypeError): pass
                break
    if v[1] == 0:                                            # 6z10: left IO column (frames from 0, lines relative to the row)
        e = IOT.get(iokey(u, v)); return [tuple((f,) + INV[LIN(*RW[v[2]]) + d]) for f, d in e] if e is not None else None
    if v[2] == 34 or v[0] == "BLOCK_INPUT_MUX":
        e = IOT.get(iokey(u, v)); return [tuple((CB[v[1]] + f,) + INV[LIN(*RW[33]) + d]) for f, d in e] if e is not None else None
    if v[0] == "R24":
        c = R24C.get((u[0], u[3], u[1] - v[1], u[2] - v[2], v[1], v[2] % 2))
        if c: return absbits(v, c)
        if os.environ.get("IOROUTE_FALLBACK", "1") == "0": return None   # D34-2k: else the chip-table fallback below (half-A codes only)
    for l, lv in enumerate(P.LEVELS[v[0]]):
        for st, dx, dy, si, c in IDX.get((v[0], v[3], l, lv(v)), ()):
            if (st, v[1] + dx, v[2] + dy, si) == u: return absbits(v, c)
    if os.environ.get("IOROUTE_FALLBACK", "1") != "0":   # D34-2k: finest seen chip-table key (canon names, any level), one code seen >= 2 times
        for k in P.keys(v, u):
            if k in T:
                if len(T[k]) == 1 and next(iter(T[k].values())) >= 2:
                    c = next(iter(T[k]))
                    if not any(q[0] == -27 for q in c): return absbits(v, c)
                break
    return None
