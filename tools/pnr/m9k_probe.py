#!/usr/bin/env python3
"""M9K ROM for the open flow (clean-room: Quartus RBF / reports / .rcf only).

One M9K (M9K_X33_Y31_N0) as a 256 x 8 ROM (altsyncram, address registered in the M9K, output unregistered).
Its interface is measured like the pin bundle (io_probe.py --all): fixed slot LEs
  MA0..MA7 (address, "outputs"): FF of LAB (38,32) slot 16+2k drives address bit k
  MQ0..MQ7 (data,    "inputs") : M9K q[k] -> LUT of LAB (38,31) slot 18+2k (k<7) / 0 (k=7), registered there
LED0 (38,31) slot 2 closes the ring so nothing is removed; LED1..7 come from the out31 bundle (merged).
  spec  : python3 tools/pnr/m9k_probe.py spec   -> work/m9k_spec, fuzz/m9k_rom33.json (bundle, + out31 bits)
  init  : python3 tools/pnr/m9k_probe.py init   -> work/m9k_i<j>, fuzz/m9k_init33.json  {(addr,bit): [f,byte,bit,inv]}
The init map comes from 11 designs (bit j of index addr*8+bit set) + all-0 / all-1, on the same fixed fit.
"""
import os, re, sys, json, subprocess
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, R + "/tools"); sys.path.insert(0, R + "/tools/pnr")
from rbf import Rbf, F0, FLEN, NFRAMES, PERIPH, PERIPH_LEN
import io_probe
M9K = "M9K_X33_Y31_N0"
MA = {f"MA{k}": (38, 32, 16 + 2 * k) for k in range(8)}
MQ = {f"MQ{k}": ((38, 31, 18 + 2 * k) if k < 7 else (38, 31, 0)) for k in range(8)}
NB, NA = 8, 8


def mif(path, words):
    L = [f"WIDTH={NB};", f"DEPTH={1 << NA};", "ADDRESS_RADIX=DEC;", "DATA_RADIX=DEC;", "CONTENT BEGIN"]
    L += [f"{a} : {w};" for a, w in enumerate(words)] + ["END;"]
    open(path, "w").write("\n".join(L) + "\n")


def design(name, words):
    one = "1'b1"
    ff = lambda r, d, q: (f"  dffeas {r} (.clk(clk),.d({d}),.ena({one}),.clrn({one}),.prn({one}),"
                          f".sclr(1'b0),.sload(1'b0),.asdata(1'b0),.q({q}));")
    lut = lambda n_, m, a, b, o: f"  cycloneive_lcell_comb #(.lut_mask(16'h{m:04X})) {n_} (.dataa({a}),.datab({b}),.datac(1'b1),.datad(1'b1),.combout({o}));"
    v = ["module top(input clk, output led);", f"  wire [{NA-1}:0] a; wire [{NB-1}:0] q;",
         "  altsyncram #(.operation_mode(\"ROM\"), .width_a(%d), .widthad_a(%d), .numwords_a(%d)," % (NB, NA, 1 << NA),
         "    .outdata_reg_a(\"UNREGISTERED\"), .init_file(\"rom.mif\"), .intended_device_family(\"Cyclone IV E\"),",
         "    .lpm_type(\"altsyncram\"), .ram_block_type(\"M9K\"), .address_aclr_a(\"NONE\"), .outdata_aclr_a(\"NONE\"))",
         "    rom (.clock0(clk), .address_a(a), .q_a(q));"]
    q = ["set_location_assignment PIN_R8 -to clk", "set_location_assignment PIN_A15 -to led",
         "set_global_assignment -name MIF_FILE rom.mif"]
    for k in range(NA):                      # address ring in (38,32): a_k <= a_k ^ a_(k+1) (slot 0 inverted)
        x, y, n = MA[f"MA{k}"]
        v += [f"  wire wa{k};", lut(f"la{k}", 0x9999 if k == 0 else 0x6666, f"a[{k}]", f"a[{(k + 1) % NA}]", f"wa{k}"),
              ff(f"ra{k}", f"wa{k}", f"a[{k}]")]
        q += [f"set_location_assignment LCCOMB_X{x}_Y{y}_N{n} -to la{k}", f"set_location_assignment FF_X{x}_Y{y}_N{n+1} -to ra{k}"]
    for k in range(NB):                      # data ring in (38,31): s_k <= q_k ^ s_(k+1)
        x, y, n = MQ[f"MQ{k}"]
        v += [f"  wire ws{k}, s{k};", lut(f"ls{k}", 0x6666, f"q[{k}]", f"s{(k + 1) % NB}", f"ws{k}"), ff(f"rs{k}", f"ws{k}", f"s{k}")]
        q += [f"set_location_assignment LCCOMB_X{x}_Y{y}_N{n} -to ls{k}", f"set_location_assignment FF_X{x}_Y{y}_N{n+1} -to rs{k}"]
    v += ["  wire w0, q0;", lut("l0", 0x6666, "s0", "q0", "w0"), ff("r0", "w0", "q0"), "  assign led = q0;", "endmodule"]
    q += ["set_location_assignment LCCOMB_X38_Y31_N2 -to l0", "set_location_assignment FF_X38_Y31_N3 -to r0"]
    d = f"{R}/work/{name}"
    os.makedirs(d, exist_ok=True)
    open(d + "/top.v", "w").write("\n".join(v) + "\n")
    mif(d + "/rom.mif", words)
    blk = None
    open(d + "/extra.qsf", "w").write("\n".join(q) + "\n")
    return d


def pin_block(d):
    """after map: lock every ram_block atom of the altsyncram to M9K (name has a param hash)"""
    tdf = [f for f in os.listdir(d + "/db") if f.startswith("altsyncram_") and f.endswith(".tdf")]
    return tdf[0][:-4] if tdf else None


def build(d):
    if os.path.exists(d + "/top.rbf"):
        return
    # first compile to learn the generated altsyncram name, then lock the block and recompile
    subprocess.run([R + "/tools/qcompile.sh", d], capture_output=True, text=True, env=dict(os.environ, EDA="1"))
    gen = pin_block(d)
    if not gen:
        raise SystemExit("no altsyncram generated in " + d)
    n = len(re.findall(r"ram_block1a\d+ : cycloneive_ram_block", open(f"{d}/db/{gen}.tdf").read()))
    with open(d + "/extra.qsf", "a") as f:
        for i in range(n):
            f.write(f'set_location_assignment {M9K} -to "altsyncram:rom|{gen}:auto_generated|ram_block1a{i}"\n')
    os.remove(d + "/top.rbf") if os.path.exists(d + "/top.rbf") else None
    io_probe.build(d)
    loc = re.findall(r"M9K_X\d+_Y\d+_N\d+", open(d + "/top.fit.rpt", errors="replace").read())
    assert loc and set(loc) == {M9K}, (d, set(loc))


def rcf_routes(d):
    rcf = open(d + "/top.rcf").read()
    routes = {}
    for k in range(NB):
        x, y, n = MQ[f"MQ{k}"]
        for blk in re.finditer(r"signal_name = ([^\s{]+) \{(.*?)\n\}", rcf, re.S):
            m = re.search(rf"dest = \( ws{k}, (DATA[ABCD]) \), route_port = (DATA[ABCD])", blk[2])
            if m and blk[1].endswith(f"q_a[{k}]"):
                lines = sorted({int(l) for l in re.findall(rf"LOCAL_INTERCONNECT:X{x}Y{y}S0I(\d+)", blk[2])})
                routes[f"MQ{k}"] = {"lines": lines, "port": m[2].lower(), "signal": blk[1]}
    return routes


def spec():
    words = [(a * 37 + 11) & 0xFF for a in range(256)]
    d = design("m9k_spec", words)
    build(d)
    # The open flow has no pips for the M9K nets (pnr routes pins only up to the slot LUT port), so the bundle must hold
    # EVERY bit of those routes: model the spec without them (copy work/m9k_specf, pips filtered), residual = route bits.
    # v1 (board FAIL 2026-12-04, all LEDs on) kept the modelled ones out: MQ LUT datad and MA LE_BUFFER selects missing.
    import shutil
    f_ = R + "/work/m9k_specf"
    shutil.rmtree(f_, ignore_errors=True)
    shutil.copytree(d, f_, ignore=shutil.ignore_patterns("db", "incremental_db"))
    pips = json.load(open(d + "/pips.json"))
    wire = lambda n: n.startswith(("R4_", "C4_", "M4K_", "M9K_"))
    feeds = {a for a, b in pips if wire(b)}                      # LE_BUFFERs driving R4/C4 (MA routes)
    mq_lines = {b for a, b in pips if wire(a) and b.startswith("LOCAL_INTERCONNECT")}
    drop = [x for x in pips if wire(x[0]) or wire(x[1]) or x[1] in feeds or x[0] in mq_lines]
    json.dump([x for x in pips if x not in drop], open(f_ + "/pips.json", "w"))
    print("spec pips dropped for the bundle:", len(drop))
    res = io_probe.residual("m9k_specf")
    out31 = json.load(open(R + "/fuzz/io_paths_out31.json"))
    pos = {tuple(e[:-1]) for e in res}
    clash = [e for e in out31["bits"] if tuple(e[:-1]) in pos and e not in res]
    bits = res + [e for e in out31["bits"] if tuple(e[:-1]) not in pos]
    rt = rcf_routes(d)
    rt.update(out31.get("routes", {}))
    outputs = dict(out31["outputs"]); outputs.update({p: list(v) for p, v in MA.items()})
    json.dump({"inputs": {p: list(v) for p, v in MQ.items()}, "outputs": outputs, "bits": bits, "routes": rt,
               "m9k": M9K, "spec_words": words, "clash_out31": clash}, open(R + "/fuzz/m9k_rom33.json", "w"), indent=0)
    cf = lambda e: e[0] == "cram"
    fr = [e[1] for e in res if cf(e)]
    print(f"m9k_spec residual {sum(map(cf, res))} CRAM (column-33 frames 1421..1713: {sum(1421 <= f < 1714 for f in fr)}) + "
          f"{sum(not cf(e) for e in res)} periphery; out31 clashes {len(clash)}; routes {rt}")


def init():
    """init-bit map: index i = addr*8 + bit; design j sets the word bits whose index has bit j set."""
    base = None
    designs = {"z": [0] * 256, "o": [255] * 256}
    for j in range(11):
        designs[f"b{j}"] = [sum(((a * 8 + b) >> j & 1) << b for b in range(8)) for a in range(256)]
    rbf = {}
    for t, w in designs.items():
        d = design(f"m9k_i{t}", w)
        build(d)
        rbf[t] = Rbf.load(d + "/top.rbf").d
    z, o = rbf["z"], rbf["o"]
    get = lambda r, f, b, k: (r[F0 + FLEN * f + b] >> k) & 1
    diff = [(f, b, k) for f in range(NFRAMES) for b in range(1, 296) for k in range(8)
            if (z[F0 + FLEN * f + b] ^ o[F0 + FLEN * f + b]) >> k & 1]
    print("all-0 vs all-1: %d CRAM bits differ, frames %d..%d" % (len(diff), min(p[0] for p in diff), max(p[0] for p in diff)))
    m, bad = {}, []
    for p in diff:
        inv = get(z, *p)                  # 1 in the all-0 design = stored inverted
        idx = sum((get(rbf[f"b{j}"], *p) ^ inv) << j for j in range(11))
        key = f"{idx >> 3},{idx & 7}"
        (bad.append(p) if key in m else None)
        m[key] = list(p) + [inv]
    print(f"init map: {len(m)} of 2048 (addr,bit) cells, duplicates {len(bad)}")
    json.dump(m, open(R + "/fuzz/m9k_init33.json", "w"))


if __name__ == "__main__":
    {"spec": spec, "init": init}[sys.argv[1]]()
