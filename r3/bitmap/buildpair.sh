#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 8
#SBATCH --mem=48G
#SBATCH --time=08:00:00
#SBATCH -x node04,node05
# E5.9 build-time pair, one node, sequential, no --exclusive:  Ltr = traditional link of trained L (neuron_rom RTL, same wrapper),  Lt2 = template link again.
# Same flags as hw/link.sh (R1 flow), cold IP cache for both (as the first template link Lt1 had), uptime logged every 5 min, per-phase times from the Vivado logs.
source ~/lutnn_r0/smoke/env.sh
B=$HOME/lutnn_r3/bitmap; W=$B/work; H=$B/hw; cd $W; mkdir -p $B/res_pair
# pack the trained-netlist kernel
SRC=$B/gen/rtl_trained XO=L_trained.xo WRAP=$H/kan_axis.v vivado -mode batch -source $H/pack.tcl -nolog -journal pack_L_trained.jou > pack_L_trained.log 2>&1
ls -l L_trained.xo >> $B/res_pair/pack.txt 2>&1
( while true; do echo "$(date +%s) $(date +%T) $(hostname) $(uptime)" >> $B/res_pair/uptime_$SLURM_JOB_ID.log; sleep 300; done ) &
UP=$!
for spec in "Ltr L_trained.xo" "Lt2 L_tmpl.xo"; do
  set -- $spec; TAG=$1; XO=$W/$2
  rm -rf .ipcache
  { echo NODE $(hostname); echo JOB $SLURM_JOB_ID; echo START $(date +%s) $(date); echo UPTIME_START $(uptime); echo SINFO_NODE $(sinfo -h -N -n $(hostname -s) -o "%N %T %O %C"); } > $B/res_pair/time_$TAG.txt
  /usr/bin/time -v v++ -l -t hw --platform $PLATFORM --config $H/link.cfg -j 8 \
    --vivado.prop run.impl_1.STEPS.OPT_DESIGN.TCL.PRE=$H/lock.tcl \
    --temp_dir _x_$TAG --save-temps -o kan_$TAG.xclbin $HOME/lutnn_r1/hw/build/hls_mm2s/mm2s.xo $HOME/lutnn_r1/hw/build/hls_s2mm/s2mm.xo $XO > $B/res_pair/link_$TAG.log 2> $B/res_pair/time_v_$TAG.txt
  echo END $? $(date +%s) $(date) >> $B/res_pair/time_$TAG.txt; echo UPTIME_END $(uptime) >> $B/res_pair/time_$TAG.txt
  P=_x_$TAG/link/vivado/vpl/prj/prj.runs
  { echo "## impl_1/runme.log"; grep -E '^(link_design|opt_design|place_design|phys_opt_design|route_design|write_bitstream|report_[a-z_]+): Time' $P/impl_1/runme.log
    echo "## kernel synth"; grep -E '^synth_design: Time|^Command:' $P/ulp_kan_axis_1_0_synth_1/runme.log; } > $B/res_pair/phases_$TAG.txt 2>&1
  cp $P/impl_1/runme.log $B/res_pair/impl_runme_$TAG.log 2>/dev/null
  grep -A8 "Design Timing Summary" $P/impl_1/*timing_summary_routed.rpt 2>/dev/null | tail -3 > $B/res_pair/timing_$TAG.txt
  grep -E "LOCKPINS_SET" _x_$TAG/link/vivado/vpl/*.log | head -1 >> $B/res_pair/time_$TAG.txt
  ls -l kan_$TAG.xclbin >> $B/res_pair/time_$TAG.txt 2>&1
  rm -rf _x_$TAG kan_$TAG.xclbin* kan_$TAG.ltx .Xil .ipcache
  echo "QUOTA after $TAG: $(du -sh $B | cut -f1)" >> $B/res_pair/time_$TAG.txt
done
kill $UP
