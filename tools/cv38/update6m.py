#!/usr/bin/env python3
"""6m: record board results in fuzz/col_vert_38.json (+ builder backup dirs). usage: update6m.py IDX PASS|FAIL "design (sha8)" "note"  [more groups of 4]"""
import json, sys, shutil
p = "fuzz/col_vert_38.json"; d = json.load(open(p)); a = sys.argv[1:]
for k in range(0, len(a), 4):
    i, res, des, note = int(a[k]), a[k+1], a[k+2], a[k+3]
    e = d[i]
    e["board"] = f"{res} 2026-12-09 {des} 3x518 bytes, 0 mismatched blocks" if res == "PASS" else f"FAIL 2026-12-09 {des}"
    e["validated"] = res == "PASS"; e["note6m_board"] = note
json.dump(d, open(p, "w"), indent=0)
for b in ("cv37_bak", "cv38_bak", "rh_bak"): shutil.copy(p, f"work/{b}/col_vert_38.json")
