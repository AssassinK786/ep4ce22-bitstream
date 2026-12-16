#!/usr/bin/env python3
"""6l: Quartus re-fuzz of column-38 chains at additional dest rows (tools/col_vert.py forced_iso: source net forced onto the entry's
chain at the new row, variant = chain + dummy branch, base = dest input tied off, same .rcf for every other net; the same
design2/var-vs-base method as natiso). usage: tools/cv38/fz6l.py IDX:ROW [IDX:ROW ...]; result in work/cvi_38_<ROW>_<chain>/code.json.
Before every Quartus build waits until fewer than 2 heavy jobs run (ngspice / quartus_ / nextpnr / klayout / openroad / rustc), J=1, nice."""
import os, sys, json, time, subprocess
os.nice(19)
R0 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); os.chdir(R0)
d = json.load(open("work/cv38_bak/col_vert_38.json"))
sys.argv = ["col_vert.py", "forced", "38"] + sys.argv[1:]; jobs = sys.argv[3:]
os.environ["J"] = "1"
sys.path.insert(0, "tools")
import col_vert as cv
GATE = r"ps -eo comm= | grep -cxE 'ngspice|quartus_map|quartus_fit|quartus_asm|quartus_sta|quartus_sh|quartus_cdb|openroad|vivado|nextpnr-xilinx|ld-linux-x86-64|klayout'"
for j in jobs:
    i, yd = map(int, j.split(":")); ch = d[i]["chain"]
    while int(subprocess.run(GATE, shell=True, capture_output=True, text=True).stdout) >= int(os.environ.get("GATEMAX", "2")): time.sleep(20)
    t = time.time(); c = cv.forced_iso(ch, yd)
    print(j, "entry", i, "row", yd, "bits", None if c is None else len(c), "%.0fs" % (time.time() - t), json.dumps(c), flush=True)
