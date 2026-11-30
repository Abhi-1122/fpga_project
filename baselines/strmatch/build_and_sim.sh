#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 8
#SBATCH --mem=48G
#SBATCH --time=2-00:00:00
#SBATCH -x node04,node05
# usage: sbatch -J <name> -o <log> build_and_sim.sh <variant>_P<k>[:stages] ...      (CLK=3.333 default, RESBASE=results)
# stages (default bsf, tmpl bsfpq): b behavioural sim of the RTL, s OOC build + post-route funcsim netlist, f funcsim check, p (tmpl) patch routed checkpoint to A and B, q (tmpl) funcsim of the patched netlists.
# Results in ~/lutnn_r3/strmatch/<RESBASE>/<variant>_P<k>/ ; everything heavy runs in node-local /tmp and is removed.
source ~/lutnn_r0/smoke/env.sh
export PART=xcu50-fsvh2104-2-e CLK=${CLK:-3.333}
R=$HOME/lutnn_r3/strmatch
V="vivado -mode batch -nolog -nojournal"
for E in "$@"; do
  IFS=: read N S <<< "$E"; VAR=${N%_P*}; D=$R/models/$N; RES=$R/${RESBASE:-results}/$N; mkdir -p $RES
  [ -z "$S" ] && { [ $VAR = tmpl ] && S=bsfpq || S=bsf; }
  MODE=plain; [ $VAR = tmpl ] && MODE=tmpl
  W=/tmp/sm_${USER}_${SLURM_JOB_ID}_$N; rm -rf $W; mkdir -p $W; cd $W; cp $R/*.tcl $R/xsim.sh .
  { echo "NODE $(hostname)"; echo "JOB $SLURM_JOB_ID"; echo "START $(date +%s) $(date)"; echo "UPTIME $(uptime)"; echo "PART $PART CLK $CLK"; echo "STAGES $S"; } >> $RES/env.txt
  st() { echo "STAGE $1 $(date +%s) $(date +%T)" >> $RES/stages.log; }
  if [[ $S == *b* ]]; then st beh_sim
    if [ $MODE = tmpl ]; then ./xsim.sh $D/top.v $D expR.hex expA.hex > $RES/beh_sim.log 2>&1; else ./xsim.sh $D/top.v $D > $RES/beh_sim.log 2>&1; fi; fi
  if [[ $S == *s* ]]; then
    st build; DIR=$D PREFIX=rw MODE=$MODE $V -source build.tcl > rw_vivado.log 2>&1
    cp rw_util.rpt rw_util_synth.rpt rw_timing.rpt $RES/ 2>/dev/null
    grep -E '^(TIMING|ROUTE|WNS|PRIM|RAMGROUPS|TEMPLATE_LUT6)|ERROR|CRITICAL|WARNING: \[Synth 8-(3|6)' rw_vivado.log > $RES/rw_summary.txt
    gzip -c rw_vivado.log > $RES/rw_vivado.log.gz
  fi
  if [[ $S == *f* ]]; then st funcsim
    if [ $MODE = tmpl ]; then ./xsim.sh rw_funcsim.v $D expR.hex expA.hex > $RES/funcsim_R.log 2>&1; else ./xsim.sh rw_funcsim.v $D > $RES/funcsim.log 2>&1; fi; fi
  if [[ $S == *p* ]]; then st patch
    IN=rw_routed.dcp DIR=$D PREFIX=pa TAGS="A B" $V -source patch.tcl > pa_vivado.log 2>&1
    cp pa_timing_A.rpt pa_timing_B.rpt $RES/ 2>/dev/null
    grep -E '^(TIMING|ROUTE|WNS|WNS_BEFORE_PATCH|WNS_AFTER_.|PATCH_CELLS|READBACK|LOCK_PINS)|ERROR|CRITICAL' pa_vivado.log > $RES/pa_summary.txt
    gzip -c pa_vivado.log > $RES/pa_vivado.log.gz
    for t in A B; do
      diff <(grep '^NET' pa_before.txt) <(grep '^NET' pa_after_$t.txt) > /dev/null && echo "$t NET ROUTES: IDENTICAL before/after patch" || echo "$t NET ROUTES: DIFFER"
      diff <(grep '^CELL' pa_before.txt | awk '{print $2,$3,$4,$5}') <(grep '^CELL' pa_after_$t.txt | awk '{print $2,$3,$4,$5}') > /dev/null && echo "$t CELL LOC/BEL: IDENTICAL before/after patch" || echo "$t CELL LOC/BEL: DIFFER"
    done > $RES/check_patch.txt
    wc -l pa_before.txt >> $RES/check_patch.txt
  fi
  if [[ $S == *q* ]]; then st patched_sim
    ./xsim.sh pa_A_funcsim.v $D expA.hex expB.hex > $RES/funcsim_A.log 2>&1
    ./xsim.sh pa_B_funcsim.v $D expB.hex expA.hex > $RES/funcsim_B.log 2>&1
  fi
  st done; echo "END $(date +%s) $(date)" >> $RES/env.txt
  cd /; rm -rf $W
done
