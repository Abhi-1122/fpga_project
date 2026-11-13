#!/usr/bin/env bash
# deploy.sh <jobname> <ir model name>...   : build model dirs from ~/rq1_work/ir/<name>.npz, copy to the cluster, submit one sequential job
# env: MODBASE/RESBASE (cluster dirs, default models/results), DEP (extra sbatch args)
J=$1; shift; H=$(dirname $(readlink -f $0)); MB=${MODBASE:-models}
for m in "$@"; do
  /usr/bin/python3.12 $H/mk_model.py ~/rq1_work/ir/$m.npz ~/rq1_work/$MB/$m || exit 1
  cp ~/rq1_work/ir/$m.json $H/results/train/
  rsync -a ~/rq1_work/$MB/$m fpga:lutnn_r2/rq1/$MB/
done
ssh fpga "cd ~/lutnn_r2/rq1 && MODBASE=$MB RESBASE=${RESBASE:-results} CLK=${CLK:-3.333} sbatch --export=ALL $DEP -J $J build_and_sim.sh $*"
