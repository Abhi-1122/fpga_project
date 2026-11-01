#!/usr/bin/env bash
set -eo pipefail
source /home/Xilinx/2025.1/Vivado/settings64.sh >/dev/null
export LM_LICENSE_FILE=2100@rce.iiit.ac.in PART=xcvu9p-flgb2104-2-i
export W=$PWD S=$1 R=res_sweep; mkdir -p $W/$R; rm -f $W/$R/*.out
one() { n=$1; kind=$2; d=$(mktemp -d); cp $W/sweep.tcl $d/; (cd $d; SRC=$W/$S/${n}_${kind}.v NAME=$n KIND=$kind vivado -mode batch -nolog -nojournal -source sweep.tcl > raw.txt 2>&1; grep -E "SWEEP_RESULT|ERROR" raw.txt || tail -5 raw.txt ) > $W/$R/${n}_${kind}.out; rm -rf $d; }
export -f one
for n in $(cat $S/jobs.txt); do for k in plain tmpl; do echo "$n $k"; done; done | xargs -P 6 -L1 bash -c 'one $0 $1'
cat $W/$R/*.out | grep SWEEP_RESULT | sort > $W/$R/all.txt; wc -l $W/$R/all.txt
