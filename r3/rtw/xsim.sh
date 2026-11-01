#!/usr/bin/env bash
# xsim.sh <netlist.v | top.v> <model dir> [unisim]   : one simulation of the D4 testbench (load A, run, run vs B, load B, run, run vs A).
# Prints the RESULT lines and the wall time. Works in a scratch dir that is removed afterwards.
set -eo pipefail
NET=$(readlink -f $1); M=$(readlink -f $2)
W=$(mktemp -d simx_XXXX); cd $W; cp $M/{in.hex,expA.hex,expB.hex,wA.hex,wB.hex,tb.v} .
T0=$(date +%s)
xvlog -nolog tb.v $NET $XILINX_VIVADO/data/verilog/src/glbl.v > xvlog.log 2>&1 || { tail -20 xvlog.log; exit 1; }
xelab -nolog -mt 8 -L unisims_ver -L secureip -debug off tb glbl -s sim > xelab.log 2>&1 || { tail -20 xelab.log; exit 1; }
T1=$(date +%s)
xsim -nolog sim -runall 2>&1 | grep -E 'RESULT|ERROR|FATAL' || true
echo "SIMTIME elaborate_s $((T1-T0)) run_s $(( $(date +%s)-T1 ))"
cd ..; rm -rf $W
