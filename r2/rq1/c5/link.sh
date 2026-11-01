#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 8
#SBATCH --mem=32G
#SBATCH --time=04:00:00
#SBATCH -x node04,node05
# usage: sbatch link.sh <kernel.xo> <tag> [link.cfg]   -> kan_<tag>.xclbin, _x_<tag>/, time_<tag>.txt (node, uptime, wall)
source ~/lutnn_r0/smoke/env.sh
cd ~/lutnn_r1/hw
XO=$1; TAG=$2; CFG=${3:-link.cfg}
{ echo NODE $(hostname); echo START $(date +%s) $(date); echo UPTIME_START $(uptime); } > time_$TAG.txt
/usr/bin/time -v v++ -l -t hw --platform $PLATFORM --config $CFG -j 8 \
  --vivado.prop run.impl_1.STEPS.OPT_DESIGN.TCL.PRE=$PWD/lock.tcl \
  --temp_dir _x_$TAG --save-temps -o kan_$TAG.xclbin build/hls_mm2s/mm2s.xo build/hls_s2mm/s2mm.xo $XO > link_$TAG.log 2> time_v_$TAG.txt
echo END $? $(date +%s) $(date) >> time_$TAG.txt; echo UPTIME_END $(uptime) >> time_$TAG.txt
