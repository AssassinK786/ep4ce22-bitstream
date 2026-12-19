#!/usr/bin/env python3
"""echoio.py [OUT.json]: the echo4 IO routes (D11 -> LI (38,32) I5; LE slots -> C11 / 8 LEDs) as Quartus routed them in the iop probes for the
exact echo4 slots, with every hop's code from models (ioroute.code). Compares with the gpioin2 bundle CRAM bits (the board-proven table)."""
import os, sys, json
R = os.path.expanduser("~/fpga-projects/cyc4re"); sys.path.insert(0, R + "/work/d29")
import ioroute as I, bulk_learn
SLOTS = os.environ.get("SLOTS", "").split(",") if os.environ.get("SLOTS") else ["C11_38_32_n3", "A15_38_31_n3", "A13_38_31_n5", "B13_38_31_n7", "A11_38_31_n9", "D1_38_31_n11", "F3_38_31_n13", "B1_38_31_n15", "L3_38_31_n17"]
bits = {}; unknown = []
for s in SLOTS:
    d = f"{R}/work/d29/iop_{s}"
    for u, v in bulk_learn.edges(d + "/top.rcf"):
        if u[0] in ("LAB_CLK", "GLOBAL_CLK_V", "GLOBAL_CLK_H", "SCLK_TO_ROWCLK_BUF", "CLKBUF_OUT", "CLK_BUFFER") or v[0] in ("BLK_CLK_BUF",): continue
        if s != SLOTS[0] and (u[0] == "IO_DATAIN" or v[1] > 39 and v[2] < 34): pass
        c = I.code(u, v)
        if c is None: unknown.append((s, u, v)); continue
        for b in c: bits[tuple(b)] = (s, u, v)
B = {tuple(e[1:4]): e[4] for e in json.load(open(R + "/fuzz/gpioin2.json"))["bits"] if e[0] == "cram"}
on = {k for k, v in B.items() if v == 1}
print("model bits", len(bits), "| bundle 1-bits", len(on), "covered", len(on & set(bits)), "| model bits not set in bundle", len(set(bits) - on))
print("bundle 1-bits not produced:", sorted(on - set(bits))[:40])
print("unknown hops:", len(unknown)); [print("  ", x) for x in unknown[:30]]
if len(sys.argv) > 1: json.dump(sorted(map(list, bits)), open(sys.argv[1], "w"))
