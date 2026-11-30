#!/usr/bin/env bash
# xsim.sh <netlist.v | top.v> <model dir> [E1.hex E2.hex]   : one simulation of the strmatch testbench (tb.v of the model dir).
# E1/E2 default expA.hex/expB.hex (file names inside the model dir). Writable variants: load A, run vs E1, run vs E2 (negative control), load B, run vs E2, run vs E1 (negative control).
# Static netlists (no loads): run vs E1, run vs E2 (negative control). Prints RESULT lines and the wall time; scratch dir removed afterwards.
set -eo pipefail
NET=$(readlink -f $1); M=$(readlink -f $2); E1=${3:-expA.hex}; E2=${4:-expB.hex}
W=$(mktemp -d simx_XXXX); cd $W; cp $M/{in.hex,tb.v} .; cp $M/$E1 e1.hex; cp $M/$E2 e2.hex; cp $M/wA.hex $M/wB.hex . 2>/dev/null || true
T0=$(date +%s)
xvlog -nolog tb.v $NET $XILINX_VIVADO/data/verilog/src/glbl.v > xvlog.log 2>&1 || { tail -20 xvlog.log; exit 1; }
XL=""; [ "$(basename $NET)" = top.v ] && XL="-L xpm"   # behavioural xpm only; funcsim netlists are self-contained (-L xpm breaks them)
xelab -nolog -mt 8 -L unisims_ver -L secureip $XL -debug off tb glbl -s sim > xelab.log 2>&1 || { tail -20 xelab.log; exit 1; }
T1=$(date +%s)
xsim -nolog sim -runall 2>&1 | grep -E 'RESULT|ERROR|FATAL' || true
echo "SIMTIME elaborate_s $((T1-T0)) run_s $(( $(date +%s)-T1 ))"
cd ..; rm -rf $W
