#!/usr/bin/env python3
"""D29 global-clock model for PIN_R8 (fit from work/d29/ck_* probes, 6z7).
Clock path R8 -> CLKCTRL_G<g> (g in 15, 18: the only two R8 can reach) -> quadrant spine -> row clock -> LAB.
 - CLKCTRL select: CRAM (1212,2,7) (1216,2,7) = 1 for G15, (1252,2,7) (1256,2,7) = 1 for G18 (the other pair 0) [+ pin chain, fuzz/clock.json "chain", not G-dependent]
 - quadrant enable: spine column S = 15 (LAB x <= 25) or 37 (x >= 27), frame CB[S]+16, line RW[8] (LAB y <= 16) or RW[24] (y >= 17), db 6 (G18) / 23 (G15)
 - row enable (row with a clocked LAB): idle bit at select+8 -> 0, select+7 -> 1 (G-independent), plus the G select; frame CB[S]+17 for x <= S, CB[S]+18 for x > S; line RW[y] + 56 (G18) / 61 (G15); left spine frame 17: +45 / +50
entries(g, labs) -> [("cram", frame, byte, bit, value)]: used quadrant/row bits 1, the other global's bits there 0; other positions keep the device default
(unused quadrants hold an idle pattern: frame +16 db 6/51/63 at rows 8, 9, 24, 25 = the 6z6 'triple')."""
import os, sys, json
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + "/tools")
from wire_harvest import LIN
G = json.load(open(R + "/fuzz/lab_grid.json")); CB = {int(k): v for k, v in G["col"].items()}; RW = {int(k): tuple(v) for k, v in G["row"].items()}
INV = {LIN(b, l): (b, l) for b in range(0, 296) for l in range(8)}
CTRL = [(1212, 2, 7), (1216, 2, 7), (1252, 2, 7), (1256, 2, 7)]
# R8 used as the clock input (any LAB, either global; 38/38 probes): these idle bits go to 0, periphery bytes 325/326 = 0, 329 = 68.
# (594/595 are the periphery CRC word of that block: Rbf.fix_crcs recomputes them; (1858,280,0) also carries a route in 2 probes.)
R8_PIN = [("cram", 1083, 158, 0, 0), ("cram", 1086, 171, 0, 0), ("cram", 1858, 280, 0, 0), ("cram", 1871, 281, 0, 0),
          ("cram", 1873, 281, 0, 0), ("cram", 1877, 176, 0, 0), ("cram", 1880, 176, 0, 0),
          ("periph", 325, 0), ("periph", 326, 0), ("periph", 329, 68)]
def side(x): return 15 if x <= 26 else 37
def quad(x, y, g): S = side(x); return (CB[S] + 16, LIN(*RW[8 if y <= 16 else 24]) + (6 if g == 18 else 23))
def row(x, y, g):
    S = side(x); fo = 17 if x <= S else 18
    off = (45 if g == 18 else 50) if (S == 15 and fo == 17) else (56 if g == 18 else 61)
    return (CB[S] + fo, LIN(*RW[y]) + off)
def pos(f, L): b, l = INV[L]; return (f, b, l)
# LAB clock line i -> (G18 select, enable, idle) offsets from the I5 G18 select: I5 = (0, +7, +8) from the 38 probes (Quartus uses I5);
# I3 = (-14, -21, -13) from the board-proven echo4 tree (fuzz/clock_tree_echo4_gap.json, LABs (37,32) (38,32) on I3). Other lines: not measured.
LINE = {5: (0, 7, 8), 3: (-14, -21, -13)}
LINES = {}
def entries(g, labs, all_rows=True, lines=None):
    global LINES
    LINES = dict(lines or {})
    out = [("cram",) + c + (int((g == 15) == (c[0] < 1250)),) for c in CTRL]
    used_q = {quad(x, y, g) for x, y in labs}; used_r = {row(x, y, g) for x, y in labs}
    o = 33 - g                                                # the other global R8 can reach: its bits at the same quadrant/row are 0
    for x, y in labs: out += [("cram",) + pos(*quad(x, y, o)) + (0,), ("cram",) + pos(*row(x, y, o)) + (0,)]
    for p in used_q | used_r: out.append(("cram",) + pos(*p) + (1,))
    for x, y in labs:                                         # row in use: idle bit +8 (rel. to the G18 select) -> 0, +7 -> 1 (any global)
        if LINES.get((x, y), 5) != 5: continue                # (handled by the line table below)
        f, L = row(x, y, 18); out += [("cram",) + pos(f, L + 7) + (1,), ("cram",) + pos(f, L + 8) + (0,)]
    for (x, y), ln in LINES.items():                          # 6z8: LAB clock line other than I5 (pnr PNR_CLKLINE): its own row triple
        if (x, y) not in labs or ln == 5: continue
        f, L = row(x, y, 18); sel, en, idle = LINE[ln]
        drop = [pos(*row(x, y, g_)) for g_ in (15, 18)] + [pos(f, L + 7), pos(f, L + 8)]
        out = [e for e in out if e[1:4] not in drop]
        out += [("cram",) + pos(f, L + 8) + (1,), ("cram",) + pos(f, L) + (0,), ("cram",) + pos(f, L + 7) + (0,),
                ("cram",) + pos(f, L + sel) + (1,), ("cram",) + pos(f, L + en) + (1,), ("cram",) + pos(f, L + idle) + (0,)]
    return list({e[:4]: e for e in out}.values())
if __name__ == "__main__":       # check: clockmodel.py -> every probe vs the model
    import glob; sys.path.insert(0, R + "/tools"); from rbf import Rbf
    tot = bad = 0
    for d in sorted(glob.glob(R + "/work/d29/ck_*_g1[58]")):
        if not os.path.exists(d + "/top.rbf"): continue
        _, x, y, g = os.path.basename(d).split("_"); x, y, g = int(x), int(y), int(g[1:])
        rb = Rbf.load(d + "/top.rbf"); m = [e for e in entries(g, {(x, y)}) if rb.get_bit(*e[1:4]) != e[4]]
        tot += 1; bad += bool(m)
        if m: print(os.path.basename(d), "mismatch", m[:6])
    print(f"probes {tot}, mismatching {bad}")
