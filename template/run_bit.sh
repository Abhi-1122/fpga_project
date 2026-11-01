#!/usr/bin/env bash
# env BASE (template dir, default tmpl) TARGET (variant tag, default Brand)
# usage: run_bit.sh <gendir> <part> <resdir> <din_w> <dout_w> ; full-chip bitstream timing: patch path vs recompile paths
set -eo pipefail
source /home/Xilinx/2025.1/Vivado/settings64.sh >/dev/null
export LM_LICENSE_FILE=2100@rce.iiit.ac.in PART=$2 CLK=${CLK:-4.0} DIN_W=$4 DOUT_W=$5
G=$(readlink -f $1); R=$3; mkdir -p $R; cp common.tcl bit_build.tcl patch_bit.tcl chip.v $R/; cd $R
V="vivado -mode batch -nolog -nojournal"; F='^(TIMING|ROUTE|WNS)|ERROR|CRITICAL'
[ -d $G/tmpl_${TARGET:-Brand} ] || python3 ../retarget.py $G ${TARGET:-Brand}
echo "### env $PART clk=$CLK host=$(hostname) $(date +%T)"
echo "### [a] template(A) full flow + bitstream"
MODE=tmpl SRC=$G/${BASE:-tmpl} PREFIX=tA $V -source bit_build.tcl 2>&1 | grep -E "$F"
echo "### [b] PATCH path: open routed template(A) -> set INIT (model Brand) -> write_bitstream"
IN=tA_routed.dcp PATCH=$G/patch_${TARGET:-Brand}.txt PREFIX=tAtoB $V -source patch_bit.tcl 2>&1 | grep -E "$F"
echo "### [c] fresh template compile with Brand baked in (reference for the patched bitstream)"
MODE=tmpl SRC=$G/tmpl_${TARGET:-Brand} PREFIX=tB $V -source bit_build.tcl 2>&1 | grep -E "$F"
echo "### [d] TRADITIONAL recompile with Brand (KANELÉ flow, xpm ROMs) + bitstream"
MODE=orig SRC=$G/orig MEMDIR=$G/orig/mem${TARGET:-Brand} PREFIX=oB $V -source bit_build.tcl 2>&1 | grep -E "$F"
echo "### bitstream comparison (raw .bin)"
ls -l *.bin | awk '{print $5, $9}'
cmp -s tAtoB.bin tB.bin && echo "patched(A->B).bin == fresh template(B).bin : IDENTICAL" || echo "patched(A->B).bin vs fresh template(B).bin : DIFFER ($(cmp -l tAtoB.bin tB.bin 2>/dev/null | wc -l) bytes)"
cmp -s tA.bin tAtoB.bin && echo "template(A).bin == patched(A->B).bin : IDENTICAL (BAD: patch did nothing)" || echo "template(A).bin vs patched(A->B).bin: DIFFER ($(cmp -l tA.bin tAtoB.bin 2>/dev/null | wc -l) bytes differ = the LUT-content bits)"
echo "### done $(date +%T)"
