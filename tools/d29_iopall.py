#!/usr/bin/env python3
"""D29e joint IO-route probe: D11 -> one FF per output pin at the exact echo4 slots, all in one design, so Quartus routes all
outputs together without sharing wires (single-pin probes can reuse the same wire for two pins). -> work/d29/iop_JOINT/"""
import os, subprocess
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); Q = os.path.expanduser("~/altera/13.1/quartus/bin")
SL = [("C11", 38, 32, 3), ("A15", 38, 31, 3), ("A13", 38, 31, 5), ("B13", 38, 31, 7), ("A11", 38, 31, 9),
      ("D1", 38, 31, 11), ("F3", 38, 31, 13), ("B1", 38, 31, 15), ("L3", 38, 31, 17)]
import sys
SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 0
if os.environ.get("ONLY"): SL = [t for t in SL if t[0] in os.environ["ONLY"].split(",")]
d = f"{R}/work/d29/iop_JOINT" + (f"_s{SEED}" if SEED else "") + (("_only_" + os.environ["ONLY"].replace(",", "_")) if os.environ.get("ONLY") else ""); os.makedirs(d, exist_ok=True)
v = "module top(input clk, input a, output [%d:0] y);\n" % (len(SL) - 1)
q = "set_location_assignment PIN_R8 -to clk\nset_location_assignment PIN_D11 -to a\nset_instance_assignment -name GLOBAL_SIGNAL \"GLOBAL CLOCK\" -to clk\nset_location_assignment CLKCTRL_G18 -to clk~inputclkctrl\n"
for i, (p, x, y, n) in enumerate(SL):
    v += f"  dffeas r{i} (.clk(clk),.d(a),.ena(1'b1),.clrn(1'b1),.prn(1'b1),.sclr(1'b0),.sload(1'b0),.asdata(1'b0),.q(y[{i}]));\n"
    q += f"set_location_assignment PIN_{p} -to y[{i}]\nset_location_assignment FF_X{x}_Y{y}_N{n} -to r{i}\n"
if SEED: q += f"set_global_assignment -name SEED {SEED}\n"
open(d + "/top.v", "w").write(v + "endmodule\n"); open(d + "/extra.qsf", "w").write(q)
r = subprocess.run(["nice", "-n", "19", R + "/tools/qcompile.sh", d], capture_output=True, text=True)
if r.returncode == 0: subprocess.run(["nice", "-n", "19", Q + "/quartus_cdb", "top", "--back_annotate=routing"], cwd=d, capture_output=True)
subprocess.run(["rm", "-rf", f"{d}/db", f"{d}/incremental_db", f"{d}/top.sof"])
print(os.path.basename(d), "ok" if os.path.exists(d + "/top.rcf") else "FAIL " + (r.stdout + r.stderr)[-300:].replace("\n", " "))
