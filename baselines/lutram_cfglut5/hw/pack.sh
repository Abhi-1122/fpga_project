#!/bin/bash
# usage: sbatch pack.sh : package ~/lutnn_r3/rtw/hw/{top.v,rtw_axis.v} into rtw.xo
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -x node04,node05
#SBATCH -c 4
source ~/lutnn_r0/smoke/env.sh
cd ~/lutnn_r3/rtw/hw
SRC=$PWD WRAP=$PWD/rtw_axis.v XO=rtw.xo vivado -mode batch -source pack.tcl -log pack.log -journal pack.jou
