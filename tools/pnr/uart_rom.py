import sys
msg=b"DE0 open flow\r\n"
w=[1]*256
i=16
for c in msg:
    bits=[0]+[(c>>j)&1 for j in range(8)]+[1]
    for b in bits: w[i]=b; i+=1
print("last bit index",i-1,file=sys.stderr)
open(sys.argv[1],'w').write("\n".join("%02x"%(x<<7) for x in w)+"\n")
