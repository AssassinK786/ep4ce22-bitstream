#!/usr/bin/env python3
"""Horizontal inter-LAB hops (R4 / direct links) by natural build vs tied-off base (clean-room: Quartus in/out only).
Same method as tools/col_vert.py natiso, generalised to a source LAB (xs, ys) in another column:
  nat  : source FF at (xs, ys, sn+1) -> dest LUT (xd, yd, N0).datab, plus a dummy LUT load in the source LAB;
  base : same design with the dest input tied off, every route pinned by the natural .rcf (dest branch removed).
  code : bits 1 in nat and 0 in base, minus the dest LAB element planes, over the frames of BOTH columns,
         as (frame - CB[xd], row-linear byte - LIN(dest row)).
work/rhn_<xs>_<ys>_<xd>_<yd>_<sn>/result.json {xs, ys, xd, yd, sn, chain (relative to dest LAB), code, qfast}
usage: J=2 PAIRS=37:38,39:38 DROWS=29,30,31,32 SNS=0,2,..  python3 tools/row_horiz.py
"""
import os, sys, re, json, shutil, subprocess, concurrent.futures as cf
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R + "/tools")
from rbf import F0, FLEN
from wire_harvest import elem_positions, LEG, LIN, CB, RW, Q


def design(d, xs, ys, xd, yd, sn, use):
    os.makedirs(d, exist_ok=True)
    dn = sn + 2 if sn <= 28 else sn - 2
    v = ["module top(input clk, input din, input dt, output y, output z);", "  wire c, q, w, u;",
         "  cycloneive_lcell_comb #(.lut_mask(16'haaaa)) ls (.dataa(din),.datab(1'b0),.datac(1'b0),.datad(1'b0),.combout(c));",
         "  dffeas rs (.clk(clk),.d(c),.ena(1'b1),.clrn(1'b1),.prn(1'b1),.sclr(1'b0),.sload(1'b0),.asdata(1'b0),.q(q));",
         f"  cycloneive_lcell_comb #(.lut_mask(16'h6666)) ld (.dataa(dt),.datab({'q' if use else chr(49) + chr(39) + 'b0'}),.datac(1'b0),.datad(1'b0),.combout(w));",
         "  cycloneive_lcell_comb #(.lut_mask(16'h6666)) lu (.dataa(q),.datab(dt),.datac(1'b0),.datad(1'b0),.combout(u));",
         "  assign y = w;", "  assign z = u;", "endmodule"]
    q = ["set_location_assignment PIN_R8 -to clk", "set_location_assignment PIN_M1 -to din", "set_location_assignment PIN_T8 -to dt",
         "set_location_assignment PIN_A15 -to y", "set_location_assignment PIN_B13 -to z",
         f"set_location_assignment LCCOMB_X{xs}_Y{ys}_N{sn} -to ls", f"set_location_assignment FF_X{xs}_Y{ys}_N{sn + 1} -to rs",
         f"set_location_assignment LCCOMB_X{xd}_Y{yd}_N0 -to ld", f"set_location_assignment LCCOMB_X{xs}_Y{ys}_N{dn} -to lu"]
    open(d + "/top.v", "w").write("\n".join(v) + "\n"); open(d + "/extra.qsf", "w").write("\n".join(q) + "\n")


def branches(rcf):
    body = re.search(r"signal_name = rs \{(.*?)\n\}", rcf, re.S).group(1)
    return [b.strip("\n") for b in re.split(r"\n\s*\n", body) if b.strip()]


def nat_iso(xs, ys, xd, yd, sn):
    d = f"{R}/work/rhn_{xs}_{ys}_{xd}_{yd}_{sn}"
    if os.path.exists(d + "/result.json"):
        return json.load(open(d + "/result.json"))
    os.makedirs(d, exist_ok=True)
    nat, base = d + "/nat", d + "/base"
    res = {"xs": xs, "ys": ys, "xd": xd, "yd": yd, "sn": sn, "chain": None, "code": None, "qfast": bool(os.environ.get("QFAST"))}
    def fin():
        json.dump(res, open(d + "/result.json", "w"))
        for sub in ("nat", "base"):
            for s_ in ("db", "incremental_db"):
                shutil.rmtree(f"{d}/{sub}/{s_}", ignore_errors=True)
        return res
    design(nat, xs, ys, xd, yd, sn, True)
    if subprocess.run([R + "/tools/qcompile.sh", nat], capture_output=True).returncode:
        return fin()
    subprocess.run([Q + "/quartus_cdb", "top", "--back_annotate=routing"], cwd=nat, capture_output=True)
    rcf = open(nat + "/top.rcf").read()
    blk = re.search(r"signal_name = rs \{.*?\n\}", rcf, re.S).group(0)
    brs = branches(rcf)
    wbr = [b for b in brs if "( w," in b]
    dummy = [b for b in brs if "( u," in b]
    res["raw"] = brs
    if len(wbr) != 1 or len(dummy) != 1 or any(k in wbr[0] + dummy[0] for k in ("label", "branch_point")):
        return fin()
    els = re.findall(r"(\w+):X(\d+)Y(\d+)S0I(\d+);", wbr[0])
    res["chain"] = [[t, int(x) - xd, int(y) - yd, int(i)] for t, x, y, i in els]
    design(base, xs, ys, xd, yd, sn, False)
    if subprocess.run([R + "/tools/qcompile.sh", base], capture_output=True).returncode:
        return fin()
    open(base + "/top.rcf", "w").write(rcf.replace(blk, "signal_name = rs {\n" + dummy[0] + "\n}"))
    if "ROUTING_BACK_ANNOTATION_FILE" not in open(base + "/top.qsf").read():
        open(base + "/top.qsf", "a").write("set_global_assignment -name ROUTING_BACK_ANNOTATION_MODE NORMAL\n"
                                           "set_global_assignment -name ROUTING_BACK_ANNOTATION_FILE top.rcf\n")
    r = subprocess.run([Q + "/quartus_fit", "top"], cwd=base, capture_output=True, text=True)
    if "Error on line number" in r.stdout or r.returncode:
        return fin()
    subprocess.run([Q + "/quartus_asm", "top"], cwd=base, capture_output=True)
    var, bb = open(nat + "/top.rbf", "rb").read(), open(base + "/top.rbf", "rb").read()
    L0 = LIN(*RW[yd]); excl = elem_positions(xd, yd)
    code = []
    for f in range(min(CB[xs], CB[xd]) - 30, max(CB[xs], CB[xd]) + 45):
        o = F0 + FLEN * f
        for byte in range(1, 296):
            on = (var[o + byte] & ~bb[o + byte]) & 0xFF
            for bit in range(8):
                if on >> bit & 1 and (f, byte, bit) not in excl:
                    code.append([f - CB[xd], LIN(byte, bit) - L0])
    res["code"] = sorted(code)
    return fin()


if __name__ == "__main__":
    pairs = [tuple(map(int, p.split(":"))) for p in os.environ.get("PAIRS", "37:38,39:38,38:37,38:39").split(",")]
    DROWS = [int(v) for v in os.environ.get("DROWS", "29,30,31,32").split(",")]
    DYS = [int(v) for v in os.environ.get("DYS", "0").split(",")]
    SNS = [int(v) for v in os.environ.get("SNS", ",".join(map(str, range(0, 32, 2)))).split(",")]
    jobs = [(xs, yd + dy, xd, yd, sn) for xs, xd in pairs for yd in DROWS for dy in DYS
            if (xs, yd + dy) in LEG and (xd, yd) in LEG for sn in SNS]
    print("designs", len(jobs), flush=True)
    with cf.ThreadPoolExecutor(int(os.environ.get("J", "2"))) as ex:
        for r in ex.map(lambda j: nat_iso(*j), jobs):
            print(r["xs"], r["ys"], r["xd"], r["yd"], r["sn"], r["chain"], None if r["code"] is None else len(r["code"]), flush=True)
