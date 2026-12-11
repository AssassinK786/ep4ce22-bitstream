#!/usr/bin/env python3
"""6p: record board results (board6o/board6p.sh log lines) into the fuzz tables. usage: tools/update6p.py LOG... [--apply]
Names: hz39_24R28|Z28 (row_horiz_39:24), ho<f>_<i>Zn|Rn (direct-hop Z controls without li_struct, ZNONE=Z / R), cv36y_<i>R|Z<row> (column 36 at rows 19..24)."""
import json, re, sys, os
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
apply = "--apply" in sys.argv
res = {}
for lg in [a for a in sys.argv[1:] if not a.startswith("--")]:
    for l in open(lg):
        m = re.match(r"(\S+) ([0-9a-f]{8})\s+(rc.*)", l)
        if m and m[1] != "echo4":
            n = m[3].count("received 518 mismatched-blocks 0"); z = m[3].count("received 0 ")
            if n == 3 or z == 3: res[m[1]] = (n == 3, m[2])
D = {}
def tab(f):
    if f not in D: D[f] = json.load(open(f"fuzz/{f}.json"))
    return D[f]
DATE = "2026-12-11"
for n, (ok, sha) in sorted(res.items()):
    st = "PASS" if ok else "FAIL"
    m = re.fullmatch(r"hz39_24([RZ])28", n)
    if m:
        e = tab("row_horiz_39")[24]
        if m[1] == "R": e["board"] = f"PASS {DATE} {n} ({sha}) row 28, 3x518 bytes byte stream D11 -> 37:10,36:0,35:0 -> this hop -> 38:36 -> C11 (36:0/35:0 outside their measured rows)" if ok else f"FAIL {DATE} {n} ({sha})"
        else: e["board_z"] = f"{st} {DATE} {n} ({sha}) row 28 (R4 code removed)"
        continue
    m = re.fullmatch(r"ho(\d+)_(\d+)([ZR])n", n)
    if m:
        e = tab(f"row_horiz_{m[1]}")[int(m[2])]
        if m[3] == "Z": e["board_z"] = f"{st} {DATE} {n} ({sha}) Z = no code at all (PNR_ZSKIP suppresses li_struct; 6p replaces the wrong 6o Z)"
        else: e["board_entry_only6p"] = f"{st} {DATE} {n} ({sha}) entry bits alone, li_struct suppressed"
        continue
    m = re.fullmatch(r"cv(35|34)_(\d+)([RZ])(\d+)", n)
    if m:
        e = tab(f"col_vert_{m[1]}")[int(m[2])]
        if m[3] == "Z": e["board_z"] = f"{st} {DATE} {n} ({sha}) 3x, chain code removed"; continue
        e["board"] = f"{st} {DATE} {n} ({sha}) 3x518 bytes, 0 mismatched blocks" if ok else f"FAIL {DATE} {n} ({sha}) 0 bytes, 2 runs"
        e["note6p_board"] = f"6p: column-{m[1]} byte-stream ladder (tools/cv{m[1]}/build.py), dest row {m[4]}"
        e["validated"] = ok; continue
    m = re.fullmatch(r"cv36y_(\d+)([RZ])(\d+)", n)
    if m:
        e = tab("col_vert_36")[int(m[1])]
        k = "board_other_row6p"
        row = int(m[3]); S = row + e["chain"][0][2]
        if not ok and m[2] == "R" and min(row, S) <= 21: st = "INCONCLUSIVE (ladder fails at rows <= 21: plain 37:10/38:45 ladders ho_lb19/20/21 and ho_lad19..21 FAIL, ho_lad22/23 PASS)"
        e.setdefault(k, []).append(f"{st} {DATE} {n} ({sha}) {'Z control' if m[2]=='Z' else 'row ' + m[3] + ', source row ' + str(S)}")
for f, d in D.items():
    print(f, "changed")
    if apply:
        l2 = open(f"fuzz/{f}.json").read().split("\n")[1]
        json.dump(d, open(f"fuzz/{f}.json", "w"), indent=1 if l2.startswith(" ") else 0)
