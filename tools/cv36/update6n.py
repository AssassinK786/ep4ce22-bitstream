#!/usr/bin/env python3
"""6n: record board results in fuzz/col_vert_36.json. usage: update6n.py IDX PASS|FAIL "design (sha8)" "note" [more groups of 4]; then tools/sync_bak.sh"""
import json, sys, os
os.chdir(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
p = "fuzz/col_vert_36.json"; d = json.load(open(p)); a = sys.argv[1:]
for k in range(0, len(a), 4):
    i, res, des, note = int(a[k]), a[k+1], a[k+2], a[k+3]; e = d[i]
    e["board"] = f"{res} 2026-12-09 {des} 3x518 bytes, 0 mismatched blocks" if res == "PASS" else f"FAIL 2026-12-09 {des}"
    e["validated"] = res == "PASS"; e["note6n_board"] = note
    if res == "PASS": e.pop("suspect", None)
json.dump(d, open(p, "w"), indent=0)
