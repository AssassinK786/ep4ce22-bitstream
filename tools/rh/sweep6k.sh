#!/bin/bash
cd ~/fpga-projects/cyc4re
gate() { while [ "$(ps -eo args | grep -cE '[n]gspice -b|[q]uartus_|[n]extpnr|[k]layout')" -ge 2 ]; do sleep 5; done; }
for pr in 40:41 35:34 36:35; do for r in 29 30 31 32; do for s in 0 4 8 12; do
  gate; J=1 PAIRS=$pr DROWS=$r SNS=$s nice -n 19 python3 tools/row_horiz.py 2>&1 | tail -1
done; done; done
echo SWEEPDONE
