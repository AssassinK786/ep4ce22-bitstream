#!/bin/bash
# Board test (DE0-Nano, SRAM load): tools/cv38/board.sh NAME... ; UART adapter on ${UART:-/dev/ttyUSB0}, JP1 pins 38/35/30
cd "$(dirname "$0")/../.."
U=${UART:-/dev/ttyUSB0}; T=$(mktemp -d)
for n in "$@"; do
  f=work/${n}_open.rbf; [ -f "$f" ] || f=examples/de0nano_${n}_openflow.rbf
  openFPGALoader -c usb-blaster "$f" > $T/ofl.txt 2>&1 || { sleep 1; openFPGALoader -c usb-blaster "$f" > $T/ofl.txt 2>&1; }
  r=""
  for i in 1 2 3; do timeout 120 python3 tools/uart_test2.py $U 512 > $T/ut.txt 2>&1; rc=$?
    r="$r rc$rc($(grep -o 'received [0-9]*' $T/ut.txt|head -1) $(grep -o 'mismatched-blocks [0-9]*' $T/ut.txt|head -1))"; done
  echo "$n $(sha256sum "$f"|cut -c1-8) $r"
done
rm -rf $T
