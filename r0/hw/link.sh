#!/bin/bash
source ~/lutnn_r0/smoke/env.sh
cd ~/lutnn_r0/hw
echo LINK_START $(date +%s) $(date) > link_time.txt
/usr/bin/time -v v++ -l -t hw --platform $PLATFORM --config link.cfg -j 8 \
  --vivado.prop run.impl_1.STEPS.OPT_DESIGN.TCL.PRE=$PWD/lock.tcl \
  --temp_dir _x -o kan.xclbin build/hls_mm2s/mm2s.xo build/hls_s2mm/s2mm.xo kan_axis.xo > link.log 2> link_time_v.txt
echo LINK_END $? $(date +%s) $(date) >> link_time.txt
