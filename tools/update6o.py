#!/usr/bin/env python3
"""6o: record board results of the 6o designs into the fuzz tables.
usage: tools/update6o.py BOARDLOG... [--apply]   (board6o.sh log lines: NAME SHA8 rcN(received 518 mismatched-blocks 0) x3; default dry run)
Names: cv37_<i>R|Z, cv39_<i>R|Z (tools/cv37|cv39/build.py), ho<file>_<idx>R|Z (tools/rh/hops.py ladders, rows from work/aux/jobs6o_R.txt),
hz39_<idx>R29|Z29 (row-29 retests), cv41_<i>R|Z<row> (tools/cv41/build.py), cv36x_<i>R|Z<row> (column 36 at other rows, no table change)."""
import json, re, sys, os, glob
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
apply = "--apply" in sys.argv
logs = [a for a in sys.argv[1:] if not a.startswith("--")]
rows = {}
for l in open("work/aux/jobs6o_R.txt"):
    if l.startswith("#"): continue
    n, r, h = l.split()[:3]; rows[n] = (int(r), h)
res = {}
for lg in logs:
    for l in open(lg):
        m = re.match(r"(\S+) ([0-9a-f]{8})\s+(rc.*)", l)
        if not m: continue
        n, sha, rest = m.groups()
        if n == "echo4": continue
        ok = len(re.findall(r"rc0\(received 518 mismatched-blocks 0\)", rest)) == 3
        res[n] = (ok, sha)
D = {}
def tab(f):
    if f not in D: D[f] = json.load(open(f"fuzz/{f}.json"))
    return D[f]
DATE = "2026-12-11"
cnt = {"PASS": 0, "FAIL": 0}
zs = {}
for n, (ok, sha) in sorted(res.items()):
    st = "PASS" if ok else "FAIL"; cnt[st] += 1
    m = re.fullmatch(r"cv(35|37|39|41)_(\d+)([RZ])(\d*)", n)
    if m:
        c, i, v, r = m.group(1), int(m.group(2)), m.group(3), m.group(4)
        e = tab(f"col_vert_{c}")[i]
        if v == "Z" and len(e["chain"]) == 2: continue      # direct LE_BUFFER->LI entry: an empty code falls back to li_struct's code, the Z control is identical to R (not a control)
        if v == "Z":
            e["board_z"] = f"{'FAIL' if not ok else 'PASS (!)'} {DATE} {n} ({sha}) 3x, 0 bytes" if not ok else f"PASS {DATE} {n} ({sha})"
            continue
        e["board"] = f"{st} {DATE} {n} ({sha}) 3x518 bytes, 0 mismatched blocks" if ok else f"FAIL {DATE} {n} ({sha})"
        if c in ("37", "39"):
            e["note6o_board"] = "6o: byte-stream path (tools/cv%s/build.py), dest row per design name table in NOTES 6o" % c
        elif c == "35":
            e["note6o_board"] = "6o: column-35 byte-stream ladder D11 -> 38->37 -> 37->36 -> 36->35 -> b(35,S) -> chain -> c(35,ROW) -> 35->36 -> 36->37 -> 37->38 -> I1 up links -> C11 (tools/cv35/build.py)"
        else:
            e["note6o_board"] = "6o: column-41 byte-stream ladder D11 -> 38->39 -> 39->40 -> 40->41 -> b(41,S) -> chain -> c(41,ROW) -> 41->40 -> 40->39 -> 39->38 -> I1 up links -> C11"
        e["validated"] = ok if c in ("35", "41") else e.get("validated", True)
        continue
    m = re.fullmatch(r"ho(\d+)_(\d+)([RZ])", n)
    if m:
        f, i, v = m.group(1), int(m.group(2)), m.group(3)
        r, h = rows[f"ho{f}_{i}R"]
        e = tab(f"row_horiz_{f}")[i]
        if v == "Z": e["board_z"] = f"{'FAIL' if not ok else 'PASS (!)'} {DATE} {n} ({sha}) row {r}"; continue
        e["board"] = f"{st} {DATE} {n} ({sha}) row {r}, 3x518 bytes byte stream D11 -> ladder {h} -> C11" if ok else f"FAIL {DATE} {n} ({sha}) row {r}"
        if ok: e["validated"] = True; e.pop("suspect", None)
        if not ok: e["validated"] = False; e["suspect"] = "6o: board FAIL (byte-stream ladder, 3x 0 bytes)"
        e["board_data"] = e["board"]; e["note6o"] = "6o: byte-stream ladder through the hop (proven into/return hops, tools/rh/jobs6o.py)"
        continue
    m = re.fullmatch(r"hz39_(\d+)([RZ])29", n)
    if m:
        i, v = int(m.group(1)), m.group(2); e = tab("row_horiz_39")[i]
        if v == "Z": e["board_z6o"] = f"{'FAIL' if not ok else 'PASS (!)'} {DATE} {n} ({sha})"; continue
        e["board_row29_6o"] = f"{st} {DATE} {n} ({sha}) row 29, 3x518 bytes byte stream D11 -> 39:8,40:1 -> this hop -> 38:36 -> C11"
        e["note6o"] = "6o: row-29 retest (the unexplained (-16,60)(-13,60) pair of the row-29 natiso run is not needed)"
        continue
for f, d in D.items():
    print(f, "changed")
    if apply:
        l2 = open(f"fuzz/{f}.json").read().split("\n")[1]          # keep the table's own indent style (0 or 1)
        json.dump(d, open(f"fuzz/{f}.json", "w"), indent=1 if l2.startswith(" ") else 0)
print(cnt)
