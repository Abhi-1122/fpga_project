#!/bin/bash
#SBATCH -A cs2401
#SBATCH -p debug
#SBATCH -c 8
#SBATCH --mem=32G
#SBATCH --time=01:00:00
#SBATCH -x node04,node05
# usage: sbatch patch.sh <link-tag> <patch.txt|NONE> <out-tag>   (routed DCP of _x_<tag> must exist) -> patched_<out>.bit, patch_<out>.log
source /home/Xilinx/2025.1/Vivado/settings64.sh; export LM_LICENSE_FILE=2100@rce.iiit.ac.in
cd ~/lutnn_r1/hw
export IN=$PWD/_x_$1/link/vivado/vpl/prj/prj.runs/impl_1/level0_wrapper_routed.dcp OUT=$PWD/patched_$3.bit
if [ $2 = NONE ]; then export NOPATCH=1; else export PATCH=$2; fi
echo NODE $(hostname) $(uptime) > patch_$3.log
vivado -mode batch -source patch_hw.tcl -log patch_$3.vlog -journal patch_$3.jou >> patch_$3.log 2>&1
grep -E "^(TIMING|READBACK|PATCH_CELLS|WNS)|unrouted|routing errors|routable" patch_$3.vlog >> patch_$3.log
