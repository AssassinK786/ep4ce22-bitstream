#!/usr/bin/env python3
"""Quartus cross-check for a pnr M9K+GPIO design (bundle m9kgpio): our LE netlist (masks, ports, placement) + an altsyncram ROM
locked to M9K_X33_Y31 (contents = work/<name>/rom.hex) + the real GPIO pin, compiled by Quartus; then compared with our .rbf:
column-33 (M9K) frames, the M9K clock bits, GPIO pin bits, everything else by area.   usage: uart_qcheck.py NAME"""
import sys, os, re, json, subprocess, collections
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, R + "/tools"); sys.path.insert(0, R + "/tools/pnr")
from rbf import Rbf, F0, FLEN, NFRAMES, PERIPH, PERIPH_LEN
import pnr, m9k_probe, io_probe
name = sys.argv[1]
d = f"{R}/work/{name}"; q = f"{R}/work/{name}_qm"
os.makedirs(q, exist_ok=True)
info = json.load(open(d + "/pnr.json"))
pnr.load_bundle(info.get("bundle", "all"))
pips = json.load(open(d + "/pips.json")); back = {b: a for a, b in pips}
masks = {int(m[1]): int(m[2], 16) for m in re.finditer(r"defparam \\le(\d+) \.lut_mask = 16'h([0-9A-F]+);", open(d + "/simulation/modelsim/top.vo").read())}
pos = {int(k): tuple(v) for k, v in info["placement"].items()}
les = {e["id"]: e for e in info["les"]}
at = {v: k for k, v in pos.items()}
def src_of(node):
    while not re.match(r"(FF|LCCOMB)_X\d+_Y\d+_N\d+$", node):
        node = back[node]
    m = re.match(r"(FF|LCCOMB)_X(\d+)_Y(\d+)_N(\d+)$", node)
    le = at[(int(m[2]), int(m[3]), int(m[4]) - (1 if m[1] == "FF" else 0))]
    return f"q{le}" if m[1] == "FF" else f"w{le}"
conn = {}
for a, b in pips:
    m = re.match(r"LCCOMB_X(\d+)_Y(\d+)_N(\d+)\.(data[abcd])$", b)
    if m:
        conn[(at[(int(m[1]), int(m[2]), int(m[3]))], m[4])] = src_of(a)
ins = info.get("inputs", [])
for i, e in les.items():                         # MQ input LEs: the M9K output on its measured port
    m = re.match(r"io_(\w+)_lut$", e["lut"])
    if m and m[1] in ins:
        conn[(i, pnr.IO[m[1]]["route"]["port"])] = "mq_" + m[1]
gpio = [p for p in info["outputs"] if p in m9k_probe.io_probe.__dict__.get("NOPE", []) or not p.startswith("MA")]
gpio = [p for p in info["outputs"] if not p.startswith("MA") and p != "A15"]
v = ["module top(input clk, output keep" + "".join(f", output o_{p}" for p in gpio) + ");", "  wire [7:0] a; wire [7:0] qq;"]
qsf = ["set_location_assignment PIN_R8 -to clk", "set_location_assignment PIN_A15 -to keep", "set_global_assignment -name MIF_FILE rom.mif"] + [f"set_location_assignment PIN_{p} -to o_{p}" for p in gpio]
prev_c = {b: a for ch in info.get("chains", []) for a, b in zip(ch, ch[1:])}
has_next = {a for ch in info.get("chains", []) for a in ch[:-1]}
for i, e in les.items():
    x, y, n = pos[i]
    if i in prev_c:
        cs = ",".join(f".{p}({conn.get((i, p), '1' + chr(39) + 'b1')})" for p in ("dataa", "datab", "datad")) + f",.cin(co{prev_c[i]})"; slc = "cin"
    else:
        cs = ",".join(f".{p}({conn.get((i, p), '1' + chr(39) + 'b1')})" for p in pnr.PORTS); slc = "datac"
    if i in has_next:
        cs += f",.cout(co{i})"; v.append(f"  wire co{i};")
    v.append(f"  wire w{i}, q{i};")
    v.append(f"  cycloneive_lcell_comb #(.lut_mask(16'h{masks[i]:04X}),.sum_lutc_input(\"{slc}\")) le{i} ({cs},.combout(w{i}));")
    qsf.append(f"set_location_assignment LCCOMB_X{x}_Y{y}_N{n} -to le{i}")
    if e["ff"]:
        v.append(f"  dffeas r{i} (.clk(clk),.d(w{i}),.ena(1'b1),.clrn(1'b1),.prn(1'b1),.sclr(1'b0),.sload(1'b0),.asdata(1'b0),.q(q{i}));")
        qsf.append(f"set_location_assignment FF_X{x}_Y{y}_N{n+1} -to r{i}")
for k in range(8):
    slot = tuple(pnr.IO_SLOT[f"MA{k}"])
    v.append(f"  assign a[{k}] = q{at[slot]};") if f"MA{k}" in info["outputs"] else v.append(f"  assign a[{k}] = 1'b0;")
for p in ins:
    k = int(p[2:])
    v.append(f"  wire mq_{p}; assign mq_{p} = qq[{k}];")
v += ["  altsyncram #(.operation_mode(\"ROM\"), .width_a(8), .widthad_a(8), .numwords_a(256),",
      "    .outdata_reg_a(\"UNREGISTERED\"), .init_file(\"rom.mif\"), .intended_device_family(\"Cyclone IV E\"),",
      "    .lpm_type(\"altsyncram\"), .ram_block_type(\"M9K\"), .address_aclr_a(\"NONE\"), .outdata_aclr_a(\"NONE\"))",
      "    rom (.clock0(clk), .address_a(a), .q_a(qq));"]
v += ["  assign keep = ^qq[6:0];   // keeps all eight M9K data outputs alive (the open design configures the full width)"]
v += [f"  assign o_{p} = q{at[tuple(pnr.IO_SLOT[p])]};" for p in gpio] + ["endmodule"]
words = [int(l, 16) for l in open(d + "/rom.hex") if l.strip()]; words += [0] * (256 - len(words))
open(q + "/top.v", "w").write("\n".join(v) + "\n"); open(q + "/extra.qsf", "w").write("\n".join(qsf) + "\n")
m9k_probe.mif(q + "/rom.mif", words)
m9k_probe.build(q)
print("Quartus built", q)
mo = Rbf.load(f"{R}/work/{name}_open.rbf").d; qd = Rbf.load(q + "/top.rbf").d
diffs = [(f, b, k) for f in range(NFRAMES) for b in range(1, 296) for k in range(8) if (mo[F0 + FLEN * f + b] ^ qd[F0 + FLEN * f + b]) >> k & 1]
col33 = [x for x in diffs if 1421 <= x[0] < 1714]
bun = json.load(open(R + "/fuzz/m9kgpio.json"))
gb = {tuple(e[1:4]) for e in bun["bits"] if e[0] == "cram"}
pd = sum(bin(mo[PERIPH + 4 * i] ^ qd[PERIPH + 4 * i]).count("1") for i in range(PERIPH_LEN // 4))
print(f"{name}: ours vs Quartus build of the same netlist: {len(diffs)} CRAM bits differ; M9K column 33 (frames 1421..1713): {len(col33)}; "
      f"periphery {pd}; diffs inside the bundle's positions {sum(1 for x in diffs if x in gb)}")
json.dump(diffs, open(q + "/qdiff.json", "w"))

# ---- second comparison: our bit models + bundle on QUARTUS'S routing (pips of the Quartus build) vs Quartus's bitstream
from route_fuzz import STA, parse
if not os.path.exists(q + "/pips.json"):
    open(q + "/sta.tcl", "w").write(STA.replace("-from_clock clk -to_clock clk ", ""))
    subprocess.run([os.path.expanduser("~/altera/13.1/quartus/bin") + "/quartus_sta", "-t", "sta.tcl"], cwd=q, capture_output=True)
    json.dump(sorted(parse(q + "/paths.rpt")), open(q + "/pips.json", "w"))
print("Quartus-routing pips:", len(json.load(open(q + "/pips.json"))))
json.dump({**info}, open(q + "/pnr.json", "w"))
import shutil
shutil.copy(d + "/rom.hex", q + "/rom.hex")
vo_t = open(q + "/simulation/modelsim/top.vo").read()
extra = []
for i in masks:
    if f"defparam le{i}.lut_mask" not in vo_t and f"defparam \\le{i} .lut_mask" not in vo_t:
        m = re.search(rf"defparam \\r{i}~feeder \.lut_mask = 16'h([0-9A-Fa-f]+);", vo_t)
        if m:
            extra.append(f"defparam le{i}.lut_mask = 16'h{m[1]};")
        else:
            print(f"   note: LE {i} has neither a LUT nor a feeder in Quartus's netlist (FF fed directly)")
            lines_ = [l_ for l_ in open(q + "/extra.qsf").read().splitlines() if not l_.endswith(f" -to le{i}")]
            open(q + "/extra.qsf", "w").write("\n".join(lines_) + "\n")
if extra:
    open(q + "/simulation/modelsim/top.vo", "a").write("\n" + "\n".join(extra) + "\n")
r = subprocess.run([sys.executable, R + "/tools/pnr/emit.py", f"{name}_qm"], capture_output=True, text=True,
                   env=dict(os.environ, TREE=os.environ.get("TREE", "")))
print("  ", r.stdout.strip().splitlines()[-1][:200] if r.stdout.strip() else r.stderr[-400:])
mo2 = Rbf.load(f"{R}/work/{name}_qm_open.rbf").d
diffs2 = [(f, b, k) for f in range(NFRAMES) for b in range(1, 296) for k in range(8) if (mo2[F0 + FLEN * f + b] ^ qd[F0 + FLEN * f + b]) >> k & 1]
pd2 = sum(bin(mo2[PERIPH + 4 * i] ^ qd[PERIPH + 4 * i]).count("1") for i in range(PERIPH_LEN // 4))
c33 = [x for x in diffs2 if 1421 <= x[0] < 1714]
print(f"{name}: models + bundle on Quartus's routing vs Quartus: {len(diffs2)} CRAM bits, M9K column 33: {len(c33)}, periphery {pd2}")
json.dump(diffs2, open(q + "/qdiff2.json", "w"))
