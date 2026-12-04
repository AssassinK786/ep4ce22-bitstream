#!/usr/bin/env python3
"""Embedded multiplier for the open flow (clean-room: Quartus RBF / reports / .rcf only), same method as m9k_probe.py.
One 9x9 multiplier DSPMULT_X42_Y31_N0 + DSPOUT_X42_Y31_N2, unsigned, unregistered: p = {0,a} * {0,a} (a squared),
a[k] from FFs at MA0..7 = (38,32) N16..N30 (both multiplier inputs), p[k] (k < 8) into LUTs at MP0..6 = (38,31)
N18..N30, MP7 = (38,31) N0 (same slots as the M9K bundle). Bundle fuzz/mul42.json = residual of the spec against a
model WITHOUT the multiplier's route pips (lesson of the M9K v1 board FAIL) + the out31 LED bundle.
usage: python3 tools/pnr/mul_probe.py spec
"""
import os, re, sys, json, shutil
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, R + "/tools"); sys.path.insert(0, R + "/tools/pnr")
import io_probe
MA = {f"MA{k}": (38, 32, 16 + 2 * k) for k in range(8)}
MP = {f"MP{k}": ((38, 31, 18 + 2 * k) if k < 7 else (38, 31, 0)) for k in range(8)}
LOC = ("DSPMULT_X42_Y31_N0", "DSPOUT_X42_Y31_N2")


def design(name):
    one = "1'b1"
    ff = lambda r, d, q: (f"  dffeas {r} (.clk(clk),.d({d}),.ena({one}),.clrn({one}),.prn({one}),"
                          f".sclr(1'b0),.sload(1'b0),.asdata(1'b0),.q({q}));")
    lut = lambda n_, m, a, b, o: f"  cycloneive_lcell_comb #(.lut_mask(16'h{m:04X})) {n_} (.dataa({a}),.datab({b}),.datac(1'b1),.datad(1'b1),.combout({o}));"
    v = ["module top(input clk, output led);", "  wire [7:0] a; wire [17:0] pm, p;",
         "  cycloneive_mac_mult #(.dataa_width(9), .datab_width(9), .dataa_clock(\"none\"), .datab_clock(\"none\"), "
         ".signa_clock(\"none\"), .signb_clock(\"none\")) mm (.dataa({1'b0, a}), .datab({1'b0, a}), .signa(1'b0), "
         ".signb(1'b0), .clk(1'b0), .aclr(1'b0), .ena(1'b1), .dataout(pm));",
         "  cycloneive_mac_out #(.dataa_width(18), .output_clock(\"none\")) mo (.dataa(pm), .clk(1'b0), .aclr(1'b0), "
         ".ena(1'b1), .dataout(p));"]
    q = ["set_location_assignment PIN_R8 -to clk", "set_location_assignment PIN_A15 -to led",
         f"set_location_assignment {LOC[0]} -to mm", f"set_location_assignment {LOC[1]} -to mo"]
    for k in range(8):
        x, y, n = MA[f"MA{k}"]
        v += [f"  wire wa{k};", lut(f"la{k}", 0x9999 if k == 0 else 0x6666, f"a[{k}]", f"a[{(k + 1) % 8}]", f"wa{k}"),
              ff(f"ra{k}", f"wa{k}", f"a[{k}]")]
        q += [f"set_location_assignment LCCOMB_X{x}_Y{y}_N{n} -to la{k}", f"set_location_assignment FF_X{x}_Y{y}_N{n+1} -to ra{k}"]
    for k in range(8):
        x, y, n = MP[f"MP{k}"]
        v += [f"  wire ws{k}, s{k};", lut(f"ls{k}", 0x6666, f"p[{k}]", f"s{(k + 1) % 8}", f"ws{k}"), ff(f"rs{k}", f"ws{k}", f"s{k}")]
        q += [f"set_location_assignment LCCOMB_X{x}_Y{y}_N{n} -to ls{k}", f"set_location_assignment FF_X{x}_Y{y}_N{n+1} -to rs{k}"]
    v += ["  wire w0, q0;", lut("l0", 0x6666, "s0", "q0", "w0"), ff("r0", "w0", "q0"), "  assign led = q0;", "endmodule"]
    q += ["set_location_assignment LCCOMB_X38_Y31_N2 -to l0", "set_location_assignment FF_X38_Y31_N3 -to r0"]
    d = f"{R}/work/{name}"
    os.makedirs(d, exist_ok=True)
    open(d + "/top.v", "w").write("\n".join(v) + "\n")
    open(d + "/extra.qsf", "w").write("\n".join(q) + "\n")
    return d


def spec():
    d = design("mul_spec")
    io_probe.build(d)
    loc = set(re.findall(r"DSP\w+_X\d+_Y\d+_N\d+", open(d + "/top.fit.rpt", errors="replace").read()))
    assert loc == set(LOC), loc
    f_ = R + "/work/mul_specf"
    shutil.rmtree(f_, ignore_errors=True)
    shutil.copytree(d, f_, ignore=shutil.ignore_patterns("db", "incremental_db"))
    pips = json.load(open(d + "/pips.json"))
    wire = lambda n: n.startswith(("R4_", "C4_", "DSP", "MAC", "M4K_", "M9K_", "R24", "C16"))
    feeds = {a for a, b in pips if wire(b)}
    lines = {b for a, b in pips if wire(a) and b.startswith("LOCAL_INTERCONNECT")}
    drop = [x for x in pips if wire(x[0]) or wire(x[1]) or x[1] in feeds or x[0] in lines]
    json.dump([x for x in pips if x not in drop], open(f_ + "/pips.json", "w"))
    res = io_probe.residual("mul_specf")
    rcf = open(d + "/top.rcf").read()
    routes = {}
    for k in range(8):
        x, y, n = MP[f"MP{k}"]
        for blk in re.finditer(r"signal_name = ([^\s{]+) \{(.*?)\n\}", rcf, re.S):
            m = re.search(rf"dest = \( ws{k}, (DATA[ABCD]) \), route_port = (DATA[ABCD])", blk[2])
            if m and not blk[1].startswith("rs"):
                routes[f"MP{k}"] = {"lines": sorted({int(l) for l in re.findall(rf"LOCAL_INTERCONNECT:X{x}Y{y}S0I(\d+)", blk[2])}),
                                    "port": m[2].lower(), "signal": blk[1]}
    out31 = json.load(open(R + "/fuzz/io_paths_out31.json"))
    pos = {tuple(e[:-1]) for e in res}
    clash = [e for e in out31["bits"] if tuple(e[:-1]) in pos and e not in res]
    outputs = dict(out31["outputs"]); outputs.update({p: list(v) for p, v in MA.items()})
    json.dump({"inputs": {p: list(v) for p, v in MP.items()}, "outputs": outputs,
               "bits": res + [e for e in out31["bits"] if tuple(e[:-1]) not in pos], "routes": routes,
               "mult": list(LOC), "dropped_pips": len(drop), "clash_out31": clash},
              open(R + "/fuzz/mul42.json", "w"), indent=0)
    fr = [e[1] for e in res if e[0] == "cram"]
    print(f"mul_spec: dropped {len(drop)} pips; residual {len(fr)} CRAM ({sum(2052 <= f < 2112 for f in fr)} in frames 2052..2111) + "
          f"{sum(e[0] != 'cram' for e in res)} periphery; out31 clashes {len(clash)}; routes {routes}")


if __name__ == "__main__":
    spec()
