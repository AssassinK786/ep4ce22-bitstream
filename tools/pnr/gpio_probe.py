#!/usr/bin/env python3
"""GPIO header output pins for the open flow (clean-room: Quartus RBF / reports / .rcf only).

DE0-Nano JP1 (GPIO_0) pins near LAB column 38 on the top I/O row (Y34), slots in LAB (38,32):
  C11 (GPIO_028, JP1 pin 35, X38)  B11 (GPIO_029, pin 36, X40)  A12 (GPIO_030, pin 37, X43)  B12 (GPIO_033, pin 40, X43)
  slot FFs: (38,32) N2 N4 N6 N8 (FF = N+1). Measured like the LED bundle (io_probe.py --out31): a toggle ring of the slot
  FFs, every FF drives its pin; LED0 (38,31) N2 toggles itself so its decoded path is not a residual.
  python3 tools/pnr/gpio_probe.py   -> work/gpio_spec, fuzz/gpio32.json (bundle: GPIO residual + out31 LED1..7 bits)
2026-12-04 fix (board: B11/B12 silent): the specimen slots are SELF-toggling (ring=False). The old ring (slot k fed by slot k+1) made
Quartus route the FFs of N4/N8 through LE_BUFFER I4/I8 to local lines and the pins through I5/I9, so the model (which knows the
FF -> LE_BUFFER I4/I8 pips of the ring) absorbed bits that a pin-only slot needs (Quartus drives the pin from I4/I8 itself, as in
every pin-only design). Now no pip other than FF -> own LUT exists, every pin-path bit is in the residual.
The residual is taken against a model that knows nothing of the pin routes (pips on R4/C4/IO nodes and the buffers feeding
them dropped), the M9K-v1 lesson (a bundle must be the residual against a model with NO knowledge of the bundled nets).
"""
import os, re, sys, json, shutil
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, R + "/tools"); sys.path.insert(0, R + "/tools/pnr")
import io_probe
GPIO = {"C11": (38, 32, 2), "B11": (38, 32, 4), "A12": (38, 32, 6), "B12": (38, 32, 8)}


def design(name="gpio_spec", pins=GPIO, ring=False, leds=False):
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
              (f"  cycloneive_lcell_comb #(.lut_mask(16'h5A5A)) ls_{p} (.dataa(q_{nxt}),.datab({one}),.datac(q_{p}),.datad({one}),.combout(w_{p}));" if ring else
               f"  cycloneive_lcell_comb #(.lut_mask(16'h5555)) ls_{p} (.dataa(q_{p}),.datab({one}),.datac({one}),.datad({one}),.combout(w_{p}));"),
              ff(f"rs_{p}", f"w_{p}", f"q_{p}"), f"  assign o_{p} = q_{p};"]
        q += [f"set_location_assignment PIN_{p} -to o_{p}", f"set_location_assignment LCCOMB_X{x}_Y{y}_N{n} -to ls_{p}",
              f"set_location_assignment FF_X{x}_Y{y}_N{n+1} -to rs_{p}"]
    if leds:       # LED1..7 used as well (self-toggling slot FFs at (38,31) N4..N16): the "pin in use" state of those cells
        out31 = json.load(open(R + "/fuzz/io_paths_out31.json"))["outputs"]
        for p, (x, y, n) in out31.items():
            v[0] = v[0].replace("output led);", f"output o_{p}, output led);")
            v += [f"  wire w_{p}, q_{p};",
                  f"  cycloneive_lcell_comb #(.lut_mask(16'h5555)) ls_{p} (.dataa(q_{p}),.datab({one}),.datac({one}),.datad({one}),.combout(w_{p}));",
                  ff(f"rs_{p}", f"w_{p}", f"q_{p}"), f"  assign o_{p} = q_{p};"]
            q += [f"set_location_assignment PIN_{p} -to o_{p}", f"set_location_assignment LCCOMB_X{x}_Y{y}_N{n} -to ls_{p}",
                  f"set_location_assignment FF_X{x}_Y{y}_N{n+1} -to rs_{p}"]
    v.append("endmodule")
    d = f"{R}/work/{name}"
    os.makedirs(d, exist_ok=True)
    open(d + "/top.v", "w").write("\n".join(v) + "\n"); open(d + "/extra.qsf", "w").write("\n".join(q) + "\n")
    return d


def _resid(name, leds):
    """Quartus residual of the ring-free GPIO specimen (leds: LED1..7 used as well) against the pin-blind model; the
    spine-frame bits (1836/1837) are the 2-LAB model tree's gap bits (the measured tree of the design's own LAB set decides
    them), not pin routes, and are dropped."""
    d = design(name, leds=leds)
    io_probe.build(d)
    f_ = R + "/work/" + name + "f"
    shutil.rmtree(f_, ignore_errors=True)
    shutil.copytree(d, f_, ignore=shutil.ignore_patterns("db", "incremental_db"))
    pips = json.load(open(d + "/pips.json"))
    wire = lambda n: n.startswith(("R4_", "C4_", "R24_", "C16_", "IO", "LEFT_IO", "TOP_IO", "RIGHT_IO", "BOTTOM_IO", "M4K_", "M9K_"))
    feeds = {a for a, b in pips if wire(b)}
    drop = [x for x in pips if wire(x[0]) or wire(x[1]) or x[1] in feeds]
    json.dump([x for x in pips if x not in drop], open(f_ + "/pips.json", "w"))
    res = io_probe.residual(name + "f")
    gap = [e for e in res if e[0] == "cram" and e[1] in (1836, 1837)]
    print(f"{name}: pips {len(pips)}, dropped {len(drop)}; spine-frame bits dropped (tree gap): {[e[1:4] for e in gap]}")
    return [e for e in res if e not in gap]


def spec():
    """fuzz/gpio32n.json = GPIO pins only (LED1..7 unused, as in the specimen "gpio_spec");
    fuzz/gpio32.json = the specimen with LED1..7 used as well ("gpio_spec3"): GPIO and LED1..7 route/cell bits of ONE Quartus
    run, so the LED cells' bits are consistent with the GPIO ones (the 2026-12-04 old bundle merged the board-proven out31 LED
    bits with GPIO bits of a run where the LEDs were unused: LED3 = A11 shares periphery bits with B11)."""
    out31 = json.load(open(R + "/fuzz/io_paths_out31.json"))
    res2 = _resid("gpio_spec", False)
    ob = {tuple(e[:-1]) for e in out31["bits"]}
    nbits = [e for e in res2 if tuple(e[:-1]) not in ob]
    json.dump({"inputs": {}, "outputs": {p: list(v) for p, v in GPIO.items()}, "bits": nbits, "routes": {}, "gpio": list(GPIO)},
              open(R + "/fuzz/gpio32n.json", "w"), indent=0)
    res3 = _resid("gpio_spec3", True)
    outputs = dict(out31["outputs"]); outputs.update({p: list(v) for p, v in GPIO.items()})
    json.dump({"inputs": {}, "outputs": outputs, "bits": res3, "routes": {}, "gpio": list(GPIO)}, open(R + "/fuzz/gpio32.json", "w"), indent=0)
    cf = lambda e: e[0] == "cram"
    print(f"gpio32n {sum(map(cf, nbits))} CRAM + {sum(not cf(e) for e in nbits)} periphery; gpio32 {sum(map(cf, res3))} CRAM + {sum(not cf(e) for e in res3)} periphery")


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
                f"  cycloneive_lcell_comb #(.lut_mask(16'h5555)) ls_{p} (.dataa(q_{p}),.datab({one}),.datac({one}),.datad({one}),.combout(w_{p}));",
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
