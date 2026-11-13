#!/usr/bin/env bash
set -eo pipefail
source /home/Xilinx/2025.1/Vivado/settings64.sh >/dev/null
export LM_LICENSE_FILE=2100@rce.iiit.ac.in PART=xcvu9p-flgb2104-2-i CLK=4.0 DIN_W=96 DOUT_W=30
cd ~/lutnn_r0/kan; G=$(readlink -f gen_openml); R=res_bit_om_dpr; mkdir -p $R; cp common.tcl bit_build.tcl patch_bit.tcl patch_diff_partial.tcl chip.v $R/; cd $R
V="vivado -mode batch -nolog -nojournal"; F='^(TIMING|ROUTE|WNS|DIFFPR)|ERROR|CRITICAL|Reference'
echo "### [a] dense template (contents Brand) full flow + bitstream (reference)"
MODE=tmpl SRC=$G/tmpl_Brand PREFIX=tA $V -source bit_build.tcl 2>&1 | grep -E "$F"
echo "### [b] patch to Brand2, write FULL bitstream"
IN=tA_routed.dcp PATCH=$G/patch_Brand2.txt PREFIX=full $V -source patch_bit.tcl 2>&1 | grep -E "$F"
echo "### [c] patch to Brand2, write DIFFERENCE-BASED partial bitstream vs tA.bit"
IN=tA_routed.dcp REF=tA.bit PATCH=$G/patch_Brand2.txt PREFIX=dpr $V -source patch_diff_partial.tcl 2>&1 | grep -E "$F"
ls -la *.bin *.bit 2>/dev/null | awk '{print $5, $9}'
echo "### done $(date +%T)"
