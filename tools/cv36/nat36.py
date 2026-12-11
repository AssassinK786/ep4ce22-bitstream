#!/usr/bin/env python3
"""6n: natiso run for a new column (default 36) with the Quartus gate built in (process names, < 2 heavy jobs before every Quartus call).
usage: X=36 J=2 DROWS=29,30,31,32 NDY=-2,-1,1,2 SNS=0,4,8,12,16,20,24,28 [DEADLINE=epoch] tools/cv36/nat36.py
Job order: slot-major (so an early stop still has every row). Results work/cvn_<X>_<ys>_<yd>_<sn>/result.json (cached). Stop file work/.stop_nat36."""
import os, sys, time, subprocess, threading
os.nice(19)
R0 = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); os.chdir(R0)
X = os.environ.get("X", "36")
sys.argv = ["col_vert.py", "natiso", X]
sys.path.insert(0, "tools")
import col_vert as cv, concurrent.futures as cf
GATE = r"ps -eo comm= | grep -cxE 'ngspice|quartus_map|quartus_fit|quartus_asm|quartus_sta|quartus_sh|quartus_cdb|openroad|vivado|nextpnr-xilinx|ld-linux-x86-64|klayout'"
lock = threading.Lock(); real = subprocess.run
DEAD = float(os.environ.get("DEADLINE", "0"))
class Stop(Exception): pass
def gated(argv, *a, **k):
    if isinstance(argv, list) and ("qcompile" in argv[0] or "quartus_" in argv[0]):
        while True:
            if os.path.exists("work/.stop_nat36") or (DEAD and time.time() > DEAD): raise Stop()
            with lock:
                if int(real(GATE, shell=True, capture_output=True, text=True).stdout) < 2 and int(real("free -m | awk '$1==\"Mem:\"{print $7}'", shell=True, capture_output=True, text=True).stdout) > 1500:
                    p = subprocess.Popen(argv, **{kk: v for kk, v in k.items() if kk in ("cwd",)}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    time.sleep(4); break
            time.sleep(1)
        o, e = p.communicate()
        return subprocess.CompletedProcess(argv, p.returncode, o, e)
    return real(argv, *a, **k)
cv.subprocess.run = gated
DROWS = [int(v) for v in os.environ.get("DROWS", "29,30,31,32").split(",")]
DYS = [int(v) for v in os.environ.get("NDY", "-2,-1,1,2").split(",")]
SNS = [int(v) for v in os.environ.get("SNS", ",".join(str(v) for v in range(0, 32, 2))).split(",")]
YLO, YHI = int(os.environ.get("YLO", "29")), int(os.environ.get("YHI", "32"))
jobs = [(yd + dy, yd, sn) for sn in SNS for yd in DROWS for dy in DYS if (int(X), yd + dy) in cv.LEG and YLO <= yd + dy <= YHI]
print("designs", len(jobs), flush=True)
def run(j):
    try: r = cv.nat_iso(*j)
    except Stop: return None
    print(r["ys"], r["yd"], r["sn"], r["chain"], None if r["code"] is None else len(r["code"]), time.strftime("%H:%M:%S"), flush=True)
with cf.ThreadPoolExecutor(int(os.environ.get("J", "2"))) as ex:
    list(ex.map(run, jobs))
