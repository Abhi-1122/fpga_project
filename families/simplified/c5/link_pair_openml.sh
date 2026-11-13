#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 8
#SBATCH --mem=32G
#SBATCH --time=10:00:00
#SBATCH -J rq1_c5
# usage: sbatch -w <idle node> link_pair_openml.sh      (no --exclusive)
# Four sequential v++ links on one node, interleaved template / traditional: t1 o1 t2 o2.
#   t* = OpenML template (kan_axis.xo, Brand contents, 781 pin-locked LUT6)   o* = OpenML traditional (orig_A.xo, original KANELE RTL, model A)
# Flow = hw/link.sh exactly (same flags, same .xo files read from ~/lutnn_r1/hw, same lock.tcl pre-hook). Every link starts from the same copy of the R1 .ipcache.
source ~/lutnn_r0/smoke/env.sh
C=$HOME/lutnn_r2/rq1/c5; R1=$HOME/lutnn_r1/hw
cd $C; mkdir -p build/hls_mm2s build/hls_s2mm xo res
cp -n $R1/build/hls_mm2s/mm2s.xo build/hls_mm2s/; cp -n $R1/build/hls_s2mm/s2mm.xo build/hls_s2mm/
cp -n $R1/kan_axis.xo $R1/orig_A.xo xo/
[ -d ipcache_seed ] || { cp -r $R1/.ipcache ipcache_seed; find ipcache_seed -name ulp_kan_axis_1_0.dcp -printf "%h\n" | xargs -r rm -rf; }
( while true; do echo "$(date +%s) $(date +%T) $(hostname) $(uptime)" >> res/uptime_$SLURM_JOB_ID.log; sleep 300; done ) &
UP=$!
for spec in "t1 kan_axis" "o1 orig_A" "t2 kan_axis" "o2 orig_A"; do
  set -- $spec; TAG=$1; XO=$C/xo/$2.xo
  rm -rf .ipcache; cp -r ipcache_seed .ipcache
  { echo NODE $(hostname); echo JOB $SLURM_JOB_ID; echo START $(date +%s) $(date); echo UPTIME_START $(uptime); echo SINFO_NODE $(sinfo -h -N -n $(hostname -s) -o "%N %T %O %C"); } > res/time_$TAG.txt
  /usr/bin/time -v v++ -l -t hw --platform $PLATFORM --config link.cfg -j 8 \
    --vivado.prop run.impl_1.STEPS.OPT_DESIGN.TCL.PRE=$C/lock.tcl \
    --temp_dir _x_$TAG --save-temps -o kan_$TAG.xclbin build/hls_mm2s/mm2s.xo build/hls_s2mm/s2mm.xo $XO > res/link_$TAG.log 2> res/time_v_$TAG.txt
  echo END $? $(date +%s) $(date) >> res/time_$TAG.txt; echo UPTIME_END $(uptime) >> res/time_$TAG.txt
  # per-phase times straight from the Vivado logs, then free the quota
  P=_x_$TAG/link/vivado/vpl/prj/prj.runs
  { echo "## impl_1/runme.log"; grep -E '^(link_design|opt_design|place_design|phys_opt_design|route_design|write_bitstream|report_[a-z_]+): Time' $P/impl_1/runme.log
    echo "## kernel synth (ulp_kan_axis_1_0_synth_1)"; grep -E '^synth_design: Time|^Command:' $P/ulp_kan_axis_1_0_synth_1/runme.log; } > res/phases_$TAG.txt 2>&1
  cp $P/impl_1/runme.log res/impl_runme_$TAG.log 2>/dev/null; cp _x_$TAG/link/vivado/vpl/vivado.log res/vpl_vivado_$TAG.log 2>/dev/null
  grep -E 'WNS|WHS|TNS' $P/impl_1/*timing_summary*.rpt 2>/dev/null | head -5 > res/timing_$TAG.txt
  ls -l kan_$TAG.xclbin >> res/time_$TAG.txt 2>&1; md5sum kan_$TAG.xclbin >> res/time_$TAG.txt 2>&1
  rm -rf _x_$TAG kan_$TAG.xclbin* kan_$TAG.ltx .Xil .ipcache
  echo "QUOTA after $TAG: $(du -sh $C | cut -f1)" >> res/time_$TAG.txt
done
kill $UP
