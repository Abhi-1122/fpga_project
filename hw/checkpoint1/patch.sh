#!/bin/bash
source /home/Xilinx/2025.1/Vivado/settings64.sh; export LM_LICENSE_FILE=2100@rce.iiit.ac.in
cd ~/lutnn_r0/hw
export IN=/home/cs2401.13/lutnn_r0/hw/_x2/link/vivado/vpl/prj/prj.runs/impl_1/level0_wrapper_routed.dcp PATCH=$HOME/lutnn_r0/kan/gen_openml/patch_A.txt
if [ $1 = A ]; then OUT=$PWD/patchedA.bit vivado -mode batch -source patch_hw.tcl -log patchA.log -journal patchA.jou
else NOPATCH=1 OUT=$PWD/unpatched.bit vivado -mode batch -source patch_hw.tcl -log unpatched.log -journal unpatched.jou; fi
