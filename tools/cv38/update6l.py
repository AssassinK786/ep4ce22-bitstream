#!/usr/bin/env python3
"""6l: record the row-specific board results in col_vert_38.json (fuzz/ + all builder backup dirs).
Passing entries get "row" (code valid at exactly that dest row; blinky_gen/routing_model/pnr honour the optional field) and the passing bits;
other rows of the same chain are appended as new entries. Original FAIL bits kept as bits_before6l."""
import json, os, sys, glob, copy
os.chdir(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, "tools")
from wire_harvest import LIN
G = json.load(open("fuzz/lab_grid.json")); RW = {int(k): tuple(v) for k, v in G["row"].items()}
TOP = LIN(*RW[max(RW)]); ART = {(19, -2), (21, -1)}
d = json.load(open("work/bak6l/fuzz/col_vert_38.json"))
def raw(i, yd, sn):
    e = d[i]; r = json.load(open(f"work/cvn_38_{yd + e['chain'][0][2]}_{yd}_{sn}/result.json")); assert r["chain"] == e["chain"]
    L0 = LIN(*RW[yd]); return sorted([list(b) for b in map(tuple, r["code"]) if b not in ART and b[1] + L0 >= TOP])
def cvi(i, yd):
    e = d[i]; tag = f"work/cvi_38_{yd}_" + "_".join(f"{h[0][:2]}{h[1]}{h[2]}{h[3]}" for h in e["chain"]).replace("-", "m")
    L0 = LIN(*RW[yd]); return sorted([list(b) for b in map(tuple, json.load(open(tag + "/code.json"))) if b not in ART and b[1] + L0 >= TOP])
PASS = lambda des, sha: f"PASS 2026-12-09 {des} 3x518 bytes, 0 mismatched blocks"
new = []
def setrow(i, row, bits, des, how):
    e = d[i]
    if "bits_before6l" not in e: e["bits_before6l"] = e["bits"]; e["board_6j"] = e.get("board")
    e["bits"] = bits; e["row"] = row; e["rows"] = [row]; e["phase"] = row % 4; e["validated"] = True; e.pop("suspect", None)
    e["board"] = PASS(des, ""); e["note6l"] = f"6l: row-specific code ({how}) at dest row {row}; the 6j code (extra/merged bits) failed"
def addrow(i, row, bits, des, how):
    e = copy.deepcopy(d[i]); e.pop("bits_before6l", None); e.pop("board_6j", None)
    for k in ("rows_pass", "rows_fail", "status6k", "note6k", "hypothesis6k", "note6j", "suspect", "board_phase"): e.pop(k, None)
    e["bits"] = bits; e["row"] = row; e["rows"] = [row]; e["phase"] = row % 4; e["validated"] = True
    e["board"] = PASS(des, ""); e["note6l"] = f"6l: row-specific code ({how}) at dest row {row}"; new.append(e)
def fail(i, rows, txt):
    e = d[i]; e["rows_fail"] = rows; e["rows_pass"] = []; e["status6l"] = "FAIL: " + txt
SN = lambda i: d[i]["chain"][0][3] - d[i]["chain"][0][3] % 2
# --- results (board 3x518, echo4 baseline PASS before/after every batch; work/logs/6l_board*.txt)
setrow(80, 28, [[13, 9], [14, 8], [15, 29], [19, 129], [21, 128]], "cv38_80E28 (c38c5477)", "core of the natiso code, extras dropped")
addrow(80, 32, cvi(80, 32), "cv38_80F32 (3b9a062f)", "Quartus forced_iso 6l")
setrow(97, 28, raw(97, 28, 8), "cv38_97Q28 (2a2e879e)", "natiso code of that row")
for i, sn in ((181, 24), (188, 20), (211, 18)):
    setrow(i, 31, raw(i, 31, sn), f"cv38_{i}Q31", "natiso code of that row"); addrow(i, 27, raw(i, 27, sn), f"cv38_{i}Q27", "natiso code of that row")
setrow(216, 32, raw(216, 32, 24), "cv38_216Q32 (4a85df78)", "natiso code of that row"); addrow(216, 28, raw(216, 28, 24), "cv38_216Q28 (9193a6ae)", "natiso code of that row")
for i, r, sn in ((228, 31, 6), (234, 31, 22), (236, 31, 14)): setrow(i, r, raw(i, r, sn), f"cv38_{i}Q31", "natiso code of that row")
setrow(229, 29, raw(229, 29, 16), "cv38_229Q29 (c2db8b7e)", "natiso code of that row"); addrow(229, 33, raw(229, 33, 16), "cv38_229Q33 (f1b0a9f2)", "natiso code of that row")
for i, sn in ((25, 2), (56, 4)):
    e = d[i]; e["row"] = 27; e["rows"] = [27]; e["phase"] = 3; e["validated"] = True; e.pop("suspect", None)
    e["note6l"] = "6l: the 4-bit core is the row-27 code (PASS cv38_%dR27); row 31 has its own entry" % i
    addrow(i, 31, raw(i, 31, sn), f"cv38_{i}Q31", "natiso code of that row")
e = d[17]; e["row"] = 27; e["rows"] = [27]; e["phase"] = 3; e["validated"] = False; e["note6l"] = "6l: row-27 code (same core as 25/56), not buildable/untested at row 27"
addrow(17, 31, raw(17, 31, 0), "cv38_17Q31 (bc0d8601)", "natiso code of that row")
fail(87, [29], "raw row-29 code and entry code fail, c slots 14/6/20 all fail; chain not forcible at row 25 (Quartus refuses)")
fail(91, [29], "raw row-29 code and entry code fail, c slots 14/6/20 all fail; chain not forcible at row 25")
fail(207, [29, 25], "entry, corrected (19,-118), raw row-29 (c slots 14/6/20) and raw row-25 code all fail")
fail(198, [31, 27], "entry, raw row-31, core-only, +(15,9) at row 31 and raw row-27 code all fail")
d[207]["note6l"] = "6l: (19,-117) is what Quartus emits at rows 25 and 29 (slot 14); the sibling-bit hypothesis is refuted on the board"
d[111]["status6l"] = "FAIL: unchanged"; d[113]["status6l"] = "FAIL: bits empty because forced codes are not reproducible between same-phase rows (no common bit)"
for e in d:
    for k in ("status6k",):
        pass
d += new
for p in ["fuzz/col_vert_38.json", "work/cv38_bak/col_vert_38.json", "work/rh_bak/col_vert_38.json", "work/cv37_bak/col_vert_38.json", "work/bak6l/final/col_vert_38.json"]:
    os.makedirs(os.path.dirname(p), exist_ok=True); json.dump(d, open(p, "w"), indent=0)
print(len(d), "entries,", sum(1 for e in d if e.get("validated")), "validated,", sum(1 for e in d if str(e.get("board", "")).startswith("PASS")), "board PASS")
