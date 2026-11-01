#!/usr/bin/env bash
# usage: sim.sh <funcsim.v> <tag A|B> <genDir>   -> prints SWEEP/RESULT lines
set -e
F=$1; TAG=$2; G=$3; W=simwork_$(basename $F .v)_$TAG; rm -rf $W; mkdir $W; cd $W
for h in ../$G/ref_${TAG}_*.hex; do b=$(basename $h); cp $h ref_${b#ref_${TAG}_}; done
xvlog -nolog ../$F ../$G/tb.v $XILINX_VIVADO/data/verilog/src/glbl.v > xvlog.log 2>&1
xelab -nolog -L unisims_ver -L secureip -debug off tb glbl -s sim > xelab.log 2>&1
xsim -nolog sim -runall 2>&1 | grep -E "MISMATCH|SWEEP DONE|RESULT"
