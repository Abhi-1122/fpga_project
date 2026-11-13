#!/usr/bin/env bash
# usage: run_kan_trained.sh <gendir> <resdir>      (run on a compute node; ~tens of minutes)
set -eo pipefail
source /home/Xilinx/2025.1/Vivado/settings64.sh >/dev/null
export LM_LICENSE_FILE=2100@rce.iiit.ac.in PART=${PART:-xcvu9p-flgb2104-2-i} CLK=${CLK:-1.0}
G=$1; R=$2; mkdir -p $R; cp common.tcl build_kan.tcl patch_kan.tcl $R/; cd $R
V="vivado -mode batch -nolog -nojournal"
F='^(TIMING|ROUTE|WNS|PATCH_CELLS|READBACK|LOCK_PINS|TEMPLATE_LUT6)|ERROR|CRITICAL'
cmpl() { # cmpl <a.log> <b.log> <label>
  n=$(diff $1 $2 | grep -c '^<' || true); l=$(wc -l < $1)
  [ "$n" = 0 ] && echo "COMPARE $3: IDENTICAL ($l output words)" || echo "COMPARE $3: DIFFER ($n of $l words)"; }
echo "### env: $PART clk=$CLK  host=$(hostname)  start=$(date +%T)"
echo "### [1] golden RTL simulations (original KANELÉ RTL + xpm ROMs)"
for t in A Brand Bpert; do ../sim_kanele.sh golden ../$G $t golden_$t.log >/dev/null; echo "golden_$t: $(wc -l < golden_$t.log) words, $(sort -u golden_$t.log | wc -l) distinct"; done
echo "### [2] build TEMPLATE with model A (synth+opt+place+route+phys_opt)"
MODE=tmpl DIR=../$G PREFIX=tmplA $V -source build_kan.tcl 2>&1 | grep -E "$F"
../sim_kanele.sh net ../$G tmplA_funcsim.v tmplA.log >/dev/null; cmpl golden_A.log tmplA.log "template(A) post-route netlist vs golden A"
for tag in Brand Bpert; do
  echo "### [3] PATCH routed template A -> $tag (no synth/place/route)"
  IN=tmplA_routed.dcp PATCH=../$G/patch_$tag.txt PREFIX=p$tag $V -source patch_kan.tcl 2>&1 | grep -E "$F"
  diff <(grep '^NET' p${tag}_before.txt) <(grep '^NET' p${tag}_after.txt) >/dev/null && echo "NET ROUTES: IDENTICAL before/after patch" || echo "NET ROUTES: DIFFER"
  diff <(grep '^CELL' p${tag}_before.txt | awk '{print $2,$3,$4,$5}') <(grep '^CELL' p${tag}_after.txt | awk '{print $2,$3,$4,$5}') >/dev/null && echo "CELL LOC/BEL: IDENTICAL before/after patch" || echo "CELL LOC/BEL: DIFFER"
  diff <(grep -E 'CLB LUTs|CLB Registers|F7 Muxes|F8 Muxes' tmplA_util.rpt) <(grep -E 'CLB LUTs|CLB Registers|F7 Muxes|F8 Muxes' p${tag}_util.rpt) >/dev/null && echo "UTILIZATION: IDENTICAL before/after patch" || echo "UTILIZATION: DIFFER"
  ../sim_kanele.sh net ../$G p${tag}_funcsim.v p$tag.log >/dev/null
  cmpl golden_$tag.log p$tag.log "patched($tag) post-route netlist vs golden $tag"
  cmpl golden_A.log p$tag.log "negative control: patched($tag) vs golden A (must DIFFER)"
done
echo "### [4] TRADITIONAL full recompile with model Brand (KANELÉ's own flow, xpm ROMs)"
MODE=orig DIR=../$G MEMTAG=Brand PREFIX=fBrand $V -source build_kan.tcl 2>&1 | grep -E "$F"
../sim_kanele.sh net ../$G fBrand_funcsim.v fBrand.log >/dev/null; cmpl golden_Brand.log fBrand.log "fresh-compile(Brand) post-route netlist vs golden Brand"
echo "### utilization / timing summary"
for p in tmplA pBrand pBpert fBrand; do echo "-- $p"; grep -E "^\| CLB LUTs|^\| CLB Registers|^\| F7 Muxes|^\| F8 Muxes|^\| CARRY8|RAMB" ${p}_util.rpt | head -6; done
for p in tmplA fBrand; do echo "-- $p timing"; grep -E "Worst Slack" ${p}_timing.rpt | head -1; done
echo "### done $(date +%T)"
