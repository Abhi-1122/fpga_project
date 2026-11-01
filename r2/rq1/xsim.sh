#!/usr/bin/env bash
# xsim.sh <funcsim.v> <tb.v> <in.hex> <exp1.hex> [exp2.hex ...]  -> prints "RESULT label expfile compared= mismatches=" per expected file
set -eo pipefail
NET=$(readlink -f $1); TB=$(readlink -f $2); IN=$(readlink -f $3); shift 3
W=$(mktemp -d simx_XXXX); cd $W; cp $IN in.hex
xvlog -nolog $NET $TB $XILINX_VIVADO/data/verilog/src/glbl.v > xvlog.log 2>&1
xelab -nolog -L unisims_ver -L secureip -debug off tb glbl -s sim > xelab.log 2>&1
for E in "$@"; do
  EF=$(readlink -f $E)
  echo "SIM $(basename $NET) vs $(basename $E): $(xsim -nolog sim -runall -testplusarg EXP=$EF 2>&1 | grep -E 'RESULT|MISMATCH|ERROR' | sort -r | head -4 | tr '\n' ' ')"
done
cd ..; rm -rf $W
