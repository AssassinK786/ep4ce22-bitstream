#!/usr/bin/env python3
"""6g: generalized column-39 vertical chain board test at any dest row.
usage: tools/cv39/build.py NAME IDX R|N|Z ROW   (dest row of c = ROW; b at (39,ROW+dy), dy from the entry's LE_BUFFER hop)
Down path (38,32)->(38,S) by proven I30 links (regs at N30), a (38,S) N4 -> 38->39 I4 -> b (39,S) -> chain -> c (39,ROW) N24
-> 39->38 I24 -> d (38,ROW) N0 -> up links I1 (regs N0) -> t C11 pin reg (38,32) N2. Entry temporarily validated, file restored."""
import json, sys, os, subprocess, shutil, signal
signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))      # 6o: SIGTERM must still run the finally (fuzz restore)
R0 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); os.chdir(R0)
os.makedirs("work/pnr", exist_ok=True)
name, idx, var, row = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4])
F = "fuzz/col_vert_39.json"
BKD = "work/cv39_bak"; os.makedirs(BKD, exist_ok=True)       # pristine copies, restored after every build
for f_ in ("col_vert_39.json", "col_vert_38.json", "col_vert_37.json"):
    if not os.path.exists(f"{BKD}/{f_}"): shutil.copy("fuzz/" + f_, f"{BKD}/{f_}")
BK = f"{BKD}/col_vert_39.json"
d = json.load(open(BK)); e = d[idx]
dy = e["chain"][0][2]; buf = e["chain"][0][3]; k = buf if buf % 2 == 0 else buf - 1
S = row + dy
assert (e["phase"] is None or row % 4 == e["phase"]) and row in e["rows"], (row, e["phase"], e["rows"])
e["validated"] = True; e.pop("suspect", None)
if var == "N":
    e["bits"] = [b for b in e["bits"] if b not in ([-16, 10], [-15, 10])]
if var == "Z":
    e["bits"] = []
regs, pl, lines = [], [], []
prev = "rx"; labs = []
def add(n, x, y, slot):
    global prev
    regs.append(n); lines.append(f"{n} <= {prev};"); prev = n
    if slot is not None: pl.append(f"{n} {x},{y},{slot}")
    if (x, y) not in labs: labs.append((x, y))
if S == 32:   add("a", 38, 32, 4)
elif S == 33: add("p32", 38, 32, 0); add("a", 38, 33, 4)
else:
    add("p32", 38, 32, 30)
    for y in range(31, S, -1): add(f"p{y}", 38, y, 30)
    add("a", 38, S, int(os.environ.get("ASLOT", 4)))
add("b", 39, S, k); add("c", 39, row, None if os.environ.get("CFREE") else 24)
add("d", 38, row, 0 if row != 32 else None)
for y in range(row + 1, 32): add(f"u{y}", 38, y, 0)
add("t", 38, 32, None)
labs_s = []
for l in [(38, 32)] + labs:
    if l not in labs_s: labs_s.append(l)
v = f"work/pnr/{name}.v"
open(v, "w").write("// 6g column-39 chain test, dest row %d, entry idx %d (%s)\nmodule top(input clk, input rx, output tx);\n  reg %s = 0;\n  always @(posedge clk) begin %s end\n  assign tx = t;\nendmodule\n" % (row, idx, var, ", ".join(regs[i] + "" for i in range(len(regs))).replace(", ", " = 0, "), " ".join(lines)))
open(f"work/pnr/{name}.place", "w").write("\n".join(pl) + "\n")
labarg = ":".join(f"{x},{y}" for x, y in labs_s)
print("LABS", labarg, flush=True)
if os.environ.get("DRY"): sys.exit()
json.dump(d, open(F, "w"), indent=1)
trip = [h[3] for h in e["chain"]]
for xf in ("fuzz/col_vert_38.json", "fuzz/col_vert_37.json"):     # same-triple entries of other columns would give extra hops
    o = json.load(open(f"{BKD}/" + os.path.basename(xf)))
    for q in o:
        if [h[3] for h in q["chain"]] == trip: q["validated"] = False
    json.dump(o, open(xf, "w"), indent=1)
try:
    env = dict(os.environ, J="1", PNR_COLV_ONLY=",".join(str(h[3]) for h in e["chain"]))
    r = subprocess.run(["nice", "-n", "19", "python3", "tools/pnr/auto.py", v, name, "--labs", labarg,
        "--pins", "tools/cv39/hop.pins", "--bundle", "gpioin2", "--place", f"work/pnr/{name}.place", "--validated"],
        env=env, capture_output=True, text=True)
    print(r.stdout[-3000:], r.stderr[-1500:])
finally:
    shutil.copy(BK, F)
    for xf in ("fuzz/col_vert_38.json", "fuzz/col_vert_37.json"): shutil.copy(f"{BKD}/" + os.path.basename(xf), xf)
