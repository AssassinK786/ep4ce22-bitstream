#!/usr/bin/env python3
"""used.py NAME: column-38 codes a design uses, with the dest row and how the code is known there (measured / core / repeated)"""
import sys,json,re,collections,os
os.chdir(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
d=json.load(open('fuzz/col_vert_38.json')); nxt=collections.defaultdict(list)
for a,b in json.load(open(f'work/{sys.argv[1]}/pips.json')): nxt[a].append(b)
g=lambda s:tuple(map(int,re.search(r'X(\d+)_Y(\d+)_N0_I(\d+)',s).groups()))
for a in [a for a in nxt if a.startswith('LE_BUFFER')]:
    sx,sy,bf=g(a)
    for w in nxt[a]:
        if w.startswith('LOCAL'): continue
        for c in nxt[w]:
            if not c.startswith('LOCAL_INTERCONNECT'): continue
            x,y,j=g(c); wx,wy,wi=g(w); ch=[['LE_BUFFER',sx-x,sy-y,bf],[w[:2],wx-x,wy-y,wi],['LOCAL_INTERCONNECT',0,0,j]]
            m=[(i,e) for i,e in enumerate(d) if e.get('validated') is not False and e['chain']==ch and e['phase'] in (None,y%4) and e.get('row',y)==y]
            here=[i for i,e in m if y in e.get('rows_pass',e['rows'])]
            i,e=next(((i,e) for i,e in m if i in here),m[0] if m else (None,{}))
            print(i,[h[3] for h in ch],'dy',sy-y,'row',y,'measured' if here else 'core' if e.get('core') else 'repeated',e.get('core') if not here else e['bits'])
