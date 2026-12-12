import json,sys
sys.path.insert(0,"tools")
from rbf import Rbf,F0,FLEN
base=sys.argv[1]; out=sys.argv[2]; sel=eval(sys.argv[3])   # lambda on (f,b,k)
a=[tuple(x) for x in json.load(open(f"work/{base}_q/qcheck2_diff.json"))]
bits=[x for x in a if sel(x)]
mo=Rbf.load(f"work/{base}_q_open.rbf"); qd=Rbf.load(f"work/{base}_q/top.rbf")
for f,bb,k in bits:
    o=F0+FLEN*f+bb; mo.d[o]=(mo.d[o]&~(1<<k))|(qd.d[o]&(1<<k))
mo.fix_crcs(); assert not mo.check(); mo.save(f"work/{out}_open.rbf"); print(out,len(bits))
