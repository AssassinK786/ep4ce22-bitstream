#!/usr/bin/env python3
"""GPIO header INPUT pin for the open flow (clean-room: Quartus RBF / reports / .rcf only). 2026-12-04.
One JP1 input pin P (default D11, JP1 pin 38) next to the proven output pins, slot LE (38,32) N10 / FF N11 (the pin enters the slot LUT
and is registered there, like the six DE0-Nano inputs of io_probe.py). The specimen = gpio_probe's ring-free GPIO specimen
(C11 B11 A12 B12 self-toggling at (38,32) N2/N4/N6/N8, LED0 at (38,31) N2, LED1..7 used) + the input slot, in ONE Quartus run so
the routes do not collide; FF of the input slot feeds LED0's toggle LUT (an ordinary known (38,32) -> (38,31) link), so nothing hides.
The bundle is the residual against the pin-blind model (R4/C4/IO pips and their feeder buffers dropped), as gpio_probe._resid.
  python3 tools/pnr/gpioin_probe.py PIN [NAME]  -> work/NAME (spec), fuzz/NAME.json bundle (bundle "gpioin" when NAME=gpioin)
"""
import os, re, sys, json, shutil
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, R + "/tools"); sys.path.insert(0, R + "/tools/pnr")
import io_probe, gpio_probe
SLOT = (38, 32, 10)


def make(pin):
    base = gpio_probe.design

    def design(name="gpio_spec", pins=gpio_probe.GPIO, ring=False, leds=False):
        d = base(name, pins, ring, leds)
        one = "1'b1"
        v = open(d + "/top.v").read()
        if pin:
            v = v.replace("output led);", "input i_%s, output led);" % pin, 1)
        # LED0 toggle LUT: l0 = ~q0 -> ~(q0 ^ qin)   (qin = FF of the input slot)
        v = v.replace(".lut_mask(16'h5555)) l0 (.dataa(q0),.datab(1'b1),.datac(1'b1),.datad(1'b1)",
                      ".lut_mask(16'hA5A5)) l0 (.dataa(q0),.datab(1'b1),.datac(wf),.datad(1'b1)", 1)
        x, y, n = SLOT
        add = [f"  wire win, qin, wf;",
               f"  cycloneive_lcell_comb #(.lut_mask(16'hAAAA)) lf (.dataa(qin),.datab({one}),.datac({one}),.datad({one}),.combout(wf));",
               (f"  cycloneive_lcell_comb #(.lut_mask(16'h5A5A)) lin (.dataa(i_{pin}),.datab({one}),.datac(qin),.datad({one}),.combout(win));" if pin else
                f"  cycloneive_lcell_comb #(.lut_mask(16'h5555)) lin (.dataa(qin),.datab({one}),.datac({one}),.datad({one}),.combout(win));"),
               f"  dffeas rin (.clk(clk),.d(win),.ena({one}),.clrn({one}),.prn({one}),.sclr(1'b0),.sload(1'b0),.asdata(1'b0),.q(qin));"]
        v = v.replace("endmodule", "\n".join(add) + "\nendmodule")
        open(d + "/top.v", "w").write(v)
        open(d + "/extra.qsf", "a").write((f"set_location_assignment PIN_{pin} -to i_{pin}\n" if pin else "") +
                                          f"set_location_assignment LCCOMB_X{x}_Y{y}_N30 -to lf\nset_location_assignment LCCOMB_X{x}_Y{y}_N{n} -to lin\nset_location_assignment FF_X{x}_Y{y}_N{n+1} -to rin\n")
        return d
    return design


def route(d, pin):
    x, y, n = SLOT
    rcf = open(d + "/top.rcf").read()
    m = re.search(rf"signal_name = i_{pin}~input \{{(.*?)\n\}}", rcf, re.S)
    body = m[1] if m else ""
    lines = sorted({int(l) for l in re.findall(rf"LOCAL_INTERCONNECT:X{x}Y{y}S0I(\d+)", body)})
    pm = re.search(r"dest = \( win, DATA[ABCD] \), route_port = (DATA[ABCD])", body)
    return {"lines": lines, "port": pm[1].lower() if pm else None, "rcf": " ".join(body.split())}


if __name__ == "__main__":
    pin = sys.argv[1] if len(sys.argv) > 1 else "D11"
    if pin == "none":          # control specimen: the input slot toggles by itself (no pin): the difference to a pin specimen = the pin-path bits
        gpio_probe.design = make(None)
        res = gpio_probe._resid("gpioin_spec_none", True)
        json.dump(res, open(f"{R}/fuzz/gpioin_none_resid.json", "w")); sys.exit(0)
    name = sys.argv[2] if len(sys.argv) > 2 else "gpioin"
    gpio_probe.design = make(pin)
    res = gpio_probe._resid("gpioin_spec_" + pin, True)
    d = f"{R}/work/gpioin_spec_{pin}"
    if not os.path.exists(d + "/top.rcf"):
        import subprocess
        subprocess.run([io_probe.Q + "/quartus_cdb", "top", "--back_annotate=routing"], cwd=d, capture_output=True)
    rt = route(d, pin)
    out31 = json.load(open(R + "/fuzz/io_paths_out31.json"))
    outputs = dict(out31["outputs"]); outputs.update({p: list(v) for p, v in gpio_probe.GPIO.items()})
    json.dump({"inputs": {pin: list(SLOT)}, "outputs": outputs, "bits": res, "routes": {pin: {"lines": rt["lines"], "port": rt["port"]}},
               "gpio": list(gpio_probe.GPIO), "gpio_in": pin, "rcf": rt["rcf"]}, open(f"{R}/fuzz/{name}.json", "w"), indent=0)
    cf = lambda e: e[0] == "cram"
    print(f"{name}: {sum(map(cf, res))} CRAM + {sum(not cf(e) for e in res)} periphery; route {rt}")
