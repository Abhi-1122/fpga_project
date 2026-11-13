#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 8
#SBATCH --mem=40G
#SBATCH --time=08:00:00
#SBATCH -x node04,node05
# usage: sbatch learn.sh <t3|cbt1>   (run files in ~/lutnn_r2/bitmap/runs_<tag>, outputs in ~/lutnn_r2/bitmap/out_<tag>)
source /home/Xilinx/2025.1/Vivado/settings64.sh; export LM_LICENSE_FILE=2100@rce.iiit.ac.in
B=$HOME/lutnn_r2/bitmap; TAG=$1
export IN=$HOME/lutnn_r1/hw/_x_$TAG/link/vivado/vpl/prj/prj.runs/impl_1/level0_wrapper_routed.dcp RUNS=$B/valid_$TAG OUT=$B/outv_$TAG
mkdir -p $OUT; cd $B
echo NODE $(hostname) $(uptime) > learnv_$TAG.log
vivado -mode batch -source $B/learn.tcl -log $B/learnv_$TAG.vlog -journal $B/learnv_$TAG.jou >> learnv_$TAG.log 2>&1
grep -E "^(TIMING|RUN|RUNERR|INDEXED|DIFFBIT|DIFFMSG)" learnv_$TAG.vlog >> learnv_$TAG.log
