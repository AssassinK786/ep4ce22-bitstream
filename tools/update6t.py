#!/usr/bin/env python3
"""6t: record board results (retest_guard.sh "VALID NAME SHA rc..." lines) in the fuzz tables. usage: tools/update6t.py LOG... [--apply]
Only results with a passing echo baseline before and after (VALID) are used, and only 3/3 or 0/3."""
import json, re, sys, os
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATE = "2026-12-16"; res = {}
for lg in [a for a in sys.argv[1:] if not a.startswith("--")]:
    for l in open(lg):
        m = re.match(r"VALID (\S+) ([0-9a-f]{8})\s+(rc.*)", l)
        if m:
            n = m[3].count("received 518 mismatched-blocks 0")
            if n in (0, 3): res[m[1]] = (n == 3, m[2])
D = {c: json.load(open(f"fuzz/col_vert_{c}.json")) for c in (34, 35, 36, 37, 38, 41)}
CORE = "6t: only the bits Quartus's board-passing bitstream of the same placement has set; the others were measurement artefacts"
def rec(name, c, i, key="board", bits=None, validate=True, txt=""):
    if name not in res: return
    ok, sha = res[name]; e = D[c][i]
    e[key] = f"{'PASS' if ok else 'FAIL'} {DATE} {name} ({sha}) " + ("3x518 bytes, 0 mismatched blocks" if ok else "0 bytes x3") + txt
    if key == "board" and ok and validate:
        if bits and sorted(e["bits"]) != sorted(bits): e["bits_before6t"] = e["bits"]; e["bits"] = bits; e["note6t"] = CORE
        e["validated"] = True; e.pop("suspect", None)
    print(c, i, key, e[key])
S = [[15, 21], [19, 143], [21, 143]]
rec("cv38_87L29", 38, 87, bits=[[14, 56], [19, -77], [22, -78]]); rec("cv38_91L29", 38, 91, bits=[[14, 56], [19, -78], [21, -78]])
rec("cv38_198L19", 38, 280, bits=S); rec("cv38_198L27", 38, 276, bits=S); rec("cv38_198L31", 38, 277, bits=S)
rec("cv35_31L30", 35, 31); rec("cv35_44L31", 35, 44)
rec("cv38_17Rd27", 38, 17, txt=" (row 27 crossed with the two-row chain 38:196)"); rec("cv38_17Zd27", 38, 17, "board_z")
rec("cv36z_3R33", 36, 3, "board_row33"); rec("dh36_Z33", 36, 3, "board_z_row33")
Z = " Z = no code at all for this hop (PNR_ZSKIP)"
for n, c, i in (("dh34_Z31", 34, 15), ("dh36_Z31", 36, 3), ("dh37_Z31", 37, 24), ("dh41_Z32", 41, 0), ("dh38_Zup", 38, 0), ("dh38_Zdn", 38, 59)): rec(n, c, i, "board_z", txt=Z)
for i in (0, 59): rec("dh38_R29", 38, i, txt=" (every link of this ladder uses the hop)")
rec("cv38_207W29", 38, 207, bits=[[15, 36], [19, -117], [21, -117]], txt="; slot 6 (cv38_207W29s6) and the entry's old 8 bits (cv38_207WE29) pass too")
rec("cv38_207WZ29", 38, 207, "board_z")
if "--apply" in sys.argv:
    for c, d in D.items():          # keep each file's own layout, write only what changed
        p = f"fuzz/col_vert_{c}.json"; old = open(p).read()
        if json.loads(old) == d: continue
        for kw in ({"indent": 1}, {"indent": 0}, {"indent": 2}, {}, {"separators": (",", ":")}):
            if json.dumps(json.loads(old), **kw) == old.rstrip("\n"): break
        else: sys.exit(f"{p}: unknown layout, not written")
        open(p, "w").write(json.dumps(d, **kw) + ("\n" if old.endswith("\n") else ""))
    print("applied")
