#!/usr/bin/env python3
"""D29c IO-route probes: D11 -> FF at LAB (x,y) N<n> -> output PIN, clock R8 (G18). Keeps the routing (quartus_cdb --back_annotate=routing
-> top.rcf). work/d29/iop_<pin>_<x>_<y>/. usage: d29_iop.py PIN:x,y ..."""
import os, sys, subprocess
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
Q = os.path.expanduser("~/altera/13.1/quartus/bin")
for a in sys.argv[1:]:
    p, xy = a.split(":"); v = list(map(int, xy.split(","))); x, y = v[:2]; n = v[2] if len(v) > 2 else 1
    d = f"{R}/work/d29/iop_{p}_{x}_{y}" + (f"_n{n}" if n != 1 else ""); os.makedirs(d, exist_ok=True)
    open(d + "/top.v", "w").write("module top(input clk, input a, output y);\n"
        "  dffeas r (.clk(clk),.d(a),.ena(1'b1),.clrn(1'b1),.prn(1'b1),.sclr(1'b0),.sload(1'b0),.asdata(1'b0),.q(y));\nendmodule\n")
    open(d + "/extra.qsf", "w").write(f"set_location_assignment PIN_R8 -to clk\nset_location_assignment PIN_D11 -to a\nset_location_assignment PIN_{p} -to y\n"
        "set_instance_assignment -name GLOBAL_SIGNAL \"GLOBAL CLOCK\" -to clk\nset_location_assignment CLKCTRL_G18 -to clk~inputclkctrl\n"
        f"set_location_assignment FF_X{x}_Y{y}_N{n} -to r\n")
    if os.path.exists(d + "/top.rcf"): print(a, "cached"); continue
    r = subprocess.run(["nice", "-n", "19", R + "/tools/qcompile.sh", d], capture_output=True, text=True)
    if r.returncode == 0:
        subprocess.run(["nice", "-n", "19", Q + "/quartus_cdb", "top", "--back_annotate=routing"], cwd=d, capture_output=True)
    subprocess.run(["rm", "-rf", f"{d}/db", f"{d}/incremental_db", f"{d}/top.sof"])
    print(a, "ok" if r.returncode == 0 and os.path.exists(d + "/top.rcf") else "FAIL " + (r.stdout + r.stderr)[-200:].replace("\n", " "), flush=True)
