#!/bin/bash
# sim.sh golden <A|Brand> <SEED> | sim.sh tmpl <SEED>   (run in ~/lutnn_r0/hw via sbatch/srun)
source /home/Xilinx/2025.1/Vivado/settings64.sh; export LM_LICENSE_FILE=2100@rce.iiit.ac.in
G=$HOME/lutnn_r0/kan/gen_openml; H=$HOME/lutnn_r0/hw
if [ $1 = golden ]; then tag=$2; seed=$3; W=$H/sim_g_${tag}_$seed; else tag=tmpl; seed=$2; W=$H/sim_t_$seed; fi
rm -rf $W; mkdir -p $W; cd $W; cp $H/in.hex .
if [ $1 = golden ]; then
  cp $G/orig/mem$tag/*.mem .
  xvhdl -nolog $G/orig/PkgKAN.vhd $G/orig/PkgLUT.vhd $G/orig/LUT_0.vhd $G/orig/LUT_1.vhd $G/orig/KAN.vhd $G/orig/top.vhd > xvhdl.log 2>&1
  xvlog -nolog $H/kan_axis.v $H/tb_axis.v > xvlog.log 2>&1
  xelab -nolog -L xpm -debug off tb -s sim > xelab.log 2>&1
else
  T=$G/tmpl_Brand
  xvhdl -nolog $T/PkgKAN.vhd $T/PkgLUT.vhd $T/tables.vhd $T/KAN.vhd $T/top.vhd > xvhdl.log 2>&1
  xvlog -nolog $H/kan_axis.v $H/tb_axis.v > xvlog.log 2>&1
  xelab -nolog -L unisim -debug off tb -s sim > xelab.log 2>&1
fi
xsim -nolog sim -runall -testplusarg N=65536 -testplusarg SEED=$seed 2>&1 | grep -E "TB DONE|ERROR"
wc -l out.hex
cp out.hex $H/out_${tag}_$seed.hex
