#!/usr/bin/env python3
"""6l: build column-38 bit variants. usage: tools/cv38/run6l.py NAME IDX R|Z ROW BITSJSON|-   (- = entry's own bits)
Same slot loop and chain-node check as all.sh. Quartus is only needed for a LAB set without a clock tree file:
then waits until fewer than 2 heavy jobs run (gate), exactly like all.sh."""
import os, sys, subprocess, time, json
R0 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); os.chdir(R0)
name, idx, var, row, bits = sys.argv[1:6]
GATE = r"ps -eo comm= | grep -cxE 'ngspice|quartus_map|quartus_fit|quartus_asm|quartus_sta|quartus_sh|quartus_cdb|openroad|vivado|nextpnr-xilinx|ld-linux-x86-64|klayout'"
if os.path.exists(f"work/{name}_open.rbf"): print(name, "exists"); sys.exit()
env0 = dict(os.environ)
if bits != "-": env0["CV_BITS"] = bits
r = subprocess.run(["python3", "tools/cv38/build.py", name, idx, var, row], env=dict(env0, DRY="1"), capture_output=True, text=True)
labs = [l for l in r.stdout.splitlines() if l.startswith("LABS")][0].split()[1]
ln = "L" + "_".join(p.replace(",", "x") for p in labs.split(":"))
need_q = sorted(tuple(map(int, t.split(","))) for t in labs.split(":")) != [(38, 30), (38, 31), (38, 32)] and not (os.path.exists(f"fuzz/clock_tree_{ln}.json") and os.path.exists(f"fuzz/clock_tree_{ln}.clk.json"))
print(name, "labs", labs, "needs Quartus" if need_q else "tree exists", flush=True)
cl = os.environ.get("CLIST", "14 12 6 20 22 free nod").split()
for cs in cl:
    if need_q:
        while int(subprocess.run(GATE, shell=True, capture_output=True, text=True).stdout) >= 2: time.sleep(20)
    env = dict(env0, CSLOT=cs)
    with open(f"work/{name}.build.log", "w") as f:
        subprocess.run(["python3", "tools/cv38/build.py", name, idx, var, row], env=env, stdout=f, stderr=subprocess.STDOUT)
    if not os.path.exists(f"work/{name}_open.rbf"): continue
    if var == "Z": break
    open("work/.chk1.txt", "w").write(f"{name} {idx} {var} {row}\n")
    if "bad = 0" in subprocess.run(["python3", "tools/cv38/check.py", "work/.chk1.txt"], capture_output=True, text=True).stdout: break
    os.remove(f"work/{name}_open.rbf")
print(name, "built" if os.path.exists(f"work/{name}_open.rbf") else "FAILED", "slot", cs)
