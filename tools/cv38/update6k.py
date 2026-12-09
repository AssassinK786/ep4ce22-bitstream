#!/usr/bin/env python3
"""6k step 1: record per-row retest results on the 19 col_vert_38 FAIL entries (rows_pass / rows_fail / status / hypothesis).
Writes fuzz/, work/cv38_bak/ and work/bak6k/fuzz/ col_vert_38.json (indent=0)."""
import json, os
os.chdir(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
P = ["work/cv38_bak/col_vert_38.json", "fuzz/col_vert_38.json", "work/bak6k/fuzz/col_vert_38.json"]
d = json.load(open(P[0]))
single = "single measured row: no other row to retest"
R = {17: ([], [31], "FAIL at 31; row 27 not buildable (source slot N0 at row 29 collides with the I1 up-link register of the return path; simcheck 10007 mismatches), not board-tested"),
     25: ([27], [31], "PARTIAL"), 56: ([27], [31], "PARTIAL"),
     111: ([], [29, 27], "FAIL at both measured rows testable in 24..33 (29, 27)"),
     113: ([], [29, 27, 25], "FAIL at 29, 27, 25 (rows 15..29 measured; 23 and below are outside the tested 24..33 window); empty core (0 bits): Z control = R rbf (same sha aa1e6914), so nothing can differ from the negative control: the core bits are simply missing")}
ROW = {80: 28, 87: 29, 91: 29, 97: 28, 181: 31, 188: 31, 198: 31, 207: 29, 211: 31, 216: 32, 228: 31, 229: 29, 234: 31, 236: 31}
HYP = {207: "bit decode: sibling 186 (same C4 16 / LI 8 / phase 1, source slot 12 vs 14) has (19,-118),(21,-117); this entry has (19,-117),(21,-117): the (19,.) bit looks off by one (probably (19,-118) belongs; compare 6k note)",
       234: "bit decode: sibling 218 (same C4 9 / LI 10 / phase 3, source slot 24 vs 22) has (19,125),(21,124); this entry has (19,124),(21,124): (19,.) bit looks off by one (probably (19,125))",
       80: "bit decode: sibling 142 (same C4 10 / LI 7 / phase 0, row 28) has (19,128),(21,128) and no (19,-282),(22,-282),(0,-360) extras; this entry has (19,129)+(19,-282),(22,-282),(0,-360),(13,-368): extra bits from a different run, (19,129) probably off by one (128)",
       216: "bit decode: sibling 89 (same C4 10 / LI 11 / phase 0, source slot 27 vs 25) has (19,199),(21,198); this entry has (19,198),(21,198): (19,.) bit looks off by one (probably (19,199))"}
for i, (rp, rf, st) in R.items():
    e = d[i]; e["rows_pass"] = rp; e["rows_fail"] = rf
    e["status6k"] = "PARTIAL" if rp and rf else "FAIL: " + st
    if i in (25, 56): e["status6k"] = "PARTIAL: PASS at row 27, FAIL at row 31 (code good at only one of the two measured rows)"
    if i == 113: e["note6k"] = st
for i, r in ROW.items():
    e = d[i]; e["rows_pass"] = []; e["rows_fail"] = [r]; e["status6k"] = "FAIL: " + single
    if i in HYP: e["hypothesis6k"] = HYP[i]
for i in R:
    if i in (17, 111): d[i]["note6k"] = R[i][2]
json.dump(d, open(P[0], "w"), indent=0)
for p in P[1:]: os.makedirs(os.path.dirname(p), exist_ok=True); json.dump(d, open(p, "w"), indent=0)
