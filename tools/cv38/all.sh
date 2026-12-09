#!/bin/bash
# Rebuild the column-38 board-test designs with the open flow: tools/cv38/all.sh [jobs file]
# Each line: NAME IDX R|Z ROW. Output work/NAME_open.rbf. Missing clock trees are built by Quartus (J=1);
# before each build wait until fewer than 2 heavy jobs (ngspice / quartus_ / nextpnr / klayout) run.
cd "$(dirname "$0")/../.."
gate() { while [ "$(ps -eo args | grep -cE '[n]gspice -b|[q]uartus_|[n]extpnr|[k]layout')" -ge 2 ]; do sleep 5; done; }
while read n i v r; do
  [ -z "$n" ] && continue
  [ -f work/${n}_open.rbf ] && continue
  gate
  # c is pinned in the dest LAB (a free c lets the placer bypass the chain with direct I1/I30 links); try slots until
  # the build log shows the entry's chain nodes (Z controls: only the build must succeed)
  cl="14 12 6 20 22 free nod"; grep -qx $n tools/cv38/freec.txt && cl=free   # freec.txt = designs built (batches 1-2, part of 3) with c unpinned
  for cs in $cl; do
    CSLOT=$cs python3 tools/cv38/build.py $n $i $v $r > work/${n}.build.log 2>&1
    [ -f work/${n}_open.rbf ] || continue
    [ "$v" = Z ] && break
    echo "$n $i $v $r" > work/.chk1.txt; python3 tools/cv38/check.py work/.chk1.txt | grep -q "bad = 0" && break
    rm -f work/${n}_open.rbf
  done
  [ -f work/${n}_open.rbf ] || echo "$n build failed (work/${n}.build.log)"
done < "${1:-tools/cv38/jobs.txt}"
