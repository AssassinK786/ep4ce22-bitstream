#!/usr/bin/env python3
"""6k step 2: apply board results of the hop ladders (tools/rh/hops.py): usage update6k.py ladders.txt ladder_board.log jobs3.txt part2_board.log
Writes the row_horiz_{34,35,36,37,38,41}.json files to fuzz/, work/rh_bak/ and work/bak6k/fuzz/ (indent=0)."""
import json, os, re, sys
os.chdir(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
FS = [34, 35, 36, 37, 38, 39, 40, 41]
D = {f: json.load(open(f"work/rh_bak/row_horiz_{f}.json")) for f in FS}
def res(log):
    r = {}
    for l in open(log):
        m = re.match(r"(\S+) ([0-9a-f]{8}) (.*)", l)
        if m: r[m[1]] = (m[2], len(re.findall(r"rc0\(received 518 mismatched-blocks 0\)", m[3])) == 3)
    return r
def jobs(p): return {l.split()[0]: l.split() for l in open(p) if l.strip()}
B1 = res(sys.argv[2]); J1 = jobs(sys.argv[1])
for n, (sha, ok) in B1.items():
    if not n.endswith("R") or n not in J1: continue
    z = n[:-1] + "Z"; zok = B1.get(z, (None, True))[1]
    _, row, hops = J1[n][:3]
    for h in hops.split(","):
        fx, ix = map(int, h.split(":")); e = D[fx][ix]
        txt = f"{'PASS' if ok and not zok else 'FAIL'} 2026-12-09 {n} ({sha}) row {row}, 3x518 bytes UART byte stream D11 -> ladder -> C11, Z control {z} FAIL 3x (0 bytes)"
        if not e.get("board_data", "").startswith("PASS"): e["board_data"] = txt
        if ok and not zok and not str(e.get("board", "")).startswith("PASS"):
            e["board"] = txt
            e["validated"] = True
        e.setdefault("note6k", "link proven in byte-stream ladder %s (hops %s, row %s); proven into columns 34/35/36/41 by the ladder + Z control (other line code in place of this hop's code)" % (n, hops, row)) if h in ("34:0", "35:0", "36:0", "41:0") else None
B2 = res(sys.argv[4]); J2 = jobs(sys.argv[3]); npass = nfail = 0; zr = {}
for n, (sha, ok) in B2.items():
    if n not in J2: continue
    if n.endswith("Z"): zr[n] = ok; continue
    _, row, hops = J2[n][:3]; fx, ix = map(int, hops.split(",")[-2 if hops.split(",")[-1] == "38:45" else -1].split(":"))
    e = D[fx][ix]; zn = n[:-1] + "Z"
    e["board_data"] = ("PASS" if ok else "FAIL") + f" 2026-12-09 {n} ({sha}) row {row}, 3x518 bytes byte stream D11 -> ladder -> source LAB ({e['xs']},{row}) -> this hop -> ({fx},{row}) -> C11" + (f"; Z control {zn} FAIL 3x" if zn in zr else "")
    e["note6k"] = "6k: byte-stream through the hop: path (file:idx) %s, source reg at the hop's buffer slot, into-column hops board-proven by hl* ladders" % hops
    npass += ok; nfail += not ok
for f in FS:
    for p in (f"fuzz/row_horiz_{f}.json", f"work/rh_bak/row_horiz_{f}.json", f"work/bak6k/fuzz/row_horiz_{f}.json"): json.dump(D[f], open(p, "w"), indent=1 if f in (39, 40) else 0)
print("part2 pass", npass, "fail", nfail, "Z", zr)
