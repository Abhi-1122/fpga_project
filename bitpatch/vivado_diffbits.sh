#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 8
#SBATCH --mem=40G
#SBATCH --time=03:00:00
#SBATCH -x node04,node05
# usage: sbatch vivado_diffbits.sh <tag> <routed.dcp> "<name>=<patchfile> ..."   outputs ~/lutnn_r3/bitmap/dl_<tag>/ (T0.bit T0.ll diff_*.bit) and dl_<tag>.log
source /home/Xilinx/2025.1/Vivado/settings64.sh; export LM_LICENSE_FILE=2100@rce.iiit.ac.in
B=$HOME/lutnn_r3/bitmap; TAG=$1
export IN=$2 PATCHES="$3" OUT=$B/dl_$TAG
mkdir -p $OUT; cd $B
echo NODE $(hostname) $(uptime) > dl_$TAG.log
vivado -mode batch -source $B/hw/vivado_diffbits.tcl -log $B/dl_$TAG.vlog -journal $B/dl_$TAG.jou >> dl_$TAG.log 2>&1
grep -E "^(TIMING|RUN|RUNERR|DIFFBIT|DIFFERR)|WARNING.*logic_location|ERROR" $B/dl_$TAG.vlog >> dl_$TAG.log
