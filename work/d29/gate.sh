#!/bin/bash
# gate.sh: wait until a heavy-job slot is free (DAY rule: <=1 heavy, or 2nd only if load<3 and mem>2GB)
while true; do l=$(cut -d' ' -f1 /proc/loadavg); n=$(ps -eo comm | grep -cE '^(quartus_|vivado|ld-linux|openroad|klayout|cc1plus|ngspice)'); m=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
  [ $n -eq 0 ] && break; [ $n -eq 1 ] && awk -v l=$l 'BEGIN{exit !(l<3.0)}' && [ $m -gt 2048 ] && break; sleep 60; done
