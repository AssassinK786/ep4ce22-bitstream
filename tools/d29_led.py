#!/usr/bin/env python3
"""D29b LED/output-pin probes: D11 -> FF -> PIN (FF placed by Quartus), R8 clock on CLKCTRL_G18; plus 'none' (output pin unused: D11 -> FF -> C11).
work/d29/led_<pin>/. usage: d29_led.py PIN..."""
import os, sys, subprocess
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in sys.argv[1:]:
    d = f"{R}/work/d29/led_{p}"; os.makedirs(d, exist_ok=True)
    open(d + "/top.v", "w").write("module top(input clk, input a, output y);\n"
        "  dffeas r (.clk(clk),.d(a),.ena(1'b1),.clrn(1'b1),.prn(1'b1),.sclr(1'b0),.sload(1'b0),.asdata(1'b0),.q(y));\nendmodule\n")
    open(d + "/extra.qsf", "w").write(f"set_location_assignment PIN_R8 -to clk\nset_location_assignment PIN_D11 -to a\nset_location_assignment PIN_{p} -to y\n"
        "set_instance_assignment -name GLOBAL_SIGNAL \"GLOBAL CLOCK\" -to clk\nset_location_assignment CLKCTRL_G18 -to clk~inputclkctrl\n")
    if os.path.exists(d + "/top.rbf"): print(p, "cached"); continue
    r = subprocess.run(["nice", "-n", "19", R + "/tools/qcompile.sh", d], capture_output=True, text=True)
    subprocess.run(["rm", "-rf", f"{d}/db", f"{d}/incremental_db", f"{d}/top.sof"])
    print(p, "ok" if r.returncode == 0 else "FAIL " + (r.stdout + r.stderr)[-200:].replace("\n", " "), flush=True)
