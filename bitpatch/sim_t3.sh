#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 4
#SBATCH --mem=16G
#SBATCH --time=02:00:00
#SBATCH -x node04,node05
# usage: sbatch sim_t3.sh <patch.txt|-> <tag>   RTL xsim (unisim) of the OpenML template RTL (r0 gen_openml/tmpl_Brand) with the INITs of the patch file,
# through the R1 wrapper and testbench (hw/kan_axis.v, tb_axis.v), 65,536 inputs of ~/lutnn_r1/hw/in.hex -> ~/lutnn_r3/bitmap/gen/expected_t3_<tag>.bin
source /home/Xilinx/2025.1/Vivado/settings64.sh; export LM_LICENSE_FILE=2100@rce.iiit.ac.in
B=$HOME/lutnn_r3/bitmap; H=$HOME/lutnn_r1/hw; T=$HOME/lutnn_r0/kan/gen_openml/tmpl_Brand; PF=$1; TAG=$2
W=/tmp/t3sim_${USER}_$TAG; rm -rf $W; mkdir -p $W; cd $W; cp $H/in.hex in.hex; cp $T/* .
[ "$PF" != - ] && python3 $B/hw/set_init_vhd.py $T/tables.vhd $PF tables.vhd
LOG=$B/work/simt3_$TAG.log; { echo NODE $(hostname); echo START $(date +%T); } > $LOG
xvhdl -nolog PkgKAN.vhd PkgLUT.vhd tables.vhd KAN.vhd top.vhd > xvhdl.log 2>&1; echo xvhdl $? >> $LOG
xvlog -nolog $H/kan_axis.v $H/tb_axis.v > xvlog.log 2>&1; echo xvlog $? >> $LOG
xelab -nolog -L unisim -debug off tb -s sim > xelab.log 2>&1; echo xelab $? $(date +%T) >> $LOG
xsim -nolog sim -runall -testplusarg N=65536 -testplusarg SEED=33 2>&1 | grep -E "TB DONE|ERROR" >> $LOG
python3 $H/hex2bin.py out.hex $B/gen/expected_t3_$TAG.bin >> $LOG
md5sum out.hex $B/gen/expected_t3_$TAG.bin >> $LOG; echo END $(date +%T) >> $LOG
cd /; rm -rf $W
