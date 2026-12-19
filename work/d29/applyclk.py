#!/usr/bin/env python3
"""applyclk.py IN.rbf OUT.rbf G x,y [x,y ...] [--clear-tree TREEFILE]: write the D29 clock-model bits (tools/clockmodel.py) for global G and
the clocked LABs into IN; with --clear-tree, first reset that measured tree file's positions to the IO-less default of an unclocked device
(value from work/d29/io_none? no: from the model's 'unused' state = bit cleared unless the model sets it)."""
import sys, os, json
R = os.path.expanduser("~/fpga-projects/cyc4re"); sys.path.insert(0, R + "/tools")
import clockmodel as C
from rbf import Rbf
a = sys.argv[1:]; tree = None
if "--clear-tree" in a: k = a.index("--clear-tree"); tree = a[k + 1]; a = a[:k] + a[k + 2:]
rb = Rbf.load(a[0]); g = int(a[2]); labs = {tuple(map(int, s.split(","))) for s in a[3:]}
E_ = C.entries(g, labs) + [("cram", 1210, 3, 7, 1)]
n = 0
if tree:
    mp = {e[1:4] for e in E_}
    for t in json.load(open(R + "/fuzz/" + tree)).values():
        for e in t:
            if e[0] == "cram" and tuple(e[1:4]) not in mp and rb.get_bit(*e[1:4]): rb.set_bit(*e[1:4], 0); n += 1
for e in E_:
    if rb.get_bit(*e[1:4]) != e[4]: rb.set_bit(*e[1:4], e[4]); n += 1
rb.fix_crcs(); rb.save(a[1]); print("clock model bits written/changed:", n, "positions", len(E_))
