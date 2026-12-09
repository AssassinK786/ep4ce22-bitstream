#!/bin/bash
# usage: tools/rh/all6k.sh jobsfile (default tools/rh/jobs6k.txt) ; builds work/NAME_open.rbf using tools/rh/hops.py
cd "$(dirname "$0")/../.."
gate() { while [ "$(ps -eo args | grep -cE '[n]gspice -b|[q]uartus_|[n]extpnr|[k]layout')" -ge 2 ]; do sleep 5; done; }
while read n r h z; do [ -z "$n" ] && continue; [ -f work/${n}_open.rbf ] && continue
  gate; python3 tools/rh/hops.py $n $r $h $z > work/$n.build.log 2>&1
  [ -f work/${n}_open.rbf ] || echo "$n build failed"; done < "${1:-tools/rh/jobs6k.txt}"
echo ALLDONE
