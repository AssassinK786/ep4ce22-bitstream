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
# 6t part 4: entries that could not be built before; moved = tested at another row of the same phase (line 5 / output cell busy at row 32)
for i, r in ((53, 28), (68, 28), (76, 28), (83, 28), (84, 27), (85, 28), (92, 27), (99, 25), (103, 27), (107, 28), (108, 28), (143, 28),
             (187, 28), (202, 27), (204, 29), (242, 30)):
    mv = "" if r in D[38][i]["rows"] else f"; tested at row {r}, measured at row {D[38][i]['rows'][0]}"
    rec(f"n38_{i}R{r}", 38, i, txt=mv); rec(f"n38_{i}Z{r}", 38, i, "board_z")
# 111 and 113 hold no bits; their real codes are row-specific entries. Lower rows, forced_iso codes (fz6l.py, var6l.py cvi):
for i, r in ((111, 21), (111, 19), (113, 23), (113, 21), (113, 19)):
    n = f"cv38_{i}R{r}f"
    if n in res and not res[n][0]: D[38][i].setdefault("rows_fail_6t", []); D[38][i]["rows_fail_6t"] = sorted(set(D[38][i]["rows_fail_6t"] + [r]))
    if n not in res or not res[n][0] or any(e["chain"] == D[38][i]["chain"] and e.get("row") == r for e in D[38]): continue
    bits = next(json.loads(l.split(" ", 1)[1]) for l in open("work/logs/6t_low_bits.txt") if l.startswith(n + " "))
    D[38].append({"chain": D[38][i]["chain"], "x": 38, "phase": r % 4, "rows": [r], "bits": bits, "validated": False, "row": r,
                  "method": "forced_iso", "src6t": i})
    j = len(D[38]) - 1; rec(n, 38, j); rec(f"cv38_{i}Z{r}f", 38, j, "board_z")
for i in (111, 113):
    q = [j for j, e in enumerate(D[38]) if j != i and e["chain"] == D[38][i]["chain"] and e.get("validated")]
    if "--apply" in sys.argv and any(n.startswith(f"cv38_{i}R") for n in res):
        D[38][i]["superseded"] = "no bits (the code differs per row): use the row-specific entries " + ", ".join(map(str, q))
# 6t part 5: one code for all rows of 111 and 113 (tools/cv38/qfix.py); needs all six tested rows
for i, b in ((111, [[-19, 63], [-17, 62], [-16, -147], [-15, -148]]), (113, [[-18, 67], [-17, 67], [-16, -214], [-15, -214]])):
    rows = (19, 21, 23, 25, 27, 29); ns = [f"cv38_{i}R{r}c" for r in rows]
    if not all(n in res and res[n][0] for n in ns): continue
    e = D[38][i]; rec(ns[-1], 38, i, txt="; same code PASS at rows 19, 21, 23, 25, 27, 29"); rec(f"cv38_{i}Z29c", 38, i, "board_z")
    e["bits"] = b; e["rows_pass"] = list(rows); e["rows_fail_before6t"] = e.pop("rows_fail", []) ; e.pop("superseded", None); e.pop("rows_fail_6t", None)
    e["note6t"] = "6t: one code for all rows; forced_iso's row-relative positions were off by one across the gap between rows 20 and 21"
    for j, q in enumerate(D[38]):
        if j != i and q["chain"] == e["chain"]: q["validated"] = False; q["superseded_by"] = i; print(38, j, "superseded by", i)
# 6t part 6: entries never board-tested before (designs cv38_<idx>T<row>); 115 and 117 lacked the two C4 driver bits, lost in the gap
for n in sorted(res):
    m = re.match(r"cv38_(\d+)T(\d+)$", n)
    if m and int(m[1]) not in (31, 115, 117): rec(n, 38, int(m[1]))
for i, b, rows, z in ((115, [[13, 4], [14, 5], [19, 212], [22, 213]], (23, 25, 29, 31), 29), (117, [[-18, 62], [-17, 62], [-16, -217], [-15, -218]], (22, 26), 26)):
    ns = [f"cv38_{i}{'Q' if i == 115 else 'P'}{r}" for r in rows]
    if not all(n in res and res[n][0] for n in ns): continue
    rec(ns[-1], 38, i, bits=b, txt="; same code PASS at rows " + ", ".join(map(str, rows))); rec(f"cv38_{i}Z{z}", 38, i, "board_z")
    D[38][i]["rows_pass"] = list(rows)
    D[38][i]["note6t"] = "6t: the two C4 driver bits were missing: their row-relative positions differ by one across the gap between rows 20 and 21, so the common bits of rows on both sides lost them"
if res.get("cv38_31U27", (0,))[0]:
    rec("cv38_31U27", 38, 31); rec("cv38_31UZ27", 38, 31, "board_z"); D[38][31]["off"] = [[20, -54]]
    D[38][31]["note6t"] = "6t: FAIL before, because an unused pin's route in the pin table set (20,-54), another select bit between this code's (19,-54) and (22,-54); \"off\" keeps it 0, as Quartus does. Row 31: no fair test, Quartus's own bitstream of that placement FAILs too"
if "--apply" in sys.argv:
    for c, d in D.items():          # keep each file's own layout, write only what changed
        p = f"fuzz/col_vert_{c}.json"; old = open(p).read()
        if json.loads(old) == d: continue
        for kw in ({"indent": 1}, {"indent": 0}, {"indent": 2}, {}, {"separators": (",", ":")}):
            if json.dumps(json.loads(old), **kw) == old.rstrip("\n"): break
        else: sys.exit(f"{p}: unknown layout, not written")
        open(p, "w").write(json.dumps(d, **kw) + ("\n" if old.endswith("\n") else ""))
    print("applied")
