#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 8
#SBATCH --mem=48G
#SBATCH --time=1-00:00:00
#SBATCH -x node04,node05
# L template reference build with the unchanged R2 template flow (build_tmpl.tcl); reports to results/Ltmpl_ref/
source ~/lutnn_r0/smoke/env.sh
export PART=xcu50-fsvh2104-2-e CLK=3.333
R=$HOME/lutnn_r3/rtw; RES=$R/results/Ltmpl_ref; mkdir -p $RES
W=/tmp/rtw_${USER}_${SLURM_JOB_ID}_Lt; rm -rf $W; mkdir -p $W; cd $W; cp $R/common.tcl $R/build_tmpl.tcl .
{ echo "NODE $(hostname)"; echo "START $(date +%s) $(date)"; echo "UPTIME $(uptime)"; } > $RES/env.txt
MODE=tmpl DIR=$R/models/Ltmpl PREFIX=tp vivado -mode batch -nolog -nojournal -source build_tmpl.tcl > tp_vivado.log 2>&1
cp tp_util.rpt tp_util_synth.rpt tp_timing.rpt $RES/; grep -E '^(TIMING|ROUTE|WNS|TEMPLATE_LUT6)|ERROR|CRITICAL' tp_vivado.log > $RES/tp_summary.txt
echo "END $(date +%s) $(date)" >> $RES/env.txt; cd /; rm -rf $W
