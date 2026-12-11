#!/bin/bash
# copy fuzz/{col_vert,row_horiz}_*.json to every builder backup dir and cmp
cd "$(dirname "$0")/.."
for d in work/cv36_bak work/cv37_bak work/cv38_bak work/cv39_bak work/rh_bak; do mkdir -p $d
  for f in fuzz/col_vert_*.json fuzz/row_horiz_*.json; do
    case $d in work/cv3[789]_bak) case $f in *row_horiz*) continue;; esac;; esac
    cp $f $d/; cmp $f $d/$(basename $f) || echo "MISMATCH $d $f"; done; done
echo synced; git diff --stat fuzz/ | tail -2
