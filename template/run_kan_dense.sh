#!/usr/bin/env bash
# usage: run_kan_dense.sh <gendir> <resdir> [fresh]    DENSE-placeholder template (contents = Brand) -> patch to real model A and to Bpert
set -eo pipefail
source /home/Xilinx/2025.1/Vivado/settings64.sh >/dev/null
export LM_LICENSE_FILE=2100@rce.iiit.ac.in PART=${PART:-xcvu9p-flgb2104-2-i} CLK=${CLK:-1.0}
G=$1; R=$2; mkdir -p $R; cp common.tcl build_kan.tcl patch_kan.tcl $R/; cd $R
V="vivado -mode batch -nolog -nojournal"
F='^(TIMING|ROUTE|WNS|WNS_BEFORE_PATCH|PATCH_CELLS|READBACK|LOCK_PINS|TEMPLATE_LUT6)|ERROR|CRITICAL'
cmpl() { n=$(diff $1 $2 | grep -c '^<' || true); l=$(wc -l < $1)
  [ "$n" = 0 ] && echo "COMPARE $3: IDENTICAL ($l output words)" || echo "COMPARE $3: DIFFER ($n of $l words)"; }
echo "### env: $PART clk=$CLK host=$(hostname) start=$(date +%T)"
for t in A Brand Bpert; do ../sim_kanele.sh golden ../$G $t golden_$t.log >/dev/null; echo "golden_$t: $(wc -l < golden_$t.log) words, $(sort -u golden_$t.log | wc -l) distinct"; done
echo "### [1] build DENSE-placeholder template (contents = random model Brand): synth+opt+place+route+phys_opt"
MODE=tmpl DIR=../$G TMPLDIR=tmpl_Brand PREFIX=tmplD $V -source build_kan.tcl 2>&1 | grep -E "$F"
../sim_kanele.sh net ../$G tmplD_funcsim.v tmplD.log >/dev/null; cmpl golden_Brand.log tmplD.log "dense template(Brand) post-route netlist vs golden Brand"
for tag in A Bpert; do
  echo "### [2] PATCH routed dense template -> $tag"
  IN=tmplD_routed.dcp PATCH=../$G/patch_$tag.txt PREFIX=d$tag $V -source patch_kan.tcl 2>&1 | grep -E "$F"
  diff <(grep '^NET' d${tag}_before.txt) <(grep '^NET' d${tag}_after.txt) >/dev/null && echo "NET ROUTES: IDENTICAL before/after patch" || echo "NET ROUTES: DIFFER"
  diff <(grep '^CELL' d${tag}_before.txt | awk '{print $2,$3,$4,$5}') <(grep '^CELL' d${tag}_after.txt | awk '{print $2,$3,$4,$5}') >/dev/null && echo "CELL LOC/BEL: IDENTICAL before/after patch" || echo "CELL LOC/BEL: DIFFER"
  diff <(grep -E 'CLB LUTs|CLB Registers|F7 Muxes|F8 Muxes' tmplD_util.rpt) <(grep -E 'CLB LUTs|CLB Registers|F7 Muxes|F8 Muxes' d${tag}_util.rpt) >/dev/null && echo "UTILIZATION: IDENTICAL before/after patch" || echo "UTILIZATION: DIFFER"
  ../sim_kanele.sh net ../$G d${tag}_funcsim.v d$tag.log >/dev/null
  cmpl golden_$tag.log d$tag.log "patched($tag) post-route netlist vs golden $tag"
done
if [ "$3" = fresh ]; then
  echo "### [3] TRADITIONAL full recompile (KANELÉ flow, xpm ROMs) with Brand"
  MODE=orig DIR=../$G MEMTAG=Brand PREFIX=fBrand $V -source build_kan.tcl 2>&1 | grep -E "$F"
  ../sim_kanele.sh net ../$G fBrand_funcsim.v fBrand.log >/dev/null; cmpl golden_Brand.log fBrand.log "fresh-compile(Brand) post-route netlist vs golden Brand"
fi
echo "### utilization"
for p in tmplD dA dBpert fBrand; do [ -f ${p}_util.rpt ] && { echo "-- $p"; grep -E "^\| CLB LUTs|^\| CLB Registers|^\| F7 Muxes|^\| F8 Muxes" ${p}_util.rpt | head -4; }; done
echo "### done $(date +%T)"
