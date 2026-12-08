#!/bin/bash
# Rebuild the column-37 board-test designs with the open flow: tools/cv37/all.sh [jobs file]
# Each line: NAME IDX R|Z ROW. Output work/NAME_open.rbf. Missing clock trees are built by Quartus (J=1);
# before each build wait until fewer than 2 other heavy jobs (ngspice / quartus_* / nextpnr) run.
cd "$(dirname "$0")/../.."
gate() { while [ "$(ps -eo comm,args | awk '$1 ~ /^(ngspice|quartus_)/ || ($1 ~ /^ld-linux/ && /nextpnr-xilinx/) || $1 ~ /^nextpnr-xilinx/' | wc -l)" -ge 2 ]; do sleep 3; done; }
while read n i v r; do
  [ -z "$n" ] && continue
  [ -f work/${n}_open.rbf ] && continue
  gate
  python3 tools/cv37/build.py $n $i $v $r > work/${n}.build.log 2>&1 || echo "$n build failed (work/${n}.build.log)"
done < "${1:-tools/cv37/jobs.txt}"
