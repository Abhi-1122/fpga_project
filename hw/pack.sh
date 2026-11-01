#!/bin/bash
# usage: pack.sh <srcdir> <out.xo> [wrapper.v]   (run via srun/sbatch, never on login node)
source ~/lutnn_r0/smoke/env.sh
cd ~/lutnn_r1/hw
SRC=$1 XO=$2 WRAP=${3:-$PWD/kan_axis.v} vivado -mode batch -source pack.tcl -log pack_$2.log -journal pack_$2.jou
