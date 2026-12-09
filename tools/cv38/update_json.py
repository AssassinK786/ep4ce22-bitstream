#!/usr/bin/env python3
"""apply board results: update_json.py jobs.txt board.log [more pairs...]; writes col_vert_38.json to fuzz/, work/cv38_bak/, work/bak6j/fuzz/.
PASS (3x rc0, 518 bytes, 0 mismatched blocks) -> validated True + board PASS + note6j; FAIL -> stays unvalidated with board FAIL note."""
import json, sys, os, re
os.chdir(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
P = ["work/cv38_bak/col_vert_38.json", "fuzz/col_vert_38.json", "work/bak6j/fuzz/col_vert_38.json"]
d = json.load(open(P[0]))
args = sys.argv[1:]; npass = nfail = 0; zres = {}
for jobs, log in zip(args[::2], args[1::2]):
    jm = {l.split()[0]: l.split() for l in open(jobs) if l.strip()}
    for l in open(log):
        m = re.match(r"(cv38_\S+) ([0-9a-f]{8}) (.*)", l)
        if not m or m.group(1) not in jm: continue
        n, sha, rest = m.groups(); _, i, v, row = jm[n]; i, row = int(i), int(row)
        ok = len(re.findall(r"rc0\(received 518 mismatched-blocks 0\)", rest)) == 3
        if v == "Z": zres[n] = ok; continue
        e = d[i]; S = row + e["chain"][0][2]
        meth = ("byte-stream: D11 pin reg (38,32) -> proven I30 down / I1 up links -> source b (38,%d) slot N%d -> chain under test -> c (38,%d) -> d -> proven I1 up links -> C11 pin reg; dest row %d" %
                (S, e["chain"][0][3] if e["chain"][0][3] % 2 == 0 else e["chain"][0][3] - 1, row, row))
        if ok:
            e["validated"] = True; npass += 1
            e["board"] = f"PASS 2026-12-08 {n} ({sha}) 3x518 bytes, 0 mismatched blocks"
            note = "6j: " + meth + "; row-phase code of rows " + str(e["rows"])
            if e.get("suspect"): note += "; was suspect: " + str(e.pop("suspect"))
            e["note6j"] = note
        else:
            nfail += 1
            e["board"] = f"FAIL 2026-12-08 {n} ({sha}) {rest.strip()[:160]}"
            e["note6j"] = "6j: " + meth + "; board FAIL, entry stays unvalidated"
json.dump(d, open(P[0], "w"), indent=0)
for p in P[1:]: json.dump(d, open(p, "w"), indent=0)
print("pass", npass, "fail", nfail, "Z:", {k: ("PASS(!)" if v else "FAIL ok") for k, v in zres.items()}, "validated", sum(e["validated"] for e in d), "board PASS", sum(str(e.get("board", "")).startswith("PASS") for e in d))
