#!/usr/bin/env python3
"""6o: column-41 vertical chain board test (byte-stream path) at any dest row 29..32 (the rows of the proven hops).
usage: tools/cv41/build.py NAME IDX R|Z ROW [COLUMN=41]   (entry IDX of fuzz/col_vert_<COLUMN>.json; dest c = (41,ROW); source b = (41,ROW+dy))
D11 pin -> proven I30 down links (38,y) -> a (38,S) -> hop 38->39 (row_horiz_39:8) -> (39,S) -> hop 39->40 (row_horiz_40:1) -> (40,S) -> hop 40->41
(row_horiz_41:0) -> b (41,S) at the chain's buffer slot -> chain under test -> c (41,ROW) -> hop 41->40 (row_horiz_40:14) -> (40,ROW) -> hop 40->39
(row_horiz_39:6) -> (39,ROW) -> hop 39->38 (row_horiz_38:36) -> d (38,ROW) -> proven I1 up links -> t C11 pin reg. Every register sits at the buffer slot
of the hop it feeds. Z control = chain code removed. Entry temporarily validated; same-triple entries of other columns and the other row_horiz entries of
the hops masked; pristine copies work/cv36_bak restored after the build (also on SIGTERM).
"""
import json, sys, os, subprocess, shutil, glob, signal
signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))
R0 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); os.chdir(R0)
os.makedirs("work/pnr", exist_ok=True)
name, idx, var, row = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4])
CF = f"col_vert_{sys.argv[5] if len(sys.argv) > 5 else 41}.json"
BKD = "work/cv36_bak"; os.makedirs(BKD, exist_ok=True)
FILES = [os.path.basename(f) for f in sorted(glob.glob("fuzz/row_horiz_*.json") + glob.glob("fuzz/col_vert_*.json"))]
for f_ in FILES:
    if not os.path.exists(f"{BKD}/{f_}"): shutil.copy("fuzz/" + f_, f"{BKD}/{f_}")
D = {f_: json.load(open(f"{BKD}/{f_}")) for f_ in FILES}
e = D[CF][idx]
dy = e["chain"][0][2]; buf = e["chain"][0][3]; k = buf if buf % 2 == 0 else buf - 1
S = row + dy
assert 29 <= row <= 32 and 29 <= S <= 32, (row, S)
assert e["phase"] is None or row % 4 == e["phase"], (row, e["phase"])
assert row in e["rows"] or os.environ.get("CV_ANYROW"), (row, e["rows"])
e["validated"] = True; e.pop("suspect", None)
if os.environ.get("CV_BITS"): e["bits"] = json.loads(os.environ["CV_BITS"])
if var == "Z": e["bits"] = []
FWD = [("39", 8), ("40", 1), ("41", 0)]; RET = [("40", 14), ("39", 6), ("38", 36)]
HOPS = [(f, i, S) for f, i in FWD] + [(f, i, row) for f, i in RET]
only = []
for fx, ix, r_ in HOPS:
    h = D[f"row_horiz_{fx}.json"][ix]
    assert r_ in h["rows"], (fx, ix, r_, h["rows"])
    only.append(f"{h['xs']},{h['x']}," + ",".join(str(c[3]) for c in h["chain"]))
    h["validated"] = True; h.pop("suspect", None)
trip = [h[3] for h in e["chain"]]
for f_, lst in D.items():
    for qi, q in enumerate(lst):
        if f_.startswith("col_vert"):
            if not (f_ == CF and qi == idx) and [h[3] for h in q["chain"]] == trip: q["validated"] = False
        elif not any(f_ == f"row_horiz_{fx}.json" and qi == ix for fx, ix, _ in HOPS):
            if any(q["xs"] == h["xs"] and q["x"] == h["x"] and [c[3] for c in q["chain"]] == [c[3] for c in h["chain"]]
                   for h in (D[f"row_horiz_{fx}.json"][ix] for fx, ix, _ in HOPS)): q["validated"] = False
def slot(fx, ix):
    b_ = D[f"row_horiz_{fx}.json"][ix]["chain"][0][3]; return b_ if b_ % 2 == 0 else b_ - 1
regs, pl, lines, labs = [], [], [], []
prev = "rx"
def add(n, x, y, sl):
    global prev
    regs.append(n); lines.append(f"{n} <= {prev};"); prev = n
    if sl is not None: pl.append(f"{n} {x},{y},{sl}")
    if (x, y) not in labs: labs.append((x, y))
labs.append((38, 32))
if S < 32:
    add("p32", 38, 32, 30)
    for y in range(31, S, -1): add(f"p{y}", 38, y, 30)
add("a", 38, S, slot("39", 8)); add("x39", 39, S, slot("40", 1)); add("x40", 40, S, slot("41", 0)); add("b", 41, S, k)
add("c", 41, row, None if os.environ.get("CFREE") else slot("40", 14))
add("y40", 40, row, slot("39", 6)); add("y39", 39, row, slot("38", 36)); add("d", 38, row, 0 if row != 32 else None)
for yy in range(row + 1, 32): add(f"u{yy}", 38, yy, 0)
add("t", 38, 32, None)
v = f"work/pnr/{name}.v"
open(v, "w").write("// 6o column-41 chain test, dest row %d, source row %d, entry %s:%d (%s)\nmodule top(input clk, input rx, output tx);\n  reg %s;\n  always @(posedge clk) begin %s end\n  assign tx = t;\nendmodule\n" % (
    row, S, CF, idx, var, ", ".join(r + " = 0" for r in regs), " ".join(lines)))
open(f"work/pnr/{name}.place", "w").write("\n".join(pl) + "\n")
labarg = ":".join(f"{a},{b}" for a, b in labs)
print("LABS", labarg, "ONLY", ";".join(only), flush=True)
if os.environ.get("DRY"): sys.exit()
for f_, lst in D.items(): json.dump(lst, open("fuzz/" + f_, "w"), indent=1)
try:
    env = dict(os.environ, J="1", PNR_COLV_ONLY=",".join(str(h[3]) for h in e["chain"]), PNR_HORIZ_ONLY=";".join(only))
    r = subprocess.run(["nice", "-n", "19", "python3", "tools/pnr/auto.py", v, name, "--labs", labarg,
        "--pins", "tools/cv37/hop.pins", "--bundle", "gpioin2", "--place", f"work/pnr/{name}.place", "--validated"],
        env=env, capture_output=True, text=True)
    print(r.stdout[-3000:], r.stderr[-1500:])
finally:
    for f_ in FILES: shutil.copy(f"{BKD}/{f_}", "fuzz/" + f_)
