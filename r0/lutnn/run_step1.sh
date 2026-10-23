#!/usr/bin/env bash
# Run on a compute node. Step 1 smoke test: template -> route -> patch A->B -> exhaustive sim.
set -eo pipefail
source /home/Xilinx/2025.1/Vivado/settings64.sh >/dev/null
export LM_LICENSE_FILE=2100@rce.iiit.ac.in
cd "$(dirname "$0")"
export PART=xcvu9p-flgb2104-2-i CLK=2.0
G=gen; rm -rf out; mkdir -p out; cp -r $G *.tcl sim.sh out/
cd out
echo "### [1] build template with contents A (synth+place+route)"
SRC=$G/template.v PREFIX=tmplA vivado -mode batch -nolog -nojournal -source build.tcl 2>&1 | grep -E "^(TIMING|ROUTE|WNS)|ERROR|CRITICAL" 
echo "### [2] patch routed design A -> B"
IN=tmplA_routed.dcp PATCH=$G/patch_B.tcl PREFIX=patchB vivado -mode batch -nolog -nojournal -source patch.tcl 2>&1 | grep -E "^(TIMING|ROUTE|WNS)|ERROR|CRITICAL"
for f in tmplA_routed.dcp patchB_before.txt patchB_after.txt tmplA_util.rpt patchB_util.rpt; do [ -f $f ] || { echo "FATAL: missing $f"; exit 1; }; done
echo "### [3] placement/routing diff before vs after patch (CELL lines compare LOC/BEL, NET lines compare ROUTE)"
diff <(grep -E '^(NET)' patchB_before.txt) <(grep -E '^(NET)' patchB_after.txt) > route.diff && echo "NET ROUTES IDENTICAL" || { echo "NET ROUTES DIFFER"; head route.diff; }
diff <(grep -E '^CELL' patchB_before.txt | sed 's/ [0-9A-Fx]*$//') <(grep -E '^CELL' patchB_after.txt | sed 's/ [0-9A-Fx]*$//') > cell.diff && echo "CELL LOC/BEL IDENTICAL" || { echo "CELL LOC/BEL DIFFER"; head cell.diff; }
diff <(sed -n '/Slice LUTs/p;/CLB LUTs/p;/Registers/p' tmplA_util.rpt) <(sed -n '/Slice LUTs/p;/CLB LUTs/p;/Registers/p' patchB_util.rpt) && echo "UTILIZATION IDENTICAL"
echo "### [4] exhaustive post-route simulation"
echo -n "A (before patch): "; ./sim.sh tmplA_funcsim.v A $G | tr '\n' ' '; echo
echo -n "B (after patch) : "; ./sim.sh patchB_funcsim.v B $G | tr '\n' ' '; echo
echo -n "negative control (patched netlist vs A refs, must FAIL): "; ./sim.sh patchB_funcsim.v A $G | tr '\n' ' '; echo
echo "### [5] traditional full recompile of B (plain behavioural tables, normal flow)"
SRC=$G/plain_B.v PREFIX=plainB LOCK=0 vivado -mode batch -nolog -nojournal -source build.tcl 2>&1 | grep -E "^(TIMING|ROUTE|WNS)|ERROR|CRITICAL"
echo -n "plain B recompile sim vs B refs: "; ./sim.sh plainB_funcsim.v B $G | tr '\n' ' '; echo
