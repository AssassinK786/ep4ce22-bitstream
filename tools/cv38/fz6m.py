#!/usr/bin/env python3
"""6m: forced_iso (Quartus) for a col_vert_38 entry's chain with another source buffer / row. usage: tools/cv38/fz6m.py IDX:ROW[:BUF] ...
BUF replaces the LE_BUFFER index (same C4/LI hop). Result work/cvi_38_<ROW>_<chain>/code.json (None = Quartus refuses). Gate as fz6l (process names, < 2)."""
import os, sys, json, time, subprocess
os.nice(19)
R0 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); os.chdir(R0)
d = json.load(open("work/cv38_bak/col_vert_38.json"))
jobs = sys.argv[1:]; sys.argv = ["col_vert.py", "forced", "38"]
os.environ["J"] = "1"; sys.path.insert(0, "tools")
import col_vert as cv
GATE = r"ps -eo comm= | grep -cxE 'ngspice|quartus_map|quartus_fit|quartus_asm|quartus_sta|quartus_sh|quartus_cdb|openroad|vivado|nextpnr-xilinx|ld-linux-x86-64|klayout'"
for j in jobs:
    p = j.split(":"); i, yd = int(p[0]), int(p[1]); ch = json.loads(json.dumps(d[i]["chain"]))
    if len(p) > 2: ch[0][3] = int(p[2])
    t0 = time.time()
    while int(subprocess.run(GATE, shell=True, capture_output=True, text=True).stdout) >= 2:
        time.sleep(20)
        if time.time() - t0 > 3600: print(j, "GATE BLOCKED > 60 min", flush=True); sys.exit(2)
    t = time.time(); c = cv.forced_iso(ch, yd)
    print(j, "chain", json.dumps(ch), "bits", None if c is None else len(c), "%.0fs" % (time.time() - t), json.dumps(c), flush=True)
