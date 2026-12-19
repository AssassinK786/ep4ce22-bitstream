#!/usr/bin/env python3
"""D29 I/O probes: input pin D11 -> FF (38,32) N11 -> output pin C11 (the echo pins), clock R8 on CLKCTRL_G18.
One setting changed per variant (work/d29/io_<v>/). usage: d29_io.py VARIANT...  (VARIANTS lists them)"""
import os, sys, subprocess
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V = {"base": "",
     "out_cur4": 'set_instance_assignment -name CURRENT_STRENGTH_NEW 4MA -to y',
     "out_cur16": 'set_instance_assignment -name CURRENT_STRENGTH_NEW 16MA -to y',
     "out_slew0": 'set_instance_assignment -name SLEW_RATE 0 -to y',
     "out_slew1": 'set_instance_assignment -name SLEW_RATE 1 -to y',
     "in_pullup": 'set_instance_assignment -name WEAK_PULL_UP_RESISTOR ON -to a',
     "in_bushold": 'set_instance_assignment -name ENABLE_BUS_HOLD_CIRCUITRY ON -to a',
     "out_bushold": 'set_instance_assignment -name ENABLE_BUS_HOLD_CIRCUITRY ON -to y',
     "out_pullup": 'set_instance_assignment -name WEAK_PULL_UP_RESISTOR ON -to y',
     "in_fastreg": 'set_instance_assignment -name FAST_INPUT_REGISTER ON -to r',
     "out_fastreg": 'set_instance_assignment -name FAST_OUTPUT_REGISTER ON -to r',
     "in_25v": 'set_instance_assignment -name IO_STANDARD "2.5 V" -to a',
     "out_25v": 'set_instance_assignment -name IO_STANDARD "2.5 V" -to y',
     "out_tri": "TRI",        # output through a tri-state buffer, OE from M1 (output-enable path)
     "in_none": "NOIN"}       # D11 unused (a constant into the FF): input buffer off
def gen(v):
    d = f"{R}/work/d29/io_{v}"; os.makedirs(d, exist_ok=True)
    if V[v] == "TRI":
        t = ("module top(input clk, input a, input e, output y);\n  wire q;\n"
             "  dffeas r (.clk(clk),.d(a),.ena(1'b1),.clrn(1'b1),.prn(1'b1),.sclr(1'b0),.sload(1'b0),.asdata(1'b0),.q(q));\n"
             "  assign y = e ? q : 1'bz;\nendmodule\n")
    elif V[v] == "NOIN":
        t = ("module top(input clk, output y);\n  wire q;\n"
             "  dffeas r (.clk(clk),.d(~q),.ena(1'b1),.clrn(1'b1),.prn(1'b1),.sclr(1'b0),.sload(1'b0),.asdata(1'b0),.q(q));\n"
             "  assign y = q;\nendmodule\n")
    else:
        t = ("module top(input clk, input a, output y);\n"
             "  dffeas r (.clk(clk),.d(a),.ena(1'b1),.clrn(1'b1),.prn(1'b1),.sclr(1'b0),.sload(1'b0),.asdata(1'b0),.q(y));\nendmodule\n")
    q = ("set_location_assignment PIN_R8 -to clk\nset_location_assignment PIN_D11 -to a\nset_location_assignment PIN_C11 -to y\n"
         "set_instance_assignment -name GLOBAL_SIGNAL \"GLOBAL CLOCK\" -to clk\nset_location_assignment CLKCTRL_G18 -to clk~inputclkctrl\n")
    if V[v] not in ("TRI", "NOIN") or True:
        if "fastreg" not in v: q += "set_location_assignment FF_X38_Y32_N11 -to r\n"
    if V[v] == "TRI": q += "set_location_assignment PIN_M1 -to e\n"
    elif V[v] not in ("", "NOIN"): q += V[v] + "\n"
    open(d + "/top.v", "w").write(t); open(d + "/extra.qsf", "w").write(q); return d
for v in sys.argv[1:]:
    if "+" in v: V[v] = "\n".join(V[k] for k in v.split("+"))
    d = gen(v)
    if os.path.exists(d + "/top.rbf"): print(v, "cached"); continue
    r = subprocess.run(["nice", "-n", "19", R + "/tools/qcompile.sh", d], capture_output=True, text=True)
    subprocess.run(["rm", "-rf", f"{d}/db", f"{d}/incremental_db", f"{d}/top.sof"])
    print(v, "ok" if r.returncode == 0 else "FAIL " + (r.stdout + r.stderr)[-300:].replace("\n", " "), flush=True)
