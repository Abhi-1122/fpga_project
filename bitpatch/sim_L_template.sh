#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 4
#SBATCH --mem=32G
#SBATCH --time=06:00:00
#SBATCH -x node04,node05
# usage: sbatch sim_L_template.sh <patch.txt|-> <expected.bin> <N> <tag> : xsim (unisim LUT6, behavioural RTL) of the L template RTL with the INITs of the patch file, through
# the wrapper and testbench of R1 (random input gaps and output back-pressure), first N of the 65,536 inputs, against the IR golden
source /home/Xilinx/2025.1/Vivado/settings64.sh; export LM_LICENSE_FILE=2100@rce.iiit.ac.in
B=$HOME/lutnn_r3/bitmap; PF=$1; EXP=$2; N=$3; TAG=$4
W=/tmp/Lsim_${USER}_$TAG; rm -rf $W; mkdir -p $W; cd $W; cp $B/gen/in.hex in.hex; cp $B/gen/rtl/*.v .
[ "$PF" != - ] && python3 $B/hw/set_init_v.py $B/gen/rtl/neurons.v $PF neurons.v
LOG=$B/work/simL_$TAG.log; { echo NODE $(hostname); echo START $(date +%T); } > $LOG
(echo "\`timescale 1ns/1ps"; cat neurons.v top.v) > src.v
xvlog -nolog src.v $B/hw/kan_axis.v $B/hw/tb_axis.v > xvlog.log 2>&1; echo xvlog $? >> $LOG
xelab -nolog -L unisim -debug off tb -s sim > xelab.log 2>&1; echo xelab $? $(date +%T) >> $LOG
xsim -nolog sim -runall -testplusarg N=$N -testplusarg SEED=11 2>&1 | grep -E "TB DONE|ERROR" >> $LOG
python3 - >> $LOG <<PY
import struct
w=[int(l,16) for l in open('out.hex') if l.strip()]
e=open('$EXP','rb').read(); ex=struct.unpack('<%dI'%(len(e)//4),e)
print('SIMCHECK words',len(w),'mismatches vs golden (first N inputs)',sum(1 for a,b in zip(w,ex) if a!=b),'distinct outputs',len(set(w)))
PY
echo END $(date +%T) >> $LOG
cd /; rm -rf $W
