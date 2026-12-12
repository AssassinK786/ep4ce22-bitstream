#!/usr/bin/env python3
"""6k: byte-stream path through a ladder of horizontal hops at one row (D11 -> ... -> C11), every hop = a row_horiz table entry.
usage: tools/rh/hops.py NAME ROW HOPS [ZIDX]
  HOPS = "37:10,36:5,..." comma list of FILE:IDX (row_horiz_<FILE>.json entry idx), path order starting in column 38 and ending
         in column 38 (entry i dest column = entry i+1 source column). ZIDX = list index (0-based, into HOPS) whose bits are
         cleared (Z control; chain stays routed, code omitted); omit = R design.
Registers: rx -> [p32..p(ROW+1) at (38,y) N30 down links, proven I30] -> reg0 (38,ROW) at the buffer slot of hop 0 -> ... -> reg_n (38,ROW)
-> [u(ROW+1)..u31 at (38,y) N0 up links, proven I1] -> t (38,32) (the C11 pin reg). Reg i sits in the source LAB of hop i at the slot
k = buf (even) or buf-1 of the hop. ROW = 32: reg0 is the D11 pin reg slot, no vertical links.
PNR_HORIZ_ONLY = exactly the hops listed; every other entry with the same (xs, x, chain indices) in any file is masked; pristine copies in
work/rh_bak (restored after each build)."""
import json, sys, os, subprocess, shutil, glob, signal
signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))      # 6o: SIGTERM must still run the finally (fuzz restore)
R0 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); os.chdir(R0)
os.makedirs("work/pnr", exist_ok=True)
name, row, hops = sys.argv[1], int(sys.argv[2]), ([] if sys.argv[3] == "-" else [tuple(map(int, h.split(":"))) for h in sys.argv[3].split(",")])
LOW = int(os.environ.get("LOW", row))       # 6q: links go down to row LOW (<= row), then back up to the hop row
zi = int(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4] != "" else None
BKD = "work/rh_bak"; os.makedirs(BKD, exist_ok=True)
FILES = [os.path.basename(f) for f in sorted(glob.glob("fuzz/row_horiz_*.json") + glob.glob("fuzz/col_vert_*.json"))]
for f_ in FILES:
    if not os.path.exists(f"{BKD}/{f_}"): shutil.copy("fuzz/" + f_, f"{BKD}/{f_}")
D = {f_: json.load(open(f"{BKD}/{f_}")) for f_ in FILES}
ents = [D[f"row_horiz_{fx}.json"][ix] for fx, ix in hops]
assert not ents or (ents[0]["xs"] == 38 and ents[-1]["x"] == 38)
for a, b in zip(ents, ents[1:]): assert a["x"] == b["xs"], (a["x"], b["xs"])
for e in ents:
    assert (row in e["rows"] or os.environ.get("ALLOWROW")) and all(h[2] == 0 for h in e["chain"]), (row, e["rows"])   # 6p ALLOWROW=1: hops of phase None outside their measured rows
    assert e["phase"] is None or row % 4 == e["phase"], (row, e["phase"])
only = []; zskip = []
for i, (e, (fx, ix)) in enumerate(zip(ents, hops)):
    trip = [h[3] for h in e["chain"]]
    only.append(f"{e['xs']},{e['x']}," + ",".join(map(str, trip)))
    e["validated"] = True; e.pop("suspect", None)
    if zi == i and os.environ.get("ZNONE"):       # 6p: Z = no code at all (li_struct / table fallback suppressed via PNR_ZSKIP in blinky_gen)
        if os.environ["ZNONE"] != "R": e["bits"] = []      # ZNONE=R: keep the entry code but suppress the li_struct fallback (entry code alone, R' control)
        zskip.append(f"{e['x']}|{e['chain'][-1][3]}|LE_BUFFER@{e['chain'][0][1]},{e['chain'][0][2]}_I{e['chain'][0][3]}")
    elif zi == i and len(e["chain"]) == 3: e["bits"] = []      # R4 chain: no li_struct fallback, an empty code breaks the hop
    elif zi == i:       # Z control: the hop's own line-select code replaced by another line's code (an empty list would fall back to li_struct's code in blinky_gen)
        lines_used = {q["chain"][-1][3] for q in ents}
        alt = next(q for q in D[f"row_horiz_{fx}.json"] if q["phase"] is None and len(q["chain"]) == 2 and q["chain"][-1][3] not in lines_used
                   and sorted(b[0] for b in q["bits"]) == sorted(b[0] for b in e["bits"]) and q["chain"][0][3] != e["chain"][0][3])
        e["bits"] = alt["bits"]; print("Z: bits", alt["bits"], "of line", alt["chain"][-1][3], "instead of line", e["chain"][-1][3], flush=True)
for f_, lst in D.items():
    for qi, q in enumerate(lst):
        if not f_.startswith("row_horiz"): q["validated"] = False; continue
        if any(f_ == f"row_horiz_{fx}.json" and qi == ix for fx, ix in hops): continue
        if any(q["xs"] == e["xs"] and q["x"] == e["x"] and [h[3] for h in q["chain"]] == [h[3] for h in e["chain"]] for e in ents): q["validated"] = False
regs, pl, lines, labs = [], [], [], []
prev = "rx"
def reg(n, x, y, slot):
    global prev
    regs.append(n); lines.append(f"{n} <= {prev};"); prev = n
    if slot is not None: pl.append(f"{n} {x},{y},{slot}")
    if (x, y) not in labs: labs.append((x, y))
labs.append((38, 32))
if row < 32 or LOW < row:
    reg("p32", 38, 32, 30)
    for y in range(31, min(row, LOW), -1): reg(f"p{y}", 38, y, 30)
if LOW < row:
    reg(f"w{LOW}", 38, LOW, 0)
    for y in range(LOW + 1, row): reg(f"v{y}", 38, y, 0)
if not ents: reg("s0", 38, row, 14)
for i, e in enumerate(ents):
    buf = e["chain"][0][3]; k = buf if buf % 2 == 0 else buf - 1
    reg(f"s{i}", e["xs"], row, k)
reg("d", 38, row, 0 if row != 32 else None)
for y in range(row + 1, 32): reg(f"u{y}", 38, y, 0)
reg("t", 38, 32, None)
v = f"work/pnr/{name}.v"
open(v, "w").write("// 6k hop ladder %s row %d hops %s (Z index %s)\nmodule top(input clk, input rx, output tx);\n  reg %s;\n  always @(posedge clk) begin %s end\n  assign tx = t;\nendmodule\n" % (
    name, row, sys.argv[3], zi, ", ".join(r + " = 0" for r in regs), " ".join(lines)))
open(f"work/pnr/{name}.place", "w").write("\n".join(pl) + "\n")
_slots = [tuple(map(int, l.split()[1].split(","))) for l in pl]       # 6o: two registers on one slot (or on a reserved pin slot) make the ladder invalid (6o: ho36_10R FAIL was this)
_dup = sorted({s_ for s_ in _slots if _slots.count(s_) > 1} | {s_ for s_ in _slots if s_[:2] == (38, 32) and s_[2] in (2, 10)})
if _dup and not os.environ.get("ALLOWDUP"): sys.exit(f"DUPSLOT {_dup}")
for _x in os.environ.get("EXTRALAB", "").split(";"):      # 6q: LAB added to the clock tree without registers
    if _x: labs.append(tuple(map(int, _x.split(","))))
labarg = ":".join(f"{a},{b}" for a, b in labs)
print("LABS", labarg, "ONLY", ";".join(only), flush=True)
if os.environ.get("DRY"): sys.exit()
for f_, lst in D.items(): json.dump(lst, open("fuzz/" + f_, "w"), indent=1)
try:
    env = dict(os.environ, J="1", PNR_ZSKIP=";".join(zskip), PNR_COLV_ONLY="-1", PNR_HORIZ_ONLY=";".join(only))
    r = subprocess.run(["nice", "-n", "19", "python3", "tools/pnr/auto.py", v, name, "--labs", labarg,
        "--pins", "tools/rh/hop.pins", "--bundle", "gpioin2", "--place", f"work/pnr/{name}.place", "--validated"],
        env=env, capture_output=True, text=True)
    print(r.stdout[-3000:], r.stderr[-1500:])
finally:
    for f_ in FILES: shutil.copy(f"{BKD}/{f_}", "fuzz/" + f_)
