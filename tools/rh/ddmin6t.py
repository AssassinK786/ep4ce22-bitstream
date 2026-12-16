#!/usr/bin/env python3
"""6t (from ddmin6r.py): delta-debug the bits that turn our own lq_t21 (FAIL) into a passing bitstream (towards lq_h4 = Quartus-routing + 39 bits, PASS).
usage: TAG=name ddmin6t.py BASE TARGET UNITMODE   (BASE/TARGET = work/<name>_open.rbf stems; UNITMODE = frame | bit)
Units = groups of differing bits (by frame for the first pass, single bits afterwards when started from work/logs/6t_{TAG}_cur.json).
Candidate = BASE with the union of the units copied from TARGET (CRCs fixed). Every board session = echo4 baseline, <= BATCH candidates, echo4."""
import json,sys,os,subprocess
os.chdir(os.path.expanduser("~/fpga-projects/cyc4re")); sys.path.insert(0,"tools")
from rbf import Rbf,F0,FLEN
base,target,mode=sys.argv[1:4]
TAG=os.environ["TAG"]   # 6t: one state per experiment (cur, cache, logs, rbf names)
BATCH=int(os.environ.get("BATCH","5"))
B=Rbf.load(f"work/{base}_open.rbf").d; T=Rbf.load(f"work/{target}_open.rbf").d
def diffbits():
    out=[]
    for i in range(F0,len(T)):
        f,bb=divmod(i-F0,FLEN)
        if 1<=bb<=295:
            for k in range(8):
                if (B[i]^T[i])>>k&1: out.append((f,bb,k))
    return out
CUR=f"work/logs/6t_{TAG}_cur.json"
if os.path.exists(CUR) and os.environ.get("RESUME"): bits=[tuple(x) for x in json.load(open(CUR))]
else: bits=diffbits()
if mode=="frame":
    fr=sorted({b[0] for b in bits}); units=[[b for b in bits if b[0]==f] for f in fr]
elif mode=="func":     # unit 0 = lane-3 (row 20 clock/rowclk region) bits, unit 1 = lane-0 bytes 175..190 (row 31/33 bits), then one unit per frame for the rest
    k3=[b for b in bits if b[2]==3]; k0=[b for b in bits if b[2]==0 and 175<=b[1]<=190]
    rest=[b for b in bits if b not in k3 and b not in k0]
    units=[k3,k0]+[[b for b in rest if b[0]==f] for f in sorted({b[0] for b in rest})]
elif mode=="rest":     # single bits, k3 / k0 groups excluded (6r: they are not needed)
    k3=[b for b in bits if b[2]==3]; k0=[b for b in bits if b[2]==0 and 175<=b[1]<=190]
    units=[[b] for b in bits if b not in k3 and b not in k0]
else:
    units=[[b] for b in bits]
CACHE=f"work/logs/6t_{TAG}_cache.json"
cache=json.load(open(CACHE)) if os.path.exists(CACHE) else {}
rnd=int(os.environ.get("RND","0"))
def key(us): return base+"|"+mode+"|"+",".join(str(b) for b in sorted(b for u in us for b in units[u]))
def build(us,name):
    m=Rbf.load(f"work/{base}_open.rbf")
    for u in us:
        for f,bb,k in units[u]:
            o=F0+FLEN*f+bb; m.d[o]=(m.d[o]&~(1<<k))|(T[o]&(1<<k))
    m.fix_crcs(); m.save(f"work/{name}_open.rbf")
def test_many(cands):
    global rnd
    todo=[c for c in cands if key(c) not in cache]
    for s in range(0,len(todo),BATCH):
        sub=todo[s:s+BATCH]; rnd+=1; names=[]
        for i,c in enumerate(sub): n=f"t6{TAG}_{rnd}_{i}"; build(c,n); names.append(n)
        open("work/aux/ldd6t.txt","w").write("\n".join(names)+"\n")
        log=f"work/logs/6t_{TAG}_dd_{rnd}.txt"
        subprocess.run(["work/aux/board6p.sh","work/aux/ldd6t.txt",log])
        txt=open(log).read().splitlines()
        eb=[l for l in txt if l.startswith("echo4")]
        bok=len(eb)==2 and all(l.count("received 518 mismatched-blocks 0")>=2 for l in eb)   # one repeat may catch a stray serial byte (519 received)
        if not bok: sys.exit(f"INVALID batch {log}")
        for n,c in zip(names,sub):
            l=[x for x in txt if x.startswith(n+" ")]
            ok=bool(l) and l[0].count("received 518 mismatched-blocks 0")>=2
            cache[key(c)]=ok; print("round",rnd,n,"units",len(c),"bits",sum(len(units[u]) for u in c),"PASS" if ok else "FAIL",flush=True)
        json.dump(cache,open(CACHE,"w"))
    return [cache[key(c)] for c in cands]
cur=list(range(len(units))); n=2
print("units",len(units),"bits",len(bits),flush=True)
print("units",len(units),"bits",len(bits),flush=True)
if os.environ.get("ROWSPLIT"):     # probe: bits by approximate row (33 - lin/70) below / at-or-above R
    R_=float(os.environ["ROWSPLIT"]); rw=lambda b:33-(b[2]*294+295-b[1])/70
    P=[[i for i,u in enumerate(units) if rw(u[0])<R_],[i for i,u in enumerate(units) if rw(u[0])>=R_]]
    _r=test_many(P); print("rowsplit",[len(x) for x in P],_r,flush=True)
    if _r[0]: cur=P[0]
if os.environ.get("PROBE"):
    P=[[0],[1],[0,1],list(range(2,len(units))),cur]
    print("probe",test_many(P),flush=True)
while len(cur)>=2:
    n=min(n,len(cur))
    chunks=[cur[i*len(cur)//n:(i+1)*len(cur)//n] for i in range(n)]
    cands=[c for c in chunks if c]+([[x for x in cur if x not in ch] for ch in chunks] if n>2 else [])
    res=test_many(cands)
    hit=[(len(c),c) for c,r in zip(cands,res) if r]
    json.dump([b for u in cur for b in units[u]],open(CUR,"w"))
    if hit:
        cur=min(hit)[1]; n=2 if cur in chunks else max(n-1,2)
        print("reduced to",len(cur),"units",sum(len(units[u]) for u in cur),"bits",flush=True)
        continue
    if n>=len(cur): break
    n=min(len(cur),2*n)
final=[b for u in cur for b in units[u]]
json.dump(final,open(f"work/logs/6t_{TAG}_min_{mode}.json","w")); print("MIN",len(final),sorted(final),flush=True)
