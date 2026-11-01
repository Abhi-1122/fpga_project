#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -x node04,node05
#SBATCH -c 4
# behavioural simulation of the D6 wrapper (rtw_axis + top) with the write stream, random gaps and backpressure
source ~/lutnn_r0/smoke/env.sh
W=/tmp/rtw_wrap_$SLURM_JOB_ID; mkdir -p $W; cd $W; cp ~/lutnn_r3/rtw/hw/{top.v,rtw_axis.v,tb_rtw.v,wrA.hex,wrB.hex,in.hex,outA.hex,outB.hex} .
xvlog -nolog tb_rtw.v rtw_axis.v top.v > xvlog.log 2>&1 || { tail xvlog.log; exit 1; }
xelab -nolog -debug off tb -s sim > xelab.log 2>&1 || { tail xelab.log; exit 1; }
xsim -nolog sim -runall 2>&1 | grep -E "RESULT|ERROR|FATAL" | tee ~/lutnn_r3/rtw/hw/wrap_sim.log
cd /; rm -rf $W
