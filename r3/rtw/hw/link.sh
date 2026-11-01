#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 8
#SBATCH --mem=32G
#SBATCH --time=04:00:00
#SBATCH -x node04,node05
# usage: sbatch link.sh <rtw.xo>   (copy of r1/hw/link.sh; same v++ flags, same two HLS movers, mm2s instantiated twice; no lock.tcl: no template LUTs here)
source ~/lutnn_r0/smoke/env.sh
cd ~/lutnn_r3/rtw/hw
XO=$1; TAG=rtw
{ echo NODE $(hostname); echo START $(date +%s) $(date); echo UPTIME_START $(uptime); } > time_$TAG.txt
/usr/bin/time -v v++ -l -t hw --platform $PLATFORM --config link.cfg -j 8 \
  --temp_dir _x_$TAG --save-temps -o rtw_$TAG.xclbin mm2s.xo s2mm.xo $XO > link_$TAG.log 2> time_v_$TAG.txt
echo END $? $(date +%s) $(date) >> time_$TAG.txt; echo UPTIME_END $(uptime) >> time_$TAG.txt
