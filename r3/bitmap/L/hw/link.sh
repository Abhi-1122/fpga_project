#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 8
#SBATCH --mem=48G
#SBATCH --time=12:00:00
#SBATCH -x node04,node05
# copy of r1/hw/link.sh (same v++ flags, same lock.tcl pre-hook); usage: sbatch link.sh <kernel.xo> <tag> [clock_mhz]
# the 300 MHz clock is the platform default of the R1 links (no --kernel_frequency); 200 MHz fallback adds --kernel_frequency 200
source ~/lutnn_r0/smoke/env.sh
H=$HOME/lutnn_r3/bitmap/hw; W=$HOME/lutnn_r3/bitmap/work; cd $W
XO=$1; TAG=$2; FREQ=${3:-300}
EXTRA=""; [ "$FREQ" != 300 ] && EXTRA="--kernel_frequency $FREQ"
{ echo NODE $(hostname); echo START $(date +%s) $(date); echo UPTIME_START $(uptime); } > time_$TAG.txt
( while sleep 300; do echo UPTIME $(date +%T) $(uptime) >> time_$TAG.txt; done ) & UP=$!
/usr/bin/time -v v++ -l -t hw --platform $PLATFORM --config $H/link.cfg $EXTRA -j 8 \
  --vivado.prop run.impl_1.STEPS.OPT_DESIGN.TCL.PRE=$H/lock.tcl \
  --temp_dir _x_$TAG --save-temps -o kan_$TAG.xclbin $HOME/lutnn_r1/hw/build/hls_mm2s/mm2s.xo $HOME/lutnn_r1/hw/build/hls_s2mm/s2mm.xo $XO > link_$TAG.log 2> time_v_$TAG.txt
RC=$?; kill $UP
echo END $RC $(date +%s) $(date) >> time_$TAG.txt; echo UPTIME_END $(uptime) >> time_$TAG.txt
