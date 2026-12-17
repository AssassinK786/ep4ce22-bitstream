#!/usr/bin/env python3
"""6t: core bits of the single-row column-38 codes: the code without the bits that belong to the measuring design at that row.
A chain's real code = input mux of the local line (C4 -> LI) + driver mux of the C4 (LE buffer -> C4), so every real bit comes back in
other chains with the same (C4, LI) or the same (buffer, C4). usage: core_codes.py [--write]  (adds "core" to fuzz/col_vert_38.json)"""
import json, sys, os, collections
os.chdir(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
F = "fuzz/col_vert_38.json"; raw = open(F).read(); d = json.loads(raw)
V = [(i, e) for i, e in enumerate(d) if e.get("validated") is not False]
short = lambda e: len(e["bits"]) <= 5 and all(abs(b) <= 300 for _, b in e["bits"])
by = collections.defaultdict(list)
for i, e in V:
    if not short(e): by[(tuple(e["rows"]), e["chain"][0][2])].append(i)
res = {i: {tuple(b) for b in e["bits"]} for i, e in V}; art_all = collections.defaultdict(set)
for k, v in by.items():
    c = collections.Counter(b for i in v for b in res[i])
    if len(v) >= 4: art_all[k[0]] |= {b for b, m in c.items() if m >= .4 * len(v)}
for k, v in by.items():
    for i in v: res[i] -= art_all[k[0]]
GART = {(19, -282), (22, -282)}; res = {i: r - GART for i, r in res.items()}
key = lambda e: (tuple(h[3] for h in e["chain"][1:]), (e["chain"][0][3], e["chain"][1][3], e["chain"][1][2] - e["chain"][0][2]))
LI, DR = collections.defaultdict(list), collections.defaultdict(list)
for i, e in V: a, b = key(e); LI[a].append(i); DR[b].append(i)
out = {}; SH = {}; why = collections.Counter()
for i, e in V:
    if short(e): continue
    a, b = key(e); keep = {}
    for x in res[i]:
        n1 = sum(x in res[j] for j in LI[a] if j != i); n2 = sum(x in res[j] for j in DR[b] if j != i)
        if n1 or n2: keep[x] = "L" if n1 >= n2 else "D"
    # expected: (13..15, db) = line mux, (19..22, db) or the (-19..-15, db) pair = driver mux / C4 part
    li = [x for x in keep if x[0] in (13, 14, 15) and abs(x[1]) <= 100 or x[0] in (-19, -18, -17, -16, -15, -14) and x[1] > 0]
    dr = [x for x in keep if x[0] in (19, 20, 21, 22) or x[0] in (-19, -18, -17, -16, -15, -14) and x[1] < 0]
    drop = res[i] - set(li) - set(dr)
    ok = 1 <= len(li) <= 2 and len(dr) == 2
    why["ok" if ok else f"li{len(li)} dr{len(dr)}"] += 1
    if not ok:                                    # no second code to confirm it: accept the plain shape (line mux 1-2 bits + driver pair)
        r = [x for x in res[i] if not -12 <= x[0] <= 0]
        isl = lambda x: x[0] in (13, 14, 15) and 0 < x[1] < 70 or x[0] in (-19, -18, -17, -16, -15, -14, -13) and 0 < x[1] < 70
        li, dr = [x for x in r if isl(x)], [x for x in r if not isl(x)]
        # a two-bit pair belongs together: same or neighbouring position
        ok = 1 <= len(li) <= 2 and len(dr) == 2 and abs(dr[0][1] - dr[1][1]) <= 1 and abs(dr[0][1]) < 260 and (len(li) == 1 or abs(li[0][1] - li[1][1]) <= 1)
        why["shape" if ok else "no"] += 1; shape = ok
    else: shape = False
    if ok: out[i] = sorted(li + dr); SH[i] = shape
    elif "-v" in sys.argv: print(i, [h[3] for h in e["chain"]], e["rows"], "kept", sorted(keep), "residual", sorted(res[i]))
# second pass: the line-mux bits depend on the line alone (LIT, learned from clean codes); what is left must be one driver pair
LIT = collections.defaultdict(collections.Counter)
isl = lambda x: x[0] in (13, 14, 15) and 0 <= x[1] < 70 or x[0] in (-19, -18, -17, -16, -15, -14, -13) and 0 < x[1] < 70
for i, e in V:
    b = out.get(i, [tuple(x) for x in e["bits"]] if short(e) else [])
    for x in b:
        if isl(x): LIT[e["chain"][-1][3]][x] += 1
for i, e in V:
    if i in out or short(e): continue
    r = {x for x in res[i] if not -12 <= x[0] <= 0 and x not in GART}
    li = [x for x in r if isl(x) and LIT[e["chain"][-1][3]][x] >= 1]; dr = [x for x in r if not isl(x)]
    fr = [x for x in r if isl(x) and x not in li]
    a, b = key(e)
    if len(dr) > 2: dr = [x for x in dr if any(x in res[j] for j in DR[b] if j != i)]
    if 1 <= len(li) <= 2 and len(dr) == 2: out[i] = sorted(li + dr); why["pass2"] += 1
    elif "-v" in sys.argv: print("no core:", i, [h[3] for h in e["chain"]], e["rows"], "li", li, "dr", dr, "foreign", fr)
# third pass: the measuring design cannot use the same line, so EVERY bit of the full code at the line's own position is real, also
# when the same bit is an artefact elsewhere in that row (101 lost (13,16) that way and failed on the board)
POS = {}
for i, e in V:
    if short(e):
        for x in map(tuple, e["bits"]):
            if isl(x): POS.setdefault(e["chain"][-1][3], collections.Counter())[(x[0] > 0, x[1])] += 1
for l, c in LIT.items():
    for x, n in c.items(): POS.setdefault(l, collections.Counter())[(x[0] > 0, x[1])] += n
n3 = 0
for i in list(out):
    e = d[i]; c = POS[e["chain"][-1][3]]; (sg, t), _ = c.most_common(1)[0]
    ok_ = {t - 1, t, t + 1}                  # lines are 4 positions apart
    li = {x for x in map(tuple, e["bits"]) if isl(x) and (x[0] > 0) == sg and x[1] in ok_}
    new = sorted(li | {x for x in out[i] if not isl(x)})
    if new != out[i]: n3 += 1; "-v" in sys.argv and print("line bits", i, [h[3] for h in e["chain"]], out[i], "->", new)
    out[i] = new
print("line bits corrected:", n3)
# driver pair: position = base(buffer, C4) + 70 * (rows between the dest LAB and the C4's source LAB); report outliers
B = collections.defaultdict(collections.Counter)
dkey = lambda e: (e["chain"][0][3], e["chain"][1][3])
def base(i, e):
    b = out.get(i) or (e["bits"] if short(e) else None)
    return b and len(e["chain"]) == 3 and tuple(sorted((x[0], x[1] + 70 * e["chain"][0][2]) for x in map(tuple, b) if not isl(x) and x[0] not in range(-12, 1)))
for i, e in V:
    if base(i, e): B[dkey(e)][base(i, e)] += 1
print("driver outliers:", [(i, d[i]["chain"][0], base(i, d[i]), dict(B[dkey(d[i])])) for i, e in V if base(i, e) and len(B[dkey(e)]) > 1][:12])
print(len(out), "cores;", dict(why))
bad = [(i, j) for i in out for j, e in V if j != i and e["chain"] == d[i]["chain"] and e["phase"] == d[i]["phase"] and sorted(map(tuple, out.get(j, e["bits"] if short(e) else []))) not in ([], out[i])]
print("same chain and phase, different core:", [(i, j, out[i], out.get(j, d[j]["bits"])) for i, j in bad][:6])
if "--write" in sys.argv:
    for e in d: e.pop("core", None)
    for i, b in out.items(): d[i]["core"] = [list(x) for x in b]
    open(F, "w").write(json.dumps(d, indent=1) + ("\n" if raw.endswith("\n") else ""))
json.dump({str(i): b for i, b in out.items()}, open("work/cv38_core.json", "w"))
