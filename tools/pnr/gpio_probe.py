#!/usr/bin/env python3
"""GPIO header output pins for the open flow (clean-room: Quartus RBF / reports / .rcf only).

DE0-Nano JP1 (GPIO_0) pins near LAB column 38 on the top I/O row (Y34), slots in LAB (38,32):
  C11 (GPIO_028, JP1 pin 35, X38)  B11 (GPIO_029, pin 36, X40)  A12 (GPIO_030, pin 37, X43)  B12 (GPIO_033, pin 40, X43)
  slot FFs: (38,32) N2 N4 N6 N8 (FF = N+1). Measured like the LED bundle (io_probe.py --out31): a toggle ring of the slot
  FFs, every FF drives its pin; LED0 (38,31) N2 toggles itself so its decoded path is not a residual.
  python3 tools/pnr/gpio_probe.py   -> work/gpio_spec, fuzz/gpio32.json (bundle: GPIO residual + out31 LED1..7 bits)
The residual is taken against a model that knows nothing of the pin routes (pips on R4/C4/IO nodes and the buffers feeding
them dropped), the M9K-v1 lesson (a bundle must be the residual against a model with NO knowledge of the bundled nets).
"""
import os, re, sys, json, shutil
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, R + "/tools"); sys.path.insert(0, R + "/tools/pnr")
import io_probe
GPIO = {"C11": (38, 32, 2), "B11": (38, 32, 4), "A12": (38, 32, 6), "B12": (38, 32, 8)}


def design(name="gpio_spec", pins=GPIO):
    one = "1'b1"
    ff = lambda r, d_, q_: (f"  dffeas {r} (.clk(clk),.d({d_}),.ena({one}),.clrn({one}),.prn({one}),"
                            f".sclr(1'b0),.sload(1'b0),.asdata(1'b0),.q({q_}));")
    outs = list(pins)
    v = ["module top(input clk, " + ", ".join(f"output o_{p}" for p in outs) + ", output led);", "  wire w0, q0;"]
    q = ["set_location_assignment PIN_R8 -to clk", "set_location_assignment PIN_A15 -to led",
         "set_location_assignment LCCOMB_X38_Y31_N2 -to l0", "set_location_assignment FF_X38_Y31_N3 -to r0"]
    v += [f"  cycloneive_lcell_comb #(.lut_mask(16'h5555)) l0 (.dataa(q0),.datab({one}),.datac({one}),.datad({one}),.combout(w0));",
          ff("r0", "w0", "q0"), "  assign led = q0;"]
    for k, p in enumerate(outs):
        x, y, n = pins[p]
        nxt = outs[(k + 1) % len(outs)]
        v += [f"  wire w_{p}, q_{p};",
              f"  cycloneive_lcell_comb #(.lut_mask(16'h5A5A)) ls_{p} (.dataa(q_{nxt}),.datab({one}),.datac(q_{p}),.datad({one}),.combout(w_{p}));",
              ff(f"rs_{p}", f"w_{p}", f"q_{p}"), f"  assign o_{p} = q_{p};"]
        q += [f"set_location_assignment PIN_{p} -to o_{p}", f"set_location_assignment LCCOMB_X{x}_Y{y}_N{n} -to ls_{p}",
              f"set_location_assignment FF_X{x}_Y{y}_N{n+1} -to rs_{p}"]
    v.append("endmodule")
    d = f"{R}/work/{name}"
    os.makedirs(d, exist_ok=True)
    open(d + "/top.v", "w").write("\n".join(v) + "\n"); open(d + "/extra.qsf", "w").write("\n".join(q) + "\n")
    return d


def spec():
    d = design()
    io_probe.build(d)
    f_ = R + "/work/gpio_specf"
    shutil.rmtree(f_, ignore_errors=True)
    shutil.copytree(d, f_, ignore=shutil.ignore_patterns("db", "incremental_db"))
    pips = json.load(open(d + "/pips.json"))
    wire = lambda n: n.startswith(("R4_", "C4_", "R24_", "C16_", "IO", "LEFT_IO", "TOP_IO", "RIGHT_IO", "BOTTOM_IO", "M4K_", "M9K_"))
    feeds = {a for a, b in pips if wire(b)}
    drop = [x for x in pips if wire(x[0]) or wire(x[1]) or x[1] in feeds]
    json.dump([x for x in pips if x not in drop], open(f_ + "/pips.json", "w"))
    print("spec pips:", len(pips), "dropped:", len(drop))
    res = io_probe.residual("gpio_specf")
    out31 = json.load(open(R + "/fuzz/io_paths_out31.json"))
    # spine frames 1836/1837 differ between the 2-LAB model tree and Quartus's build = clock-tree gap bits (the measured
    # tree of the design's own LAB set decides them), not pin routes: dropped from the GPIO part (out31's own bits stay)
    gap = [e for e in res if e[0] == "cram" and e[1] in (1836, 1837)]
    res = [e for e in res if e not in gap]
    print("spine-frame bits dropped (tree gap):", [e[1:4] for e in gap])
    pos = {tuple(e[:-1]) for e in res}
    clash = [e for e in out31["bits"] if tuple(e[:-1]) in pos and e not in res]
    bits = res + [e for e in out31["bits"] if tuple(e[:-1]) not in pos]
    outputs = dict(out31["outputs"]); outputs.update({p: list(v) for p, v in GPIO.items()})
    json.dump({"inputs": {}, "outputs": outputs, "bits": bits, "routes": {}, "gpio": list(GPIO), "clash_out31": clash},
              open(R + "/fuzz/gpio32.json", "w"), indent=0)
    cf = lambda e: e[0] == "cram"
    print(f"gpio_spec residual {sum(map(cf, res))} CRAM + {sum(not cf(e) for e in res)} periphery; out31 clashes {len(clash)}")


def spec_m9k():
    """Joint specimen: the M9K ROM interface of m9k_probe (MA0..7, MQ0..7) AND the four GPIO pins in ONE Quartus design
    (so the routes of both do not collide) -> fuzz/m9kgpio.json = bundle "m9kgpio" (out31 LED1..7 merged as in m9k33)."""
    import m9k_probe
    words = [(a * 37 + 11) & 0xFF for a in range(256)]
    d = m9k_probe.design("m9kgpio_spec", words)
    one = "1'b1"
    outs = list(GPIO)
    v = open(d + "/top.v").read()
    v = v.replace("module top(input clk, output led);", "module top(input clk, output led, " + ", ".join(f"output o_{p}" for p in outs) + ");")
    add, q = [], []
    ff = lambda r, d_, q_: (f"  dffeas {r} (.clk(clk),.d({d_}),.ena({one}),.clrn({one}),.prn({one}),"
                            f".sclr(1'b0),.sload(1'b0),.asdata(1'b0),.q({q_}));")
    for k, p in enumerate(outs):
        x, y, n = GPIO[p]
        nxt = outs[(k + 1) % len(outs)]
        add += [f"  wire w_{p}, q_{p};",
                f"  cycloneive_lcell_comb #(.lut_mask(16'h5A5A)) ls_{p} (.dataa(q_{nxt}),.datab({one}),.datac(q_{p}),.datad({one}),.combout(w_{p}));",
                ff(f"rs_{p}", f"w_{p}", f"q_{p}"), f"  assign o_{p} = q_{p};"]
        q += [f"set_location_assignment PIN_{p} -to o_{p}", f"set_location_assignment LCCOMB_X{x}_Y{y}_N{n} -to ls_{p}",
              f"set_location_assignment FF_X{x}_Y{y}_N{n+1} -to rs_{p}"]
    v = v.replace("endmodule", "\n".join(add) + "\nendmodule")
    open(d + "/top.v", "w").write(v)
    open(d + "/extra.qsf", "a").write("\n".join(q) + "\n")
    m9k_probe.build(d)
    f_ = R + "/work/m9kgpio_specf"
    shutil.rmtree(f_, ignore_errors=True)
    shutil.copytree(d, f_, ignore=shutil.ignore_patterns("db", "incremental_db"))
    pips = json.load(open(d + "/pips.json"))
    wire = lambda n: n.startswith(("R4_", "C4_", "R24_", "C16_", "IO", "M4K_", "M9K_"))
    feeds = {a for a, b in pips if wire(b)}
    mq_lines = {b for a, b in pips if wire(a) and b.startswith("LOCAL_INTERCONNECT")}
    drop = [x for x in pips if wire(x[0]) or wire(x[1]) or x[1] in feeds or x[0] in mq_lines]
    json.dump([x for x in pips if x not in drop], open(f_ + "/pips.json", "w"))
    print("spec pips dropped for the bundle:", len(drop))
    res = io_probe.residual("m9kgpio_specf")
    gap = [e for e in res if e[0] == "cram" and e[1] in (1836, 1837) and e[1:4] not in [x[1:4] for x in json.load(open(R + "/fuzz/m9k_rom33.json"))["bits"]]]
    print("spine-frame bits not in m9k33's bundle:", [e[1:4] for e in gap])
    m9 = json.load(open(R + "/fuzz/m9k_rom33.json"))
    keep = {tuple(e[:-1]) for e in res}
    out31 = json.load(open(R + "/fuzz/io_paths_out31.json"))
    res = [e for e in res if e not in gap]
    pos = {tuple(e[:-1]) for e in res}
    bits = res + [e for e in out31["bits"] if tuple(e[:-1]) not in pos]
    rt = m9k_probe.rcf_routes(d)
    rt.update(out31.get("routes", {}))
    outputs = dict(out31["outputs"]); outputs.update({p: list(v) for p, v in m9k_probe.MA.items()}); outputs.update({p: list(v) for p, v in GPIO.items()})
    json.dump({"inputs": {p: list(v) for p, v in m9k_probe.MQ.items()}, "outputs": outputs, "bits": bits, "routes": rt,
               "m9k": m9k_probe.M9K, "spec_words": words, "gpio": list(GPIO)}, open(R + "/fuzz/m9kgpio.json", "w"), indent=0)
    cf = lambda e: e[0] == "cram"
    old = {tuple(e[:-1]): e[-1] for e in m9["bits"]}; new = {tuple(e[:-1]): e[-1] for e in bits}
    print(f"m9kgpio: {sum(map(cf, bits))} CRAM + {sum(not cf(e) for e in bits)} periphery; vs m9k33: only-new {len(set(new)-set(old))}, "
          f"only-old {len(set(old)-set(new))}, value diffs {sum(1 for k in set(old)&set(new) if old[k]!=new[k])}; routes {rt}")


if __name__ == "__main__":
    spec_m9k() if sys.argv[1:] == ["m9k"] else spec()
