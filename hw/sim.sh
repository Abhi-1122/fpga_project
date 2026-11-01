#!/bin/bash
# sim.sh <gen_openml|gen_cernbox> <wrapper.v> <inhex> <golden A|Brand|tmpl> <SEED> <outprefix>   (run via srun in ~/lutnn_r1/hw)
source /home/Xilinx/2025.1/Vivado/settings64.sh; export LM_LICENSE_FILE=2100@rce.iiit.ac.in
G=$HOME/lutnn_r0/kan/$1; H=$HOME/lutnn_r1/hw; WR=$2; INH=$3; tag=$4; seed=$5; OUT=$6
W=$H/sim_${OUT}_${tag}_$seed; rm -rf $W; mkdir -p $W; cd $W; cp $H/$INH in.hex
if [ $tag != tmpl ]; then
  cp $G/orig/mem$tag/*.mem .
  xvhdl -nolog $G/orig/PkgKAN.vhd $G/orig/PkgLUT.vhd $G/orig/LUT_0.vhd $G/orig/LUT_1.vhd $G/orig/KAN.vhd $G/orig/top.vhd > xvhdl.log 2>&1
  xvlog -nolog $H/$WR $H/tb_axis.v > xvlog.log 2>&1
  xelab -nolog -L xpm -debug off tb -s sim > xelab.log 2>&1
else
  T=$G/tmpl_Brand
  xvhdl -nolog $T/PkgKAN.vhd $T/PkgLUT.vhd $T/tables.vhd $T/KAN.vhd $T/top.vhd > xvhdl.log 2>&1
  xvlog -nolog $H/$WR $H/tb_axis.v > xvlog.log 2>&1
  xelab -nolog -L unisim -debug off tb -s sim > xelab.log 2>&1
fi
xsim -nolog sim -runall -testplusarg N=65536 -testplusarg SEED=$seed 2>&1 | grep -E "TB DONE|ERROR"
wc -l out.hex
cp out.hex $H/out_${OUT}_${tag}_$seed.hex
