#!/usr/bin/env python3
"""Bundle "gpioin2" (2026-12-07): like gpioin (ring-free GPIO specimen + input slot D11) but with ONLY C11 as output pin, so (38,32)
N4/N6/N8 (B11/A12/B12 slots) stay free for the placer.  Clean-room: one local Quartus run (ring-free, LED1..7 used).
  python3 tools/pnr/gpioin2_probe.py   -> work/gpioin2_spec_D11, fuzz/gpioin2.json"""
import os, sys, json
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, R + "/tools"); sys.path.insert(0, R + "/tools/pnr")
import io_probe, gpio_probe, gpioin_probe
ONLY = {"C11": gpio_probe.GPIO["C11"]}
base = gpioin_probe.make("D11")
gpio_probe.design = lambda name="gpio_spec", pins=None, ring=False, leds=False: base(name, ONLY, ring, leds)
pin = "D11"
res = gpio_probe._resid("gpioin2_spec_" + pin, True)
d = f"{R}/work/gpioin2_spec_{pin}"
rt = gpioin_probe.route(d, pin)
out31 = json.load(open(R + "/fuzz/io_paths_out31.json"))
outputs = dict(out31["outputs"]); outputs.update({p: list(v) for p, v in ONLY.items()})
json.dump({"inputs": {pin: list(gpioin_probe.SLOT)}, "outputs": outputs, "bits": res, "routes": {pin: {"lines": rt["lines"], "port": rt["port"]}},
           "gpio": list(ONLY), "gpio_in": pin, "rcf": rt["rcf"]}, open(f"{R}/fuzz/gpioin2.json", "w"), indent=0)
cf = lambda e: e[0] == "cram"
print(f"gpioin2: {sum(map(cf, res))} CRAM + {sum(not cf(e) for e in res)} periphery; route {rt}")
