#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 4
#SBATCH --mem=32G
#SBATCH --time=04:00:00
#SBATCH -x node04,node05
# usage: sbatch sim.sh <rtl dir with top.v neurons.v> <expected.bin> <N> <tag>    RTL xsim (unisim) of kan_axis wrapper + L top vs golden
source /home/Xilinx/2025.1/Vivado/settings64.sh; export LM_LICENSE_FILE=2100@rce.iiit.ac.in
B=$HOME/lutnn_r3/bitmap; RTL=$1; EXP=$2; N=$3; TAG=$4
W=/tmp/Lsim_${USER}_$TAG; rm -rf $W; mkdir -p $W; cd $W; cp $B/gen/in.hex in.hex
{ echo NODE $(hostname); echo START $(date +%T); } > $B/work/sim_$TAG.log
(echo "\`timescale 1ns/1ps"; cat $RTL/neurons.v $RTL/top.v) > src.v
xvlog -nolog src.v $B/hw/kan_axis.v $B/hw/tb_axis.v > xvlog.log 2>&1; echo xvlog $? >> $B/work/sim_$TAG.log
xelab -nolog -L unisim -debug off tb -s sim > xelab.log 2>&1; echo xelab $? $(date +%T) >> $B/work/sim_$TAG.log; tail -15 xelab.log >> $B/work/sim_$TAG.log; grep -E "ERROR|WARNING.*top" xvlog.log | head -5 >> $B/work/sim_$TAG.log
xsim -nolog sim -runall -testplusarg N=$N -testplusarg SEED=11 2>&1 | grep -E "TB DONE|ERROR" >> $B/work/sim_$TAG.log
python3 - >> $B/work/sim_$TAG.log <<PY
import struct
w=[int(l,16) for l in open('out.hex') if l.strip()]
e=open('$EXP','rb').read(); ex=struct.unpack('<%dI'%(len(e)//4),e)
print('SIMCHECK words',len(w),'mismatches vs golden',sum(1 for a,b in zip(w,ex) if a!=b),'distinct outputs',len(set(w)))
PY
echo END $(date +%T) >> $B/work/sim_$TAG.log
cd /; rm -rf $W
