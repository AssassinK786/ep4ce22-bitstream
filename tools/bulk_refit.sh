#!/bin/bash
# bulk_refit.sh NAME SRCDIR SEED [extra qsf lines] : refit a copy of a finished design with another fitter seed -> NAME/top.rbf, top.rcf
mkdir -p "$(dirname "$0")/../work/bulk"; cd "$(dirname "$0")/../work/bulk"; n=$1; s=$2; seed=$3; rm -rf $n; mkdir $n; cp -r $s/{db,incremental_db} $n/; cp $s/top.q[ps]f $s/*.sdc $s/*.v $s/*.hex $n/ 2>/dev/null; cd $n
grep -v SEED $s/top.qsf > top.qsf; echo "set_global_assignment -name SEED $seed" >> top.qsf; printf '%s\n' "${@:4}" >> top.qsf
nice -n 19 quartus_fit top > fit.log 2>&1 && nice -n 19 quartus_asm top > asm.log 2>&1 && nice -n 19 quartus_cdb top --back_annotate=routing > cdb.log 2>&1 || { echo "$n FAIL"; tail -4 fit.log; exit 1; }
rm -rf db incremental_db; echo "$n ok $(date +%T) $(grep -h 'Total logic el' top.fit.summary | tr -s ' ') $(sha256sum top.rbf | cut -c1-10)"
