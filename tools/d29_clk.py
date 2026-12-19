#!/usr/bin/env python3
"""D29 clock probes: one FF at LAB (x,y) N1, clocked from PIN_R8 through global CLKCTRL_G<g>, d from M1, q to A15.
work/d29/ck_<x>_<y>_g<g>/ (g = 'a' = Quartus's own choice). usage: d29_clk.py x,y:g [x,y:g ...]"""
import os, sys, subprocess
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def gen(x, y, g):
    d = f"{R}/work/d29/ck_{x}_{y}_g{g}"; os.makedirs(d, exist_ok=True)
    open(d + "/top.v", "w").write("module top(input clk, input a, output y);\n"
        "  dffeas r (.clk(clk),.d(a),.ena(1'b1),.clrn(1'b1),.prn(1'b1),.sclr(1'b0),.sload(1'b0),.asdata(1'b0),.q(y));\nendmodule\n")
    q = f"set_location_assignment PIN_R8 -to clk\nset_location_assignment FF_X{x}_Y{y}_N1 -to r\n" \
        "set_location_assignment PIN_M1 -to a\nset_location_assignment PIN_A15 -to y\n" \
        "set_instance_assignment -name GLOBAL_SIGNAL \"GLOBAL CLOCK\" -to clk\n"
    if g != "a": q += f"set_location_assignment CLKCTRL_G{g} -to clk~inputclkctrl\n"
    open(d + "/extra.qsf", "w").write(q); return d
for a in sys.argv[1:]:
    xy, g = a.split(":"); x, y = map(int, xy.split(",")); d = gen(x, y, g)
    if os.path.exists(d + "/top.rbf"): print(a, "cached"); continue
    r = subprocess.run(["nice", "-n", "19", R + "/tools/qcompile.sh", d], capture_output=True, text=True)
    subprocess.run(["rm", "-rf", f"{d}/db", f"{d}/incremental_db", f"{d}/top.sof"])
    print(a, "ok" if r.returncode == 0 else "FAIL " + (r.stdout + r.stderr)[-300:].replace("\n", " "), flush=True)
