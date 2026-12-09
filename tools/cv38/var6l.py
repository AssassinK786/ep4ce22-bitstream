#!/usr/bin/env python3
"""6l: build bit variants from a spec: tools/cv38/var6l.py NAME IDX ROW KIND [ARGS]
KIND swap:<f,y>:<f2,y2> (entry bits with one bit replaced) | raw:<yd>:<sn>[:drop] (cleaned natiso code of work/cvn_38_<ys>_<yd>_<sn>, minus bits in drop list) | json:<bits>"""
import os, sys, json, glob, subprocess
R0 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); os.chdir(R0); sys.path.insert(0, "tools")
name, idx, row, kind = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
d = json.load(open("work/cv38_bak/col_vert_38.json")); e = d[idx]
def clean(yd, sn):
    from wire_harvest import LIN
    G = json.load(open("fuzz/lab_grid.json")); RW = {int(k): tuple(v) for k, v in G["row"].items()}
    TOP = LIN(*RW[max(RW)]); L0 = LIN(*RW[yd]); ART = {(19, -2), (21, -1)}
    r = json.load(open(glob.glob(f"work/cvn_38_{yd + e['chain'][0][2]}_{yd}_{sn}/result.json")[0]))
    assert r["chain"] == e["chain"], (r["chain"], e["chain"])
    return sorted([list(b) for b in map(tuple, r["code"]) if b not in ART and b[1] + L0 >= TOP])
def cvi(yd):
    from wire_harvest import LIN
    G = json.load(open("fuzz/lab_grid.json")); RW = {int(k): tuple(v) for k, v in G["row"].items()}
    TOP = LIN(*RW[max(RW)]); L0 = LIN(*RW[yd]); ART = {(19, -2), (21, -1)}
    tag = f"work/cvi_38_{yd}_" + "_".join(f"{h[0][:2]}{h[1]}{h[2]}{h[3]}" for h in e["chain"]).replace("-", "m")
    return sorted([list(b) for b in map(tuple, json.load(open(tag + "/code.json"))) if b not in ART and b[1] + L0 >= TOP])
if kind.startswith("cvi"): bits = cvi(int(kind.split(":")[1]))
elif kind.startswith("swap"):
    a, b = [json.loads("[" + s + "]") for s in kind.split(":")[1:3]]; bits = [b if x == a else x for x in e["bits"]]; assert a in e["bits"]
elif kind.startswith("raw"):
    p = kind.split(":"); bits = clean(int(p[1]), int(p[2]))
    if len(p) > 3 and p[3]: bits = [x for x in bits if x not in json.loads(p[3])]
else: bits = json.loads(kind[5:])
var = os.environ.get("VAR", "R")
print(name, json.dumps(bits))
sys.exit(subprocess.run(["python3", "tools/cv38/run6l.py", name, str(idx), var, row, json.dumps(bits)]).returncode)
