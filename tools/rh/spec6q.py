import sys
# usage: spec6q.py KIND  -> prints SPEC
k=sys.argv[1]
def down(a,b): return [f"p{y}:38,{y},30" for y in range(a,b,-1)]
def up(a,b): return [f"u{y}:38,{y},0" for y in range(a,b)]
if k=="TA":   # down col38 to 21, hop 38->37 at 21, up col37 (21->22), hop 37->38 at 22, up col38
    r=down(32,21)+["s0:38,21,14","s1:37,21,0","s2:37,22,12","d:38,22,0"]+up(23,32)+["t:38,32,-"]
if k=="TB":   # down col38 to 22, hop to 37 at 22, down col37 to 21, hop 37->38 at 21, up col38 (21->22)
    r=down(32,22)+["s0:38,22,14","s1:37,22,30","s2:37,21,12","d:38,21,0"]+up(22,32)+["t:38,32,-"]
if k=="TA2":
    r=down(32,22)+["s0:38,22,14","s1:37,22,0","s2:37,23,12","d:38,23,0"]+up(24,32)+["t:38,32,-"]
if k=="TB2":
    r=down(32,23)+["s0:38,23,14","s1:37,23,30","s2:37,22,12","d:38,22,0"]+up(23,32)+["t:38,32,-"]
print(";".join(r))
