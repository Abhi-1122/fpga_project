#!/usr/bin/env bash
# sim_kanele.sh golden <gen> <memtag> <out.log>      RTL sim of ORIGINAL KANELÉ RTL (xpm ROMs) with mem<tag>
# sim_kanele.sh net    <gen> <funcsim.v> <out.log>   post-route netlist sim
set -eo pipefail
M=$1; G=$(readlink -f $2); if [ $M = golden ]; then OUTF=$(readlink -f -m $4); NET=""; else OUTF=$(readlink -f -m $4); NET=$(readlink -f $3); fi; W=$(mktemp -d simk_XXXX); cd $W
if [ $M = golden ]; then
  cp $G/orig/mem$3/*.mem .
  xvhdl -nolog $G/orig/PkgKAN.vhd $G/orig/PkgLUT.vhd $G/orig/LUT_0.vhd $G/orig/LUT_1.vhd $G/orig/KAN.vhd $G/orig/top.vhd > xvhdl.log 2>&1
  xvlog -nolog $G/tb.v > xvlog.log 2>&1
  xelab -nolog -L xpm -debug off tb -s sim > xelab.log 2>&1
else
  xvlog -nolog $NET $G/tb.v $XILINX_VIVADO/data/verilog/src/glbl.v > xvlog.log 2>&1
  xelab -nolog -L unisims_ver -L secureip -debug off tb glbl -s sim > xelab.log 2>&1
fi
xsim -nolog sim -runall -testplusarg OUT=$OUTF 2>&1 | grep -E "TB DONE|ERROR" || true
cd ..; rm -rf $W
