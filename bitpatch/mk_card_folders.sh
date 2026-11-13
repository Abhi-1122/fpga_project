#!/bin/bash
# mk_card_folders.sh : assemble the card folders under ~/lutnn_r3/bitmap/card/ (cluster, plain file copies; nothing is submitted)
B=$HOME/lutnn_r3/bitmap; C=$B/card; R2=$HOME/lutnn_r2/bitmap; R1=$HOME/lutnn_r1/hw
FS='${FPGA_SUBMIT:-$HOME/fpga-client/fpga-client/fpga-submit}'
mk() { rm -rf $C/$1; mkdir -p $C/$1; }
# ---- swap_full : template t3 (Brand) -> bitpatch-built full xclbin (A), downtime
mk swap_full; cd $C/swap_full
cp $R1/kan_t3.xclbin design.xclbin; cp $R2/xclbin_bp/kan_t3A_bp.xclbin next.xclbin; cp $B/swap_host .
cp $R2/card/in.bin $R2/card/expected_Brand.bin $R2/card/expected_A.bin .
cat > submit.sh <<EOS
#!/bin/bash
# Card job: run manually through the cluster's card submission gate, from this folder.  Step 1 is the pre-check (no card use).
FS=$FS
\$FS --check design.xclbin swap_host
\$FS design.xclbin swap_host --input in.bin --input expected_Brand.bin --input expected_A.bin --input next.xclbin -- design.xclbin next.xclbin expected_Brand.bin expected_A.bin
EOS
chmod +x submit.sh swap_host
# ---- swap_diff / swap_diff_viv : template t3 (Brand) -> difference bitstream (A)
for v in diff:kan_t3_diffA diff_viv:kan_t3_diffA_keep; do n=${v%%:*}; x=${v##*:}; mk swap_$n; cd $C/swap_$n
  cp $R1/kan_t3.xclbin design.xclbin; cp $B/xcl/$x.xclbin next.xclbin; cp $B/swap_host .
  cp $R2/card/in.bin $R2/card/expected_Brand.bin $R2/card/expected_A.bin .
  cp $C/swap_full/submit.sh submit.sh; chmod +x swap_host submit.sh; done
# ---- ffff_inv : t3 V2 with the FFFF rule inverted
mk ffff_inv; cd $C/ffff_inv
cp $B/xcl/kan_t3_V2inv.xclbin design.xclbin; cp $R2/card/host host; cp $R2/card/in.bin $R2/card/expected_Brand.bin .
[ -f $B/gen/expected_t3_V2.bin ] && cp $B/gen/expected_t3_V2.bin expected_V2.bin
cat > submit.sh <<EOS
#!/bin/bash
# Card job: run manually through the cluster's card submission gate, from this folder.
FS=$FS
\$FS --check design.xclbin host
\$FS design.xclbin host --input in.bin --input expected_V2.bin --input expected_Brand.bin -- design.xclbin expected_V2.bin expected_Brand.bin
EOS
chmod +x submit.sh host
du -sh $C/*; sha256sum $C/*/design.xclbin $C/*/next.xclbin 2>/dev/null
# ---- expect.txt for the t3 folders
cat > $C/swap_full/expect.txt <<'EOS'
Design: t3 (OpenML KANELE template, Brand) loaded first as design.xclbin, then next.xclbin = bitpatch.py-built full xclbin for model A (the one that passed on the card on 1 Nov).
Command: ./submit.sh
PASS looks like (stdout):
  FIRST: uuid=... load=~3500 ms run0=... median=~0.3 ms mismatches=0
  SECOND: uuid=... same_uuid_as_first=0 load=~3500 ms release=... resetup=... run0=... median=~0.3 ms mismatches=0 (vs first expected: ~65533)
  RESULT: PASS first_mismatches=0 second_mismatches=0 swap_total=... ms (release + load + resetup + run0)     exit 0
metrics.txt: last_first_output_to_first_second_output_ms = the downtime figure; second_load_ms, second_resetup_ms separately.
FAIL: first_mismatches > 0 (template not loaded), second_mismatches > 0 (patched content not active: if "vs first expected" = 0 the old design is still running), or "host error: ..." exit 3.
EOS
cat > $C/swap_diff/expect.txt <<'EOS'
Design: t3 template loaded first, then next.xclbin = difference xclbin made by bitdiff.py (only the 180 changed LUT-INIT frames, 0.76 MB bitstream). RISK TO THE SHARED CARD: loading a partial stream that touches only some frames is untested; ask the user before submitting.
Command: ./submit.sh
PASS looks like: as swap_full (FIRST ... mismatches=0, SECOND ... mismatches=0, RESULT: PASS, exit 0); the load time should be shorter than for the 30 MB xclbin if the load cost depends on the bitstream size.
A FAILED LOAD looks like one of:
  (a) stdout stops after the FIRST line, stderr/meta/stderr.txt has "host error: ..." from load_xclbin, exit code 3; metrics_first.txt exists (first design ran). The card may then hold a partially written or unconfigured ULP and the NEXT submission (even a known-good xclbin) can fail to load until the card is re-programmed by staff;
  (b) the load returns but SECOND shows mismatches > 0: "vs first expected" = 0 means the old template bitstream is still active (the partial stream was ignored), otherwise garbage (partial write applied wrongly);
  (c) a kernel timeout / hang (run does not finish within the 5-minute cap): meta/status timeout or killed.
EOS
cat > $C/swap_diff_viv/expect.txt <<'EOS'
Design: as swap_diff but the bitstream keeps the frame events of the unchanged frame sections (1.86 MB, structure closer to Vivado's own difference bitstream). Same risk and failed-load description as swap_diff; ask the user before submitting; submit swap_diff OR this one first, not both in one session.
PASS: as swap_full. FAILED LOAD: as in swap_diff/expect.txt.
EOS
cat > $C/ffff_inv/expect.txt <<'EOS'
Design: t3 with the contents V2 written with the FFFF rule inverted (a different multi-frame-write grouping, same frame contents; the frame image equals Vivado's, results/ffff_t3_V2.log). Host: r1 host (design.xclbin = this xclbin).
Command: ./submit.sh
PASS looks like:  RESULT: PASS load=~3500 ms kernel_median=~0.3 ms n=65536 mismatches[expected_V2.bin]=0 mismatches[expected_Brand.bin]=65528   exit 0
FAIL: mismatches[expected_V2.bin] > 0 (exit 1) or "host error" exit 3.
EOS
