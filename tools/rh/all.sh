#!/bin/bash
# Rebuild the row_horiz (6i) board-test designs with the open flow: tools/rh/all.sh [jobs file]
# Each line: NAME FILE IDX R|Z ROW. Output work/NAME_open.rbf. Missing clock trees are built by Quartus (J=1);
# before each build wait until fewer than 2 other heavy jobs (ngspice / quartus_* / nextpnr) run.
cd "$(dirname "$0")/../.."
gate() { while [ "$(ps -eo args | grep -cE '[n]gspice -b|[q]uartus_|[n]extpnr')" -ge 2 ]; do sleep 5; done; }
while read n f i v r; do
  [ -z "$n" ] && continue
  [ -f work/${n}_open.rbf ] && continue
  gate
  python3 tools/rh/build.py $n $f $i $v $r > work/${n}.build.log 2>&1 || echo "$n build failed (work/${n}.build.log)"
done < "${1:-tools/rh/jobs.txt}"
