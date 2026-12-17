#!/usr/bin/env python3
"""6j: column-38 vertical chain board test (byte-stream path) at any dest row.
usage: tools/cv38/build.py NAME IDX R|Z ROW   (dest c = (38,ROW); source b = (38,ROW+dy), dy from the entry's LE_BUFFER hop)
D11 pin -> proven I30 down links (regs N30, rows 32..S+1; S=33: N0 up link from (38,32)) -> b (38,S) slot of the entry's buffer
-> chain under test -> c (38,ROW) (free slot) -> d (38,ROW) N0 (ROW=33: N30) -> proven I1 up links (regs N0) -> t C11 pin reg (38,32).
Entry temporarily validated, same-triple entries of all columns masked, pristine fuzz copies restored after the build."""
import json, sys, os, subprocess, shutil, signal
signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))      # 6l: SIGTERM must still run the finally (fuzz restore)
R0 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); os.chdir(R0)
os.makedirs("work/pnr", exist_ok=True)
name, idx, var, row = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4])
F = "fuzz/col_vert_38.json"
BKD = "work/cv38_bak"; os.makedirs(BKD, exist_ok=True)       # pristine copies, restored after every build
for f_ in ("col_vert_37.json", "col_vert_38.json", "col_vert_39.json"):
    if not os.path.exists(f"{BKD}/{f_}"): shutil.copy("fuzz/" + f_, f"{BKD}/{f_}")
BK = f"{BKD}/col_vert_38.json"
d = json.load(open(BK)); e = d[idx]
dy = e["chain"][0][2]; buf = e["chain"][0][3]; k = buf if buf % 2 == 0 else buf - 1
S = row + dy
assert e["phase"] is None or row % 4 == e["phase"], (row, e["phase"])
assert (row in e["rows"] or os.environ.get("CV_BITS")) and 19 <= row <= 33 and 17 <= S <= 33, (row, S, e["rows"])
e["validated"] = True; e.pop("suspect", None)
if os.environ.get("CV_BITS"): e["bits"] = json.loads(os.environ["CV_BITS"])   # 6l: bit variants (corrected / per-row codes)
if var == "Z": e["bits"] = []
regs, pl, lines = [], [], []
prev = "rx"
def add(n, x, y, slot):
    global prev
    regs.append(n); lines.append(f"{n} <= {prev};"); prev = n
    if slot is not None: pl.append(f"{n} {x},{y},{slot}")
if S == 33:   add("p32", 38, 32, 0)
elif S == 32 and os.environ.get("PRE32"): add("p32", 38, 32, 30)   # 6t: pin D11 -> its proven slot first, not straight into b's slot
elif S < 32:
    add("p32", 38, 32, 30)
    for y in range(31, S, -1): add(f"p{y}", 38, y, 30)
CS = os.environ.get("CSLOT"); NOD = CS == "nod"; CS = None if CS in (None, "", "free") else (0 if NOD else int(CS))
add("b", 38, S, k); add("c", 38, row, CS)
if row == 33: add("d", 38, 33, 30)
else:
    # 6t: b in slot 0 of row 30 or 31 also blocks the up ladder; step over that row with a board-proven two-row chain:
    # 29 -> 31 (38:48, I12 -> C4 4 -> LI 1) or 30 -> 32 (38:152, I4 -> C4 1 -> LI 4)
    OVER = {30: (12, "12,4,1"), 31: (4, "4,1,4")}.get(S) if k == 0 and row < S else None
    if not NOD: add("d", 38, row, (OVER[0] if OVER and row == S - 1 else 0) if row != 32 else None)
    # 6t: source register b in slot 0 of a row the up ladder also crosses (dy > 0): two registers in one cell. Skip that row with the
    # proven two-row chain 38:196 (I4 -> C4 1 -> LI 6, dest row % 4 == 2).
    DET = dy == 2 and k == 0 and S < 32 and row != 33 and not OVER
    if DET: assert (S + 1) % 4 == 2, "detour chain 38:196 needs dest row % 4 == 2"
    for y in range(row + 1, 32):
        if (DET or OVER) and y == S: continue
        add(f"u{y}", 38, y, OVER[0] if OVER and y == S - 1 else 4 if DET and y == S - 1 else 0)
add("t", 38, 32, None)
lo, hi = min(S, row), max(32, S, row)
labs = [(38, y) for y in ([hi] + [yy for yy in range(32, lo - 1, -1) if yy != hi] if hi > 32 else range(32, lo - 1, -1))]
v = f"work/pnr/{name}.v"
open(v, "w").write("// 6j column-38 chain test, dest row %d, source row %d, entry idx %d (%s)\nmodule top(input clk, input rx, output tx);\n  reg %s;\n  always @(posedge clk) begin %s end\n  assign tx = t;\nendmodule\n" % (row, S, idx, var, ", ".join(r + " = 0" for r in regs), " ".join(lines)))
open(f"work/pnr/{name}.place", "w").write("\n".join(pl) + "\n")
labarg = ":".join(f"{x},{y}" for x, y in labs)
print("LABS", labarg, flush=True)
if os.environ.get("DRY"): sys.exit()
trip = [h[3] for h in e["chain"]]
for q_i, q in enumerate(d):                                      # same-triple entries of this column (other than idx) off
    if q_i != idx and [h[3] for h in q["chain"]] == trip: q["validated"] = False
json.dump(d, open(F, "w"), indent=1)
for xf in ("fuzz/col_vert_37.json", "fuzz/col_vert_39.json"):     # same-triple entries of other columns would give extra hops
    o = json.load(open(f"{BKD}/" + os.path.basename(xf)))
    for q in o:
        if [h[3] for h in q["chain"]] == trip: q["validated"] = False
    json.dump(o, open(xf, "w"), indent=1)
try:
    env = dict(os.environ, J="1", PNR_COLV_ONLY=",".join(str(h[3]) for h in e["chain"]) + (";4,1,6" if row != 33 and DET else "") + (";" + OVER[1] if row != 33 and OVER else ""))
    # 6s: the placer rejects cost >= 300 (PNR_CHAIN_SHUFFLE); a long ladder (28 vertical links x 10 + chain 20 = 20*(hi-lo) = 300 for
    # rows 17..32, e.g. cv38_198F19) costs exactly 300 without any violation ("FAILED slot nod" = every slot tried was cut off).
    # Raise the cut-off just above the ladder's base cost; violations add >= 300, so they are still rejected.
    if not os.environ.get("PNR_MAXCOST") and 20 * (hi - lo) >= 300: env["PNR_MAXCOST"] = str(20 * (hi - lo) + 1)
    r = subprocess.run(["nice", "-n", "19", "python3", "tools/pnr/auto.py", v, name, "--labs", labarg,
        "--pins", "tools/cv38/hop.pins", "--bundle", "gpioin2", "--place", f"work/pnr/{name}.place", "--validated"],
        env=env, capture_output=True, text=True)
    print(r.stdout[-3000:], r.stderr[-1500:])
finally:
    for f_ in ("col_vert_37.json", "col_vert_38.json", "col_vert_39.json"): shutil.copy(f"{BKD}/{f_}", "fuzz/" + f_)
