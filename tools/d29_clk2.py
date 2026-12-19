#!/usr/bin/env python3
"""D29d clock-line probes: K clock pins (R8 + E1/J15/M1/T8/B9 as global clocks), one FF per clock, all in LAB row Y at columns XS,
so Quartus spreads the globals over several row clock lines. Routing back-annotated. work/d29/cl_<tag>/. usage: d29_clk2.py TAG Y X1,X2,.. NCLK"""
import os, sys, subprocess
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); Q = os.path.expanduser("~/altera/13.1/quartus/bin")
tag, Y, XS, K = sys.argv[1], int(sys.argv[2]), [int(v) for v in sys.argv[3].split(",")], int(sys.argv[4])
PINS = (os.environ["PINS"].split(",") if os.environ.get("PINS") else ["R8", "E1", "J15", "M1", "T8", "B9"])[:K]
d = f"{R}/work/d29/cl_{tag}"; os.makedirs(d, exist_ok=True)
v = "module top(" + ",".join(f"input c{i}" for i in range(K)) + ", input a, output [%d:0] y);\n" % (K * len(XS) - 1)
q = "set_location_assignment PIN_D11 -to a\n"; n = 0
for i, p in enumerate(PINS):
    q += f"set_location_assignment PIN_{p} -to c{i}\nset_instance_assignment -name GLOBAL_SIGNAL \"GLOBAL CLOCK\" -to c{i}\n"
    for x in XS:
        v += f"  dffeas r{n} (.clk(c{i}),.d(a),.ena(1'b1),.clrn(1'b1),.prn(1'b1),.sclr(1'b0),.sload(1'b0),.asdata(1'b0),.q(y[{n}]));\n"
        q += f"set_location_assignment FF_X{x}_Y{Y}_N{2 * i + 1} -to r{n}\n"; n += 1
v += "endmodule\n"
open(d + "/top.v", "w").write(v); open(d + "/extra.qsf", "w").write(q)
r = subprocess.run(["nice", "-n", "19", R + "/tools/qcompile.sh", d], capture_output=True, text=True)
if r.returncode == 0: subprocess.run(["nice", "-n", "19", Q + "/quartus_cdb", "top", "--back_annotate=routing"], cwd=d, capture_output=True)
subprocess.run(["rm", "-rf", f"{d}/db", f"{d}/incremental_db", f"{d}/top.sof"])
print(tag, "ok" if os.path.exists(d + "/top.rcf") else "FAIL " + (r.stdout + r.stderr)[-300:].replace("\n", " "))
