#!/bin/bash
# Rebuild the column-39 board-test designs with the open flow: tools/cv39/all.sh [jobs file]
# Each line: NAME IDX R|N|Z ROW. Output work/NAME_open.rbf. Missing clock trees are built by Quartus (J=1).
cd "$(dirname "$0")/../.."
while read n i v r; do
  [ -z "$n" ] && continue
  [ -f work/${n}_open.rbf ] && continue
  python3 tools/cv39/build.py $n $i $v $r > work/${n}.build.log 2>&1 || echo "$n build failed (work/${n}.build.log)"
done < "${1:-tools/cv39/jobs.txt}"
