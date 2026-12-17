#!/usr/bin/env python3
"""Automatic multi-column open flow: pick a LAB set, get its clock tree, place + route + emit, check.
No pinned placement: the LAB set is chosen here, everything inside it by pnr.py's annealer.

  python3 tools/pnr/auto.py design.v NAME [--pins F --bundle out31] [--proven | --validated] [--max-labs 6] [--cols 36,40]
      [--oneway [--rows 28,33] [--min-labs 3] [--max-cands 60] [--no-proven-sets]] [--feedthru K]

Hop tables: --proven (default) = PNR_PROVEN_ONLY (board-PASS entries at their proven dest-row phase, rows 25..33;
vertical direct links I1/I30 in column 38 only); --validated = PNR_VALIDATED_ONLY.
LAB sets: first the board-proven clock-tree sets of fuzz/proven_trees.json (smallest first), then sets grown
from the LED LAB (38,31) along the hop graph (REACH, both directions required for each added LAB). A set
without a tree file gets one by tools/clk_rows.py lset (Quartus, one job) and its clock lines are read from the
tree build's back-annotated .rcf (one more Quartus run), cached in fuzz/clock_tree_<L>.clk.json.
After emit: tools/tree_gap.py + re-emit; checks: spine frames = tree build, no datac on arithmetic LEs,
inter-LAB hops listed; simcheck2 (SIMN cycles, default 20000); qcheck2 with --qcheck."""
import os, sys, re, json, glob, subprocess, itertools, collections
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, R + "/tools")
from rbf import F0, FLEN
Q = os.path.expanduser("~/altera/13.1/quartus/bin")
args = [a for a in sys.argv[1:] if not a.startswith("--")]
flag = lambda f: f in sys.argv
opt = lambda f, d=None: sys.argv[sys.argv.index(f) + 1] if f in sys.argv else d
vfile, name = args[0], args[1]
extra = [a for a in sys.argv[1:] if a in ("--pins", "--bundle")]
pnr_args = []
for f in ("--pins", "--bundle", "--place", "--seed"):   # --place: optional pinning of single registers (e.g. hop sources)
    if flag(f):
        pnr_args += [f, opt(f)]
MODE = {"PNR_VALIDATED_ONLY": "1"} if flag("--validated") else {"PNR_PROVEN_ONLY": "1", "PNR_VALIDATED_ONLY": "1"}
BASE = dict(os.environ, PNR_HORIZ="1", PNR_CHAIN_SHUFFLE="1", **MODE)
if flag("--feedthru"):                        # --feedthru K: up to K combinational feed-through LEs (pnr PNR_FEEDTHRU)
    BASE["PNR_FEEDTHRU"] = opt("--feedthru")
if not flag("--pins"):
    BASE["PNR_NO_IO_RESERVE"] = "1"
LED = (38, 31)


def lname(labs):
    return "L" + "_".join(f"{x}x{y}" for x, y in labs)


def tree_for(labs):
    """(tree file name under fuzz/, tree build dir) for this ordered LAB list; builds it if missing."""
    if sorted(labs) == [(38, 30), (38, 31), (38, 32)]:
        return "clock_tree_pnr.json", None
    ln = lname(labs)
    t, d = f"clock_tree_{ln}.json", f"{R}/work/vt_tree_s0_{ln}_R8"
    if not os.path.exists(f"{R}/fuzz/{t}"):
        print("auto: building clock tree", ln, flush=True)
        subprocess.run(["python3", R + "/tools/clk_rows.py", "lset", ",".join(f"{x}:{y}" for x, y in labs)],
                       env=dict(os.environ, J="1"), check=True, capture_output=True)
    return t, d


def clklines(labs, d):
    """LAB -> clock line Quartus uses in the tree build (I5 default); cached."""
    if d is None:
        return {}
    cf = f"{R}/fuzz/clock_tree_{lname(labs)}.clk.json"
    if os.path.exists(cf) or d == "cached":
        return {tuple(map(int, k.split(","))): v for k, v in json.load(open(cf)).items()}
    s = f"{R}/work/auto_clk_{lname(labs)}"
    subprocess.run(["rm", "-rf", s]); subprocess.run(["cp", "-r", d, s])
    subprocess.run([R + "/tools/qcompile.sh", s], capture_output=True)
    subprocess.run([Q + "/quartus_cdb", "top", "--back_annotate=routing"], cwd=s, capture_output=True)
    out = {}
    for x, y, i in re.findall(r"BLK_CLK_BUF:X(\d+)Y(\d+)S0I(\d+)", open(s + "/top.rcf").read()):
        out[f"{x},{y}"] = int(i)
    json.dump(out, open(cf, "w"))
    subprocess.run(["rm", "-rf", s])
    return {tuple(map(int, k.split(","))): v for k, v in out.items()}


def reach_graph():
    env = dict(BASE)
    code = ("import sys,json;sys.argv=['x'];sys.path.insert(0,%r);import pnr;"
            "print(json.dumps([[list(k[0]),list(k[1])] for k in pnr.REACH]))" % (R + "/tools/pnr"))
    out = subprocess.run(["python3", "-c", code], env=env, capture_output=True, text=True).stdout
    return {(tuple(a), tuple(b)) for a, b in json.loads(out.strip().splitlines()[-1])}


def candidates(maxl):
    proven = json.load(open(f"{R}/fuzz/proven_trees.json"))
    seen = []
    for e in sorted(proven, key=lambda e: len(e["labs"])):
        seen.append([tuple(l) for l in e["labs"]])
    E = reach_graph()
    adj = lambda a, b: (a, b) in E and (b, a) in E or (a[0] == b[0] == 38 and abs(a[1] - b[1]) == 1)
    # --cols X0,X1: column range of grown sets (default 36,40 = the column-38-centred behaviour); hops into any
    # destination column come from its own fuzz/row_horiz_<x>.json table (pnr.py loads them all)
    x0, x1 = map(int, opt("--cols", "36,40").split(","))
    pool = sorted({l for e in E for l in e if x0 <= l[0] <= x1 and 28 <= l[1] <= 33})
    if flag("--oneway"):
        return seen * (not flag("--no-proven-sets")) + grown_oneway(E, maxl)
    grown = []
    for k in range(3, maxl + 1):
        for comb in itertools.combinations([p for p in pool if p != LED], k - 1):
            s = [LED] + list(comb)
            # connected via two-way hops (any net may need either direction), tree order: LED LAB last like proven sets
            comp, todo = {LED}, [LED]
            while todo:
                a = todo.pop()
                for b in s:
                    if b not in comp and adj(a, b):
                        comp.add(b); todo.append(b)
            if len(comp) == k:
                grown.append(sorted(s, key=lambda t: (t[0] != 38, -t[1])))
    return seen + sorted(grown, key=len)


def grown_oneway(E, maxl):
    """--oneway: LAB sets grown over columns --cols, rows --rows (default 28,33), sizes --min-labs..maxl. A LAB may
    join if the set has a DIRECTED hop path from it to the LED LAB or from the LED LAB to it (so pure source columns
    such as 36, which has no proven hop back, can join; the placer decides whether the design's nets fit).
    Sets are enumerated as connected (undirected hop graph) subsets containing the LED LAB, then ranked: fewest LABs
    outside board-proven trees, then fewest columns, then smallest row span; at most --max-cands are tried."""
    x0, x1 = map(int, opt("--cols", "36,40").split(","))
    y0, y1 = map(int, opt("--rows", "28,33").split(","))
    kmin = int(opt("--min-labs", "3"))
    ok = lambda l: x0 <= l[0] <= x1 and y0 <= l[1] <= y1
    D = {(a, b) for a, b in E if ok(a) and ok(b)}
    for x in range(x0, x1 + 1):             # column 38 vertical direct links (I1 up / I30 down), as in pnr's cost
        if x == 38:
            D |= {((38, y), (38, y + 1)) for y in range(y0, y1)} | {((38, y + 1), (38, y)) for y in range(y0, y1)}
    nb = collections.defaultdict(set)
    for a, b in D:
        nb[a].add(b); nb[b].add(a)
    inproven = {tuple(l) for e in json.load(open(f"{R}/fuzz/proven_trees.json")) for l in e["labs"]}
    out, seen_s = [], set()
    def ext(s, front):
        if len(out) > 200000:
            return
        if len(s) >= kmin:
            out.append(frozenset(s))
        if len(s) == maxl:
            return
        for c in sorted(front):
            if c in s:
                continue
            s2 = s | {c}
            if frozenset(s2) in seen_s:
                continue
            seen_s.add(frozenset(s2))
            ext(s2, (front | nb[c]) - s2)
    ext({LED}, set(nb[LED]))
    def directed_ok(s):
        fw, todo = {LED}, [LED]
        while todo:
            a = todo.pop()
            for b in s:
                if b not in fw and (a, b) in D:
                    fw.add(b); todo.append(b)
        bw, todo = {LED}, [LED]
        while todo:
            a = todo.pop()
            for b in s:
                if b not in bw and (b, a) in D:
                    bw.add(b); todo.append(b)
        return fw | bw == set(s)
    sets = [s for s in set(out) if directed_ok(s)]
    sets.sort(key=lambda s: (len(s), len(s - inproven), len({l[0] for l in s}),
                             max(l[1] for l in s) - min(l[1] for l in s), sorted(s)))
    return [sorted(s, key=lambda t: (t[0] != 38, -t[1])) for s in sets[:int(opt("--max-cands", "60"))]]


def run(cmd, env):
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def checks(name, tree, d):
    a = open(f"{R}/work/{name}_open.rbf", "rb").read()
    res = {}
    if d:
        q = open(d + "/top.rbf", "rb").read()
        res["spine_diffs"] = [(f, b, k) for f in (1210, 1212, 1216, 1835, 1836, 1837) for b in range(1, 296)
                              for k in range(8) if (a[F0 + FLEN * f + b] ^ q[F0 + FLEN * f + b]) >> k & 1]
    p = json.load(open(f"{R}/work/{name}/pips.json")); j = json.load(open(f"{R}/work/{name}/pnr.json"))
    pos = {int(k): tuple(v) for k, v in j["placement"].items()}
    lab = lambda s: (m.groups() if (m := re.search(r"_X(\d+)_Y(\d+)", s)) else None)
    res["datac_arith"] = [b for _, b in p if b.endswith(".datac") and any(
        b.startswith("LCCOMB_X%d_Y%d_N%d." % pos[i]) for c in j["chains"] for i in c)]
    res["hops"] = [x for x in p if "CLK" not in x[0] and (lab(x[0]) != lab(x[1]) or x[0][:2] in ("C4", "R4"))
                   and "LCCOMB" not in x[1] and "IO" not in x[1][:3]]
    return res


def main():
    cands = ([[tuple(map(int, t.split(","))) for t in opt("--labs").split(":")]] if flag("--labs")
             else candidates(int(opt("--max-labs", "6"))))
    if os.environ.get("AUTO_DRY"):              # list the candidate LAB sets only
        for labs in cands:
            print(lname(labs))
        return
    for labs in cands:
        if os.environ.get("AUTO_LABS") and lname(labs) != os.environ["AUTO_LABS"]:
            continue
        # pnr first (clock lines from the cache if this set was measured, else I5); the tree (Quartus) only after
        # a successful placement; if its measured clock lines differ, place again with them
        cf = f"{R}/fuzz/clock_tree_{lname(labs)}.clk.json"
        cl = clklines(labs, None) if not os.path.exists(cf) else clklines(labs, "cached")
        cmd = ["python3", R + "/tools/pnr/pnr.py", vfile, name, "--labs", ":".join(f"{x},{y}" for x, y in labs)] + pnr_args
        mk = lambda cl: dict(BASE, PNR_CLKLINE=";".join(f"{x},{y}:{i}" for (x, y), i in cl.items() if i != 5))
        rc, out = run(cmd, mk(cl))
        last = out.strip().splitlines()[-1] if out.strip() else ""
        print("auto:", lname(labs), "->", last[:120], flush=True)
        if rc:
            continue
        tree, d = tree_for(labs)
        cl2 = clklines(labs, d)
        if {k: v for k, v in cl2.items() if v != 5} != {k: v for k, v in cl.items() if v != 5}:
            rc, out = run(cmd, mk(cl2))
            print("auto: re-placed with measured clock lines", cl2, "->", out.strip().splitlines()[-1][:100], flush=True)
            if rc:
                continue
        cl = cl2
        env = dict(mk(cl), TREE=tree)
        run(["python3", R + "/tools/pnr/emit.py", name], env)
        if d:
            _bn = opt("--bundle", "")
            run(["python3", R + "/tools/tree_gap.py", f"{R}/fuzz/{tree}", d, f"{R}/work/{name}_open.rbf"]
                + ([f"{R}/fuzz/" + {"m9k33": "m9k_rom33.json", "mul42": "mul42.json", "m9kgpio": "m9kgpio.json"}[_bn]] if _bn in ("m9k33", "mul42", "m9kgpio") else []), env)
            run(["python3", R + "/tools/pnr/emit.py", name], env)
        c = checks(name, tree, d)
        print("auto: tree", tree, "clklines", cl, "spine diffs", len(c.get("spine_diffs", [])),
              "datac on arith", len(c["datac_arith"]))
        print("auto: inter-LAB hops", c["hops"])
        for f_ in json.load(open(f"{R}/work/{name}/pnr.json")).get("feedthroughs", []):
            print("auto: feed-through", f_)
        _, s2 = run(["python3", R + "/tools/pnr/simcheck2.py", name, vfile, os.environ.get("SIMN", "20000")], env)
        print("auto:", s2.strip().splitlines()[-1] if s2.strip() else "simcheck2: no output")
        _, rb = run(["python3", R + "/tools/rbf.py", f"{R}/work/{name}_open.rbf"], env)
        print("auto:", rb.strip().splitlines()[-1])
        if flag("--qcheck"):
            _, qc = run(["python3", R + "/tools/pnr/qcheck2.py", name], env)
            print("auto: qcheck2", qc.strip().splitlines()[-1] if qc.strip() else "no output")
        json.dump({"labs": labs, "tree": tree, "env": {k: env[k] for k in ("TREE", "PNR_CLKLINE", *MODE, "PNR_HORIZ", *(["PNR_CORE"] if "PNR_CORE" in env else []), *(["PNR_FEEDTHRU"] if "PNR_FEEDTHRU" in env else []))}},
                  open(f"{R}/work/{name}/auto.json", "w"))
        return
    sys.exit("auto: no LAB set worked")


if __name__ == "__main__":
    main()
