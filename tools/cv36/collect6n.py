#!/usr/bin/env python3
"""6n: apply board.sh logs (lines 'cv36_<idx><R|Z><row> sha8 rcN(...) x3') to fuzz/col_vert_36.json (only after all builders are idle; then tools/sync_bak.sh).
usage: collect6n.py LOG... ; R PASS = 3 runs rc0 with 0 mismatched blocks; Z FAIL = 3 runs rc1 (0 bytes). Entries 0-3 are done by update6n.py."""
import re, sys, json, os, collections
os.chdir(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
p = "fuzz/col_vert_36.json"; d = json.load(open(p)); res = {}; z = collections.defaultdict(list)
for f in sys.argv[1:]:
    for l in open(f):
        m = re.match(r"cv36_(\d+)([RZ])(\d+) (\w{8})\s+(.*)", l)
        if not m: continue
        i, v, row, sha, rest = int(m[1]), m[2], int(m[3]), m[4], m[5]
        ok = len(re.findall(r"rc0\(received 518 mismatched-blocks 0\)", rest)) == 3; bad = len(re.findall(r"rc1\(received 0 ", rest)) == 3
        if v == "R": res[i] = ("PASS" if ok else "FAIL", row, sha)
        else: z[i].append((row, sha, bad))
for i, (r, row, sha) in sorted(res.items()):
    e = d[i]; zz = z.get(i)
    e["board"] = f"{r} 2026-12-09 cv36_{i}R{row} ({sha}) 3x518 bytes, 0 mismatched blocks" if r == "PASS" else f"FAIL 2026-12-09 cv36_{i}R{row} ({sha})"
    e["validated"] = r == "PASS"; e.pop("suspect", None)
    e["note6n_board"] = f"6n: single-row cleaned natiso code of dest row {row} (source row {row + e['chain'][0][2]}), byte-stream ladder D11 -> 38->37 I15 -> 37->36 I20 -> chain -> 36->37 I17 -> 37->38 I12 -> C11" + \
        (f"; Z control cv36_{i}Z{zz[0][0]} ({zz[0][1]}) {'FAIL 3x (0 bytes)' if zz[0][2] else 'DID NOT FAIL'}" if zz else "")
json.dump(d, open(p, "w"), indent=0)
print({k: sum(1 for v in res.values() if v[0] == k) for k in ("PASS", "FAIL")}, "Z", {i: all(x[2] for x in v) for i, v in z.items()})
