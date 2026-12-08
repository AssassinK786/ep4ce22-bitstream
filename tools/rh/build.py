#!/usr/bin/env python3
"""6i: board test of one row_horiz entry (file 37 or 38) with a LOCAL toggling source (the source columns 34/36/41
have no board-proven path from D11, so the source is s <= ~s in (xs,ROW) at the entry's buffer slot).
usage: tools/rh/build.py NAME FILE(37|38) IDX R|Z ROW   (ROW = dest row, in the entry's rows; the hop has dy = 0)
 s (xs,ROW) slot k <= ~s -> [hop under test] -> c (x,ROW) -> rp <= c; xr <= c ^ rp (= 1 while s toggles every clock)
 x = 38: xr at (38,ROW) N0 ; x = 37: xr at (37,ROW) N12 -> proven 37->38 I12 (row_horiz_38 entry 45) -> d (38,ROW) N0
 -> proven I1 up links (regs N0, rows ROW+1..31) -> t = C11 pin reg (38,32) N2:  t <= p | ~last  (p = D11 pin reg).
 Hop works: t mirrors D11 (UART echo of the host test); hop broken (Z control): t stays 1, 0 bytes.
The entry is temporarily validated (all same-triple entries of other files/entries masked), fuzz restored from work/rh_bak."""
import json, sys, os, subprocess, shutil
R0 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); os.chdir(R0)
os.makedirs("work/pnr", exist_ok=True)
name, fx, idx, var, row = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], int(sys.argv[5])
BKD = "work/rh_bak"; os.makedirs(BKD, exist_ok=True)       # pristine copies, restored after every build
FILES = [f"row_horiz_{c}.json" for c in (36, 37, 38, 39, 40)] + [f"col_vert_{c}.json" for c in (37, 38, 39)]
for f_ in FILES:
    if not os.path.exists(f"{BKD}/{f_}"): shutil.copy("fuzz/" + f_, f"{BKD}/{f_}")
D = {f_: json.load(open(f"{BKD}/{f_}")) for f_ in FILES}
d = D[f"row_horiz_{fx}.json"]; e = d[idx]
xs, x = e["xs"], e["x"]; assert x == fx
buf = e["chain"][0][3]; k = buf if buf % 2 == 0 else buf - 1
assert all(h[2] == 0 for h in e["chain"]) and e["chain"][0][1] == xs - x
assert row in e["rows"], (row, e["rows"])
trip = [h[3] for h in e["chain"]]
e["validated"] = True; e.pop("suspect", None)
if var == "Z": e["bits"] = []
# mask every other entry with the same triple in all files (other phases / columns)
for f_, lst in D.items():
    for qi, q in enumerate(lst):
        if f_ == f"row_horiz_{fx}.json" and qi == idx: continue
        if [h[3] for h in q["chain"]] == trip: q["validated"] = False
ret = D["row_horiz_38.json"][45]; assert ret["xs"] == 37 and [h[3] for h in ret["chain"]] == [12, 20] and ret.get("board")
ret["validated"] = True
regs, pl, lines, labs = [], [], [], []
def lab(xy):
    if xy not in labs: labs.append(xy)
def reg(n, xy, slot, expr):
    regs.append(n); lines.append(f"{n} <= {expr};")
    if slot is not None: pl.append(f"{n} {xy[0]},{xy[1]},{slot}")
    lab(xy)
lab((38, 32))
reg("p", (38, 32), None, "rx")
reg("s", (xs, row), k, "~s")
reg("c", (x, row), None, "s"); reg("rp", (x, row), None, "c")
reg("xr", (x, row), 12 if x == 37 else 0, "c ^ rp"); last = "xr"
if x == 37: reg("d", (38, row), 0, "xr"); last = "d"
for y in range(row + 1, 32): reg(f"u{y}", (38, y), 0, last); last = f"u{y}"
reg("t", (38, 32), None, f"p | ~{last}")
v = f"work/pnr/{name}.v"
open(v, "w").write("// 6i row_horiz test: %s idx %d (%s) dest (%d,%d), source (%d,%d) buf %d\nmodule top(input clk, input rx, output tx);\n  reg %s;\n  always @(posedge clk) begin %s end\n  assign tx = t;\nendmodule\n" % (
    "row_horiz_%d" % fx, idx, var, x, row, xs, row, buf, ", ".join(r + " = 0" for r in regs), " ".join(lines)))
open(f"work/pnr/{name}.place", "w").write("\n".join(pl) + "\n")
labarg = ":".join(f"{a},{b}" for a, b in labs)
print("LABS", labarg, flush=True)
if os.environ.get("DRY"): sys.exit()
for f_, lst in D.items(): json.dump(lst, open("fuzz/" + f_, "w"), indent=1)
try:
    only = f"{xs},{x}," + ",".join(map(str, trip)) + ";37,38,12,20"
    env = dict(os.environ, J="1", PNR_COLV_ONLY="-1", PNR_HORIZ_ONLY=only)
    r = subprocess.run(["nice", "-n", "19", "python3", "tools/pnr/auto.py", v, name, "--labs", labarg,
        "--pins", "tools/rh/hop.pins", "--bundle", "gpioin2", "--place", f"work/pnr/{name}.place", "--validated"],
        env=env, capture_output=True, text=True)
    print(r.stdout[-3000:], r.stderr[-1500:])
finally:
    for f_ in FILES: shutil.copy(f"{BKD}/{f_}", "fuzz/" + f_)
