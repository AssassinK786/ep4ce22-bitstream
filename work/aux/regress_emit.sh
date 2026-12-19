#!/bin/bash
# regress_emit.sh: emit.py must reproduce the board-proven echo4 image (Dec 9 / t6_echo, sha256 a36f70c9...) bit-exactly
cd ~/fpga-projects/cyc4re; rm -rf work/rg_echo4; cp -r work/echo4 work/rg_echo4
env -u TREE python3 tools/pnr/emit.py rg_echo4 > /dev/null 2>&1
h=$(sha256sum work/rg_echo4_open.rbf | cut -c1-16); [ "$h" = "a36f70c9b952bf7b" ] && echo "echo4 emit SAME $h" || echo "echo4 emit DIFF $h"
rm -rf work/rg_echo4 work/rg_echo4_*
