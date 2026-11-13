#!/usr/bin/env bash
set -eo pipefail
source /home/Xilinx/2025.1/Vivado/settings64.sh >/dev/null; export LM_LICENSE_FILE=2100@rce.iiit.ac.in
J=/home/Xilinx/2025.1/Vivado/tps/lnx64/jre21.0.1_12/bin/java
cd ~/lutnn_r0/kan; R=res_bit_om_ctl
echo "### host $(hostname) $(date +%T)"
$J -Xmx24g -jar ~/rw/rw.jar $(pwd)/rapidwright_test.py $R/tA_routed.dcp $R/tA.bit gen_openml/patch_Brand2.txt $R/rw 2>&1 | grep -vE "^\s*$" | tail -40
echo "### compare with Vivado's patched bitstream (header may differ: ignore offsets <= 512)"
for f in rw_roundtrip rw_patched; do
  echo "-- $f.bit vs Vivado tAtoB.bit: differing bytes beyond header: $(cmp -l $R/$f.bit $R/tAtoB.bit | awk '$1>512' | wc -l)"
  echo "-- $f.bit vs template tA.bit : differing bytes beyond header: $(cmp -l $R/$f.bit $R/tA.bit | awk '$1>512' | wc -l)"
done
echo "-- reference: Vivado tAtoB.bit vs tA.bit differ in $(cmp -l $R/tAtoB.bit $R/tA.bit | awk '$1>512' | wc -l) bytes"
echo "### done $(date +%T)"
