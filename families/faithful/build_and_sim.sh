#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 8
#SBATCH --mem=48G
#SBATCH --time=2-00:00:00
#SBATCH -x node04,node05
# usage: sbatch build_and_sim.sh <model> [<model> ...]   Per model: trained build, template (dense random) build, patch to trained contents,
# post-route netlist simulation of all three against the Python golden. Everything runs in node-local /tmp; only reports return to ~/lutnn_r3/fam/results/<model>/.
source ~/lutnn_r0/smoke/env.sh
export PART=xcu50-fsvh2104-2-e CLK=${CLK:-3.333}
R=$HOME/lutnn_r3/fam
V="vivado -mode batch -nolog -nojournal"
for M in "$@"; do
  RES=$R/${RESBASE:-results}/$M; mkdir -p $RES; D=$R/${MODBASE:-models}/$M
  W=/tmp/fam_${USER}_${SLURM_JOB_ID}_$M; rm -rf $W; mkdir -p $W; cd $W; cp $R/*.tcl $R/xsim.sh .
  { echo "NODE $(hostname)"; echo "JOB $SLURM_JOB_ID"; echo "START $(date +%s) $(date)"; echo "UPTIME $(uptime)"; echo "PART $PART CLK $CLK"; } > $RES/env.txt
  st() { echo "STAGE $1 $(date +%s) $(date +%T)" >> $RES/stages.log; }
  : > $RES/stages.log
  st trained_build; MODE=trained DIR=$D PREFIX=tr $V -source build.tcl > tr_vivado.log 2>&1
  st trained_sim;   ./xsim.sh tr_funcsim.v $D/tb.v $D/in.hex $D/exp.hex > tr_sim.log 2>&1
  st tmpl_build;    MODE=tmpl DIR=$D PREFIX=tp $V -source build.tcl > tp_vivado.log 2>&1
  st tmpl_sim;      ./xsim.sh tp_funcsim.v $D/tb.v $D/in.hex $D/exp_tmpl.hex > tp_sim.log 2>&1
  st patch;         IN=tp_routed.dcp PATCH=$D/patch.txt PREFIX=pa $V -source patch.tcl > pa_vivado.log 2>&1
  st patched_sim;   ./xsim.sh pa_funcsim.v $D/tb.v $D/in.hex $D/exp.hex $D/exp_tmpl.hex > pa_sim.log 2>&1
  st done
  diff <(grep '^NET' pa_before.txt) <(grep '^NET' pa_after.txt) > /dev/null && echo "NET ROUTES: IDENTICAL before/after patch" > check_patch.txt || echo "NET ROUTES: DIFFER" > check_patch.txt
  diff <(grep '^CELL' pa_before.txt | awk '{print $2,$3,$4,$5}') <(grep '^CELL' pa_after.txt | awk '{print $2,$3,$4,$5}') > /dev/null && echo "CELL LOC/BEL: IDENTICAL before/after patch" >> check_patch.txt || echo "CELL LOC/BEL: DIFFER" >> check_patch.txt
  for p in tr tp pa; do
    [ -f ${p}_util.rpt ] && cp ${p}_util.rpt ${p}_timing.rpt $RES/ 2>/dev/null
    [ -f ${p}_util_synth.rpt ] && cp ${p}_util_synth.rpt $RES/
    grep -E '^(TIMING|ROUTE|WNS|WNS_BEFORE_PATCH|PATCH_CELLS|READBACK|LOCK_PINS|TEMPLATE_LUT6)|ERROR|CRITICAL' ${p}_vivado.log > $RES/${p}_summary.txt 2>/dev/null
  done
  cp check_patch.txt tr_sim.log tp_sim.log pa_sim.log $RES/ 2>/dev/null
  for p in tr tp pa; do [ -f ${p}_vivado.log ] && gzip -c ${p}_vivado.log > $RES/${p}_vivado.log.gz; done
  echo "END $(date +%s) $(date)" >> $RES/env.txt
  cd /; rm -rf $W
done
