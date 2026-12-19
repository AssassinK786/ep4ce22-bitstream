#!/usr/bin/env python3
"""outused.py IN OUT PIN... : CRAM 'output pin used' bit of each output pin's IO tile = 0 (from the iop probes: exactly one of these bits is 0
in every probe of that pin and 1 in all others; A15 has none of them: its bit is in the A15 model, fuzz/pins.json)."""
import sys, os
sys.path.insert(0, os.path.expanduser("~/fpga-projects/cyc4re/tools")); from rbf import Rbf
OUT_USED = {"C11": (1905, 295, 0), "A11": (1975, 295, 0), "B13": (2266, 295, 0), "A13": (2280, 295, 0),
            "F3": (9, 40, 1), "L3": (9, 80, 5), "B1": (9, 198, 1), "D1": (9, 283, 2)}
rb = Rbf.load(sys.argv[1])
for p in sys.argv[3:]:
    if p in OUT_USED: rb.set_bit(*OUT_USED[p], 0)
rb.fix_crcs(); rb.save(sys.argv[2])
