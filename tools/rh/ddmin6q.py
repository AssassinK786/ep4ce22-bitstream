import json,sys,subprocess,os,re
sys.path.insert(0,"tools")
from rbf import Rbf,F0,FLEN
os.chdir(os.path.expanduser("~/fpga-projects/cyc4re"))
base="lq_c21"
ALL=sorted(tuple(x) for x in json.load(open(f"work/{base}_q/qcheck2_diff.json")))
def build(bits,name):
    mo=Rbf.load(f"work/{base}_q_open.rbf"); qd=Rbf.load(f"work/{base}_q/top.rbf")
    for f,bb,k in bits:
        o=F0+FLEN*f+bb; mo.d[o]=(mo.d[o]&~(1<<k))|(qd.d[o]&(1<<k))
    mo.fix_crcs(); mo.save(f"work/{name}_open.rbf")
cache={}
rnd=0
def test_many(cands):
    global rnd; rnd+=1
    names=[]
    for i,c in enumerate(cands):
        key=tuple(c)
        n=f"dd{rnd}_{i}"; build(c,n); names.append(n)
    open("work/aux/ldd.txt","w").write("echo4\n"+"\n".join(names)+"\n")
    log=f"work/logs/6q_dd_{rnd}.txt"
    subprocess.run(["work/aux/board6p.sh","work/aux/ldd.txt",log])
    res=[]
    txt=open(log).read().splitlines()
    eb=[l for l in txt if l.startswith("echo4")]; base_ok=all(l.count("received 518 mismatched-blocks 0")==3 for l in eb[1:])
    for n,c in zip(names,cands):
        l=[x for x in txt if x.startswith(n+" ")]
        ok=bool(l) and l[0].count("received 518 mismatched-blocks 0")==3
        res.append(ok)
    return res,base_ok
cur=[tuple(x) for x in json.load(open("work/logs/6q_dd_cur43.json"))]; n=7
rnd=200
print("start",len(cur),flush=True)
while len(cur)>=2:
    chunks=[cur[i*len(cur)//n:(i+1)*len(cur)//n] for i in range(n)]
    comps=[[x for x in cur if x not in ch] for ch in chunks]
    # test up to 3 complements per round
    reduced=False
    for s in range(0,len(comps),3):
        sub=comps[s:s+3]
        res,bok=test_many(sub)
        print("round",rnd,"n",n,"cur",len(cur),[len(c) for c in sub],res,"baseok",bok,flush=True)
        if not bok: sys.exit("baseline bad")
        json.dump(cur,open("work/logs/6q_dd_cur.json","w"))
        for c,r in zip(sub,res):
            if r: cur=c; n=max(n-1,2); reduced=True; break
        if reduced: break
    if not reduced:
        if n>=len(cur): break
        n=min(len(cur),2*n)
json.dump(cur,open("work/logs/6q_dd_min.json","w")); print("MIN",len(cur),cur,flush=True)
