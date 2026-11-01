#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 8
#SBATCH --mem=48G
#SBATCH --time=24:00:00
#SBATCH -x node04,node05
# usage: sbatch learn.sh <tag> <routed.dcp> <manifest file name in gen/runs>   (r3 copy of r2/bitmap/learn.sh)
# run files in ~/lutnn_r3/bitmap/gen/runs, outputs (bitstreams, cells_info.txt) in ~/lutnn_r3/bitmap/out_<tag>_<manifest>
source /home/Xilinx/2025.1/Vivado/settings64.sh; export LM_LICENSE_FILE=2100@rce.iiit.ac.in
B=$HOME/lutnn_r3/bitmap; TAG=$1; MANF=$3; N=${TAG}_${MANF%.txt}
export IN=$2 RUNS=$B/gen/runs OUT=$B/out_$N MAN=$MANF
mkdir -p $OUT; cd $B
echo NODE $(hostname) $(uptime) > learn_$N.log
vivado -mode batch -source $B/hw/learn.tcl -log $B/learn_$N.vlog -journal $B/learn_$N.jou >> learn_$N.log 2>&1
grep -E "^(TIMING|RUN|RUNERR|INDEXED)" learn_$N.vlog >> learn_$N.log
echo END $(date) $(uptime) >> learn_$N.log
