#!/bin/bash
# mk_card_folders_L.sh : card folders L_brand and L_trained (plain copies, nothing submitted); run after time_update_tools_all.sh (needs out_L/p_verify.xclbin)
B=$HOME/lutnn_r3/bitmap; C=$B/card; R2=$HOME/lutnn_r2/bitmap
FS='${FPGA_SUBMIT:-$HOME/fpga-client/fpga-client/fpga-submit}'
mk() { rm -rf $C/$1; mkdir -p $C/$1; cd $C/$1; cp $R2/card/host host; cp $B/gen/in.bin .; chmod +x host; }
# ---- L_brand: template, Brand contents
mk L_brand; cp $B/work/kan_Lt1.xclbin design.xclbin; cp $B/gen/expected_Brand.bin $B/gen/expected_A.bin .
cat > submit.sh <<EOS
#!/bin/bash
# Card job: run manually through the cluster's card submission gate, from this folder.
FS=$FS
\$FS --check design.xclbin host
\$FS design.xclbin host --input in.bin --input expected_Brand.bin --input expected_A.bin -- design.xclbin expected_Brand.bin expected_A.bin
EOS
cat > expect.txt <<'EOS'
Design: architecture L (PolyLUT-style, 16x3-bit inputs, 5x4-bit outputs, 45,632 pin-locked table LUT6, 300 MHz), template with random Brand contents (seed 1101).
Command: ./submit.sh  (pre-check first, then the run)
PASS looks like (stdout, meta/stdout.txt):  RESULT: PASS load=~3500 ms kernel_median=~0.3 ms n=65536 mismatches[expected_Brand.bin]=0 mismatches[expected_A.bin]=65536
  metrics.txt: pass 1, mismatches_expected_Brand.bin 0, mismatches_expected_A.bin 65536 (A and Brand differ in all 65,536 output words by construction), samples 65536. Exit code 0.
FAIL looks like: RESULT: FAIL ... with mismatches[expected_Brand.bin] > 0 and exit code 1 (wrong output), or "host error: ..." exit 3 (xclbin load or kernel error).
EOS
source ~/lutnn_r0/smoke/env.sh >/dev/null 2>&1; mkdir -p $B/xcl
xclbinutil -i $B/work/kan_Lt1.xclbin --replace-section BITSTREAM:RAW:$B/up/L_T.bit -o $B/xcl/kan_L_T.xclbin > $B/work/xclbinutil_LT.log 2>&1
# ---- L_trained: template patched by bitpatch.py to the trained L (families/faithful/L/L_trained.npz)
mk L_trained; cp $B/xcl/kan_L_T.xclbin design.xclbin; cp $B/gen/expected_T.bin expected_T.bin; cp $B/gen/expected_Brand.bin .
cat > submit.sh <<EOS
#!/bin/bash
# Card job: run manually through the cluster's card submission gate, from this folder.
FS=$FS
\$FS --check design.xclbin host
\$FS design.xclbin host --input in.bin --input expected_T.bin --input expected_Brand.bin -- design.xclbin expected_T.bin expected_Brand.bin
EOS
cat > expect.txt <<'EOS'
Design: architecture L template patched by bitpatch.py (no Vivado) and xclbinutil --replace-section to the trained L (families/faithful/L/L_trained.npz, test accuracy 74.22 % on the R2 split). The bitstream is byte-identical to a fresh Vivado write of the same contents (results/L/heldout_L_T.log).
Command: ./submit.sh
PASS looks like:  RESULT: PASS load=~3500 ms kernel_median=~0.3 ms n=65536 mismatches[expected_T.bin]=0 mismatches[expected_Brand.bin]=65536   (exit 0; metrics.txt pass 1)
FAIL looks like: mismatches[expected_T.bin] > 0 with exit 1 (if mismatches[expected_Brand.bin]=0 the old bitstream is still loaded), or "host error: ..." exit 3.
EOS
mk L_random_A; cp $B/out_L/p_verify.xclbin design.xclbin; cp $B/gen/expected_A.bin $B/gen/expected_Brand.bin .
cat > submit.sh <<EOS
#!/bin/bash
# Card job: run manually through the cluster's card submission gate, from this folder.
FS=$FS
\$FS --check design.xclbin host
\$FS design.xclbin host --input in.bin --input expected_A.bin --input expected_Brand.bin -- design.xclbin expected_A.bin expected_Brand.bin
EOS
cat > expect.txt <<'EOS'
Design: L template patched by bitpatch.py to the random set A (seed 2002), built on the cluster with Python 3.6 (byte-identical to the fresh Vivado write of A, results/L/heldout_L.log). Optional second L run.
PASS looks like:  RESULT: PASS ... mismatches[expected_A.bin]=0 mismatches[expected_Brand.bin]=65536 (exit 0)
EOS
chmod +x $C/L_random_A/submit.sh $C/L_brand/submit.sh $C/L_trained/submit.sh; du -sh $C/L_*; sha256sum $C/L_*/design.xclbin
