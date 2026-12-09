#!/usr/bin/env python3
"""Accept horizontal hops from tools/row_horiz.py results (work/rhn_<xs>_<ys>_<xd>_<yd>_<sn>/result.json).
Same rules as tools/natiso_accept.py, keyed by ABSOLUTE source and dest column (column pitches differ:
CB 37->38 = 39 frames, 38->39 = 35) and the dest-relative chain:
  clean  = code minus top-periphery pin routes (lin < row 33), (19,-2)/(21,-1)
  core   = intersection over >= 3 dest rows; leave-one-out (any n-1 rows give the same core)
  guard  = no core bit present in >= 40 % of all results at its dest LAB at every row (population = every
           source column/slot into that dest LAB, incl. the 2..3-column R4 specimens)
  residue= every row's leftover bits near the dest LAB or the source LAB must be common (>= 25 % of that
           dest LAB's results), else split by dest-row parity (each half >= 2 rows)
  nonempty; a chain through R4 must also have a bit outside the dest LAB's line-select frames (driver).
  Never mixes QFAST and default results (QFAST results are skipped unless RH_QFAST=1, then only those).
Output: fuzz/row_horiz_<XD>.json [{chain, x (dest col), xs, phase, rows, bits, validated, method}]
usage: python3 tools/row_horiz_accept.py 38
"""
import os, sys, glob, json, collections
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, R + "/tools")
from wire_harvest import LIN
XD = int(sys.argv[1]) if len(sys.argv) > 1 else 38
G = json.load(open(R + "/fuzz/lab_grid.json")); RW = {int(k): tuple(v) for k, v in G["row"].items()}
CB = {int(k): v for k, v in G["col"].items()}
ART = {(19, -2), (21, -1)}
# column 40: (13,-3)(15,-4) are set in ALL 64 natural builds into (40,y) from both sides (sources 39 and 41, every
# slot/line), below the dest LAB rows; the remainder equals the column-independent direct-link codes (2026-12-03)
ART |= {40: {(13, -3), (15, -4)}, 41: {(13, -3), (15, -4)}}.get(XD, set())   # 41: same in all 16 builds (6k, 2026-12-09)
TOP = LIN(*RW[max(RW)])
QF = bool(os.environ.get("RH_QFAST"))
res = []
for p in glob.glob(f"{R}/work/rhn_*_*_{XD}_*_*/result.json"):
    r = json.load(open(p))
    if r["xd"] != XD or bool(r.get("qfast")) != QF:
        continue
    if r["chain"] and r["code"] is not None and r["chain"][0][0] == "LE_BUFFER" and r["chain"][-1][0] == "LOCAL_INTERCONNECT":
        r["L0"] = LIN(*RW[r["yd"]]); res.append(r)
n = collections.Counter(r["yd"] for r in res)
cnt = collections.defaultdict(collections.Counter)
for r in res:
    for b in map(tuple, r["code"]):
        cnt[r["yd"]][b] += 1
clean = lambda r: frozenset(b for b in map(tuple, r["code"]) if b not in ART and b[1] + r["L0"] >= TOP)
groups = collections.defaultdict(list)
for r in res:
    groups[(r["xs"], json.dumps(r["chain"]))].append(r)
def local(b, xs):                                 # near the dest LAB or the source column, within +-6 rows
    return abs(b[1]) <= 420 and (-22 <= b[0] <= 25 or -22 <= b[0] - (CB[xs] - CB[XD]) <= 25)
common = lambda y, b: cnt[y][b] >= 0.25 * n[y]
def try_group(o, xs, chain):
    yds = sorted({r["yd"] for r in o})
    core = frozenset.intersection(*[clean(r) for r in o])
    if not core:
        return None, "empty core"
    # LOO: the core of any n-1 rows may only add bits that are row-common artefacts (>= 40 % of all results
    # at every row where they occur, e.g. (23,-2)/(25,-1) into column 37, absent at row 29 only)
    rowcommon = lambda b: all(cnt[y][b] >= 0.4 * n[y] for y in yds if cnt[y][b])
    if len(yds) >= 3 and any(not all(rowcommon(b) for b in frozenset.intersection(*[clean(r) for r in o if r["yd"] != y]) - core)
                             for y in yds):
        return None, "leave-one-out"
    if any(all(cnt[y][b] >= 0.4 * n[y] for y in yds) for b in core):
        return None, "artefact guard"
    if any(h[0] in ("R4", "C4") for h in chain) and all(-20 <= b[0] <= -12 and abs(b[1]) <= 70 for b in core):
        return None, "no driver part"
    for r in o:
        if [b for b in clean(r) - core if local(b, xs) and not common(r["yd"], b)]:
            return None, "unexplained local residue"
    return core, None
acc, rej, why_ = [], collections.Counter(), {}
for (xs, ch), o in groups.items():
    chain = json.loads(ch); yds = sorted({r["yd"] for r in o})
    base = {"chain": chain, "x": XD, "xs": xs, "validated": True}
    if len(yds) < 3:
        rej["< 3 rows"] += 1; continue
    core, why = try_group(o, xs, chain)
    if core is not None:
        acc.append(dict(base, phase=None, rows=yds, bits=sorted(map(list, core)), method="natiso-core-h")); continue
    halves = {par: [r for r in o if r["yd"] % 2 == par] for par in (0, 1)}
    res2 = {par: try_group(h, xs, chain) if len({r["yd"] for r in h}) >= 2 else (None, "< 2 rows") for par, h in halves.items()}
    if all(c is not None for c, _ in res2.values()):
        for par, (c, _) in res2.items():
            for ph in (par, par + 2):
                acc.append(dict(base, phase=ph, rows=sorted({r["yd"] for r in halves[par]}), bits=sorted(map(list, c)),
                                method="natiso-core-h-parity"))
        rej["accepted by parity"] += 1; continue
    rej[why] += 1; why_[(xs, ch)] = why
print(f"dest col {XD}: results {len(res)}, chains {len(groups)}: entries {len(acc)}; rejected/notes {dict(rej)}")
for (xs, ch), w in sorted(why_.items()):
    print("  rejected", xs, ch, w)
# R4 chains (2026-12-01): parity-dependent driver codes seen (e.g. (-58,20) at even, (-58,16) at odd rows) -> like
# C4: phase-free only if all 4 dest-row phases were measured, else one entry per measured phase; phase entries keep
# only rows of their own phase (dropped if none)
acc2 = []
for a in acc:
    if any(h[0] == "R4" for h in a["chain"]):
        ph4 = {y % 4 for y in a["rows"]}
        if a["phase"] is None and len(ph4) < 4:
            acc2 += [dict(a, phase=ph, rows=[y for y in a["rows"] if y % 4 == ph], method=a["method"] + "-phase") for ph in sorted(ph4)]
            continue
        if a["phase"] is not None:
            r = [y for y in a["rows"] if y % 4 == a["phase"]]
            if r:
                acc2.append(dict(a, rows=r))
            continue
    acc2.append(a)
acc = acc2
# R4 entries with ONE line-select bit (dest band db 0..69 in the dest line-select frames -20..-12 / 13..16) are
# suspect (partner bit probably row-dependent, as column-38 chain A) -> unvalidated
for a in acc:
    if any(h[0] == "R4" for h in a["chain"]):
        if len([b for b in a["bits"] if 0 <= b[1] < 70 and (-20 <= b[0] <= -12 or 13 <= b[0] <= 16)]) == 1:
            a["validated"] = False; a["suspect"] = "one line-select bit"

p = f"{R}/fuzz/row_horiz_{XD}.json"
prev = json.load(open(p)) if os.path.exists(p) else []
keep = [e for e in prev if not e.get("method", "").startswith("natiso-core-h")]   # hand entries (board notes) kept
# entries with a board note are never dropped by a recompute (2026-12-01: adding R4 specimens shifted the row-common
# statistics and the first rerun lost all 39->38 direct links, incl. the board-proven I24 -> line 12)
_acck = {(a["xs"], json.dumps(a["chain"])) for a in acc}
keep += [e for e in prev if e.get("method", "").startswith("natiso-core-h") and "board" in e
         and (e["xs"], json.dumps(e["chain"])) not in _acck]
ka = {(e["xs"], json.dumps(e["chain"])) for e in acc}
for e in prev:                                  # carry board notes over to recomputed entries
    for a in acc:
        if (a["xs"], a["chain"], a["phase"]) == (e["xs"], e["chain"], e["phase"]) and "board" in e:
            a["board"] = e["board"]
            if "FAIL" in e["board"]:
                a["validated"] = False
json.dump(acc + [e for e in keep if (e["xs"], json.dumps(e["chain"])) not in ka], open(p, "w"), indent=0)
print("written", p, len(acc), "entries")
