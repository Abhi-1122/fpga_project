#!/bin/bash
# usage (via sbatch/srun): pack.sh <srcdir with top.v neurons.v> <out.xo>      cwd = ~/lutnn_r3/bitmap/work
source ~/lutnn_r0/smoke/env.sh
cd ~/lutnn_r3/bitmap/work
SRC=$1 XO=$2 WRAP=$HOME/lutnn_r3/bitmap/hw/kan_axis.v vivado -mode batch -source $HOME/lutnn_r3/bitmap/hw/pack.tcl -nolog -journal pack_$2.jou
