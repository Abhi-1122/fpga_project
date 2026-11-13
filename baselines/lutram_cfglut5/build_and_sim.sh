#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 8
#SBATCH --mem=48G
#SBATCH --time=2-00:00:00
#SBATCH -x node04,node05
# usage: sbatch build_and_sim.sh <model>:<impl>[:stages] ...      impl = lutram | cfglut ; stages (default bsf) b = behavioural sim of the RTL, s = OOC build + post-route funcsim netlist, f = funcsim check
# Per entry: results in ~/lutnn_r3/rtw/results/<model>_<impl>/ (reports, logs, sim logs). Everything heavy runs in node-local /tmp and is removed.
source ~/lutnn_r0/smoke/env.sh
export PART=xcu50-fsvh2104-2-e CLK=${CLK:-3.333}
R=$HOME/lutnn_r3/rtw
V="vivado -mode batch -nolog -nojournal"
for E in "$@"; do
  IFS=: read M I S <<< "$E"; S=${S:-bsf}; N=${M}_$I; D=$R/models/$N; RES=$R/${RESBASE:-results}/$N; mkdir -p $RES
  W=/tmp/rtw_${USER}_${SLURM_JOB_ID}_$N; rm -rf $W; mkdir -p $W; cd $W; cp $R/*.tcl $R/xsim.sh .
  { echo "NODE $(hostname)"; echo "JOB $SLURM_JOB_ID"; echo "START $(date +%s) $(date)"; echo "UPTIME $(uptime)"; echo "PART $PART CLK $CLK"; } >> $RES/env.txt
  st() { echo "STAGE $1 $(date +%s) $(date +%T)" >> $RES/stages.log; }
  if [[ $S == *b* ]]; then st beh_sim; ./xsim.sh $D/top.v $D > $RES/beh_sim.log 2>&1; fi
  if [[ $S == *s* ]]; then
    st build; DIR=$D PREFIX=rw $V -source build.tcl > rw_vivado.log 2>&1
    cp rw_util.rpt rw_util_synth.rpt rw_timing.rpt $RES/ 2>/dev/null
    grep -E '^(TIMING|ROUTE|WNS|PRIM|RAMGROUPS)|ERROR|CRITICAL|Pblock|WARNING: \[Synth 8-3(3|6)' rw_vivado.log > $RES/rw_summary.txt
    gzip -c rw_vivado.log > $RES/rw_vivado.log.gz
  fi
  if [[ $S == *f* ]]; then st funcsim; ./xsim.sh rw_funcsim.v $D > $RES/funcsim.log 2>&1; fi
  st done; echo "END $(date +%s) $(date)" >> $RES/env.txt
  cd /; rm -rf $W
done
