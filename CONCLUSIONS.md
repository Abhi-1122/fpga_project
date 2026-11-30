# Conclusions and how they were reached

Each conclusion below states the claim with its key number, the experiments behind it, the reasoning from numbers to claim (including alternative explanations that were ruled out), the evidence files and the confidence. Full tables are in [REPORT.md](REPORT.md); reruns are described in [REPRODUCE.md](REPRODUCE.md). Paths are relative to the repository root. Conclusion 14 is a design rule derived from conclusions 4, 7 and 8; it is not a claim about any application.

| # | Conclusion | Key number |
|---|---|---|
| 1 | INIT-only patching of a routed template is exact | 0 mismatches in 65,536 outputs in every one of 13 card runs; no route or placement change |
| 2 | Updates need no Vivado | `bitpatch.py` 2 to 8 s against 525 to 541 s (Vivado patch) and 50 to 90 min (link); byte-identical on 26 of 27 held-out sets |
| 3 | A difference bitstream loads on the card | 0.76 MB; swap 3.96 s to 2.39 s |
| 4 | Cost of updatability grows with table width but stays modest for learned tables | 1.00 at k = 6 to 1.42 at k = 12; L 1.29; no consistent timing penalty |
| 5 | Dead neurons must be pruned by the generator | otherwise 1.4 to 3.6x |
| 6 | Learned tables use all address bits | smooth-table curve (2.85x at k = 12) overestimates |
| 7 | Runtime-writable LUTs cost more and hold less | RAM64M8 1.21 to 1.33x, CFGLUT5 about 2x; 22.6 against 52.5 Mbit; card rewrite 0.34 ms |
| 8 | Link-time effect of the template is small and size dependent | +7% (781 LUT6), -6% (45,632 LUT6) |
| 9 | The template path pays from a few models | break-even N = 4 (OpenML) |
| 10 | byteman and bitman do not give this update alone | byteman edits words only; no map, ECC, CRC |
| 11 | Faithful ports reach published accuracy | within 0.3 points on the official split |
| 12 | The FFFF rule changes layout; contents stay identical | inverted rule: image-equal, card PASS |
| 13 | The map must be learned; prjuray does not cover xcu50 | 28 to 38 Vivado writes per template |
| 14 | Design-space rule: template for model-sized updates, LUTRAM for fast small ones | follows from 4, 7, 8 |
| 15 | On ISP traffic a frozen LUT-network classifier decays over months and retraining recovers it; three weeks show no update need | January model -0.251 by December, November model +0.241 over it (`poly_s`, balanced accuracy) |
| 16 | Retraining part of the network recovers most of the drift; choosing tables by frame shrinks the update | 20% of neurons: 57 to 84% recovered; frame-aware 972 of 3,504 frames against 2,550 (importance) |
| 17 | The template carries over to signature matching, with the same trade-offs | 64 signatures, 8 to 64 bytes per cycle: template meets 300 MHz at every width, 0 mismatches after patching to two signature sets; 2.0 to 2.6x the LUTs of a compiled-in bit-sliced matcher |

## 1. INIT-only patching of a routed template is exact

**Conclusion.** Rewriting the INIT values of the table LUT6 cells of a routed, content-independent template gives exactly the network of the new contents: 0 mismatches in 65,536 output words on a real Alveo U50 in every card run (OpenML 781 and CERNBox 5,416 table LUT6 by the Vivado path, both again by `bitpatch.py`, L with 45,632 table LUT6), with no change of routing, placement or timing.

**How it was reached.**
- *Simulation (R0, xcvu9p).* A template was built once (explicit `LUT6`/`MUXF` cells, `DONT_TOUCH`, `LOCK_PINS`, dense random contents), routed, then patched with the trained contents (A), a perturbed model (Bpert) and random models. After patching: INIT read-back 781/781 and 5,416/5,416, `LOCK_PINS` intact, identical routes, LOC/BEL and utilisation, and the post-route netlist equals the original KANELE RTL on 20,040 words for every target. A negative control (old-model output) differed on 19,957 and 18,660 of 20,040 words, so a pass is not an artefact of a stuck output. The bitstream written after patching was byte-identical to a fresh compile of the same contents for four designs (2,048 to 98,304 LUT6).
- *Families (R2/R3, xcu50).* 24 models (KANELE, PolyLUT-, NeuraLUT-, DWN-style, faithful ports, L): trained netlist, random template and patched template each simulated post-route against an integer golden model on 10,000 to 15,000 vectors, 0 mismatches; negative controls mismatched on 14,895 to 15,000 of 15,000; `check_patch.txt` reports identical net routes and cell locations; template slack before and after patching differs by at most 0.001 ns.
- *Card.* The OpenML template (built twice) matched its golden (0 of 65,536), and the same routed design with 781 INITs rewritten and no synthesis, placement or routing matched golden A (0 of 65,536) and differed from the Brand output in 65,533 words, so the card ran the new contents. The same holds for CERNBox (65,531 differing words between the models), for the `bitpatch.py` xclbins, for L (template 0 of 65,536, trained contents 0 of 65,536, 65,536 words differing between them) and for the runtime-writable kernel.
- *Why dense contents.* With the template built from the trained tables, slack was +0.012 ns before and -0.299 ns after patching; reopening the unpatched checkpoint gave +0.012 ns, which isolated the cause to contents (logically irrelevant LUT inputs are ignored by timing analysis). The dense template has content-invariant slack (-0.012 ns OpenML, -0.069 ns CERNBox at 1.0 ns).

**Evidence.** [`template/results/`](template/results/) (R0 logs), [`hw/checkpoint1/results/`](hw/checkpoint1/results/), [`hw/results/card_cb/`](hw/results/card_cb/), [`bitpatch/results/card/`](bitpatch/results/card/), [`families/simplified/results_pr/`](families/simplified/results_pr/), [`families/faithful/results/`](families/faithful/results/); [REPORT.md sections 2, 3, 5.2](REPORT.md).

**Confidence and caveats.** Strong for the designs tested. Simulation is functional (zero-delay netlist), not timing simulation; card checks use 65,536 random vectors, one run each; the design set is KANELE, three simplified families and L, all on one board model; all of these results depend on the dense-template rule.

## 2. Updates without Vivado: seconds instead of minutes

**Conclusion.** A Python writer (`bitpatch.py`, standard library) produces the new partial bitstream byte-identically to a fresh Vivado write on 9 of 9 (t3) and 8 of 8 (cbt1) held-out content sets and on 9 of 10 sets for L (V3 refused), in 2.1 to 3.3 s for the two kernels and 4.6 to 8.0 s for L, against 524.7 to 541.4 s for the Vivado patch path and 50 to 90 min for a full link.

**How it was reached.**
- *Learning the map.* About 30 Vivado `write_bitstream -cell level0_i/ulp` runs per template (binary-code runs, all-zero, all-ones, 50% and 90% zeroed, random, single-cell) were decoded: every logical INIT bit was assigned to its physical frame bit (49,984 of 49,984; 346,624 of 346,624; 2,920,448 of 2,920,448), ECC columns were solved by elimination with 0 inconsistent equations, and the CRCs were reproduced by linearity.
- *Held-out test.* Content sets never read by the learning code (A, Bpert, Brand2, H20, V1 to V4 for t3; A, Bpert, H20, V1 to V4 for cbt1; HA, HB, HC, V1, V2, V4, H20 and the trained L for L) were written both by `bitpatch.py` and by Vivado in a separate session after the map was frozen, and compared byte by byte after the header (only date and time differ). One empirical layout rule was derived from the training streams and frozen; one held-out set (t3 V2) exercises it and was reproduced.
- *Independent checks.* An independent decoder (`framedec`) expands the output into a frame image and compares it with the template plus mapped bits; the check is on by default and rejected three deliberately corrupted streams. The outputs equal the Vivado-written 26 Oct streams except 4 time bytes. The bitpatch xclbins passed on the card (0 of 65,536).
- *Timing.* Median of 5 on a cluster node: 3.165 s (t3) and 3.323 s (cbt1) with the read-back check, 2.09 and 2.07 s without; L 8.00 s and 4.63 s. The check costs 1.1 to 1.3 s.
- *Refusals.* L V3 (structured half-word patterns that make frames equal) was refused rather than guessed, because section 1 has no layout model; this counts as a failure of the writer. The same gap makes `bitpatch.py` refuse the CESNET-TLS `poly_L` traffic models (January, December and the partial updates of conclusion 16) as full bitstreams; difference files for them are written by the `bitdiff.py` functions.

**Evidence.** [`bitpatch/results/heldout_t3.log`](bitpatch/results/heldout_t3.log), [`heldout_t3_valid.log`](bitpatch/results/heldout_t3_valid.log), [`heldout_cbt1.log`](bitpatch/results/heldout_cbt1.log), [`heldout_cbt1_valid.log`](bitpatch/results/heldout_cbt1_valid.log), [`L/heldout_L.log`](bitpatch/results/L/heldout_L.log), [`selftest_t3.log`](bitpatch/results/selftest_t3.log), [`bp_time_cluster.log`](bitpatch/results/bp_time_cluster.log), [`bpt_L.log`](bitpatch/results/bpt_L.log), [`r1_reference_check.log`](bitpatch/results/r1_reference_check.log), [`hw/results/patch_t3A.log`](hw/results/patch_t3A.log); [REPORT.md sections 4.1, 4.4](REPORT.md).

**Confidence and caveats.** Byte identity on held-out sets is strong evidence for these templates and content families; random contents and the trained JSC models are covered; adversarial structured sets and the trained traffic models are not (refused). A map is tied to one routed template. The read-back check shares packet, ECC and CRC models with the writer. The Vivado figure is a single-session measurement; timing medians come from nodes with different load (load 4.4 to 18).

## 3. A difference bitstream loads on the card, and most of the load time is fixed overhead

**Conclusion.** Writing only the 180 changed frames gives a 0.76 MB stream (2.5% of the file; 0.24% of the frames) that loads through XRT and takes effect: the swap from the template to model A takes 2,392.7 ms against 3,962.4 ms for the full bitpatch xclbin, so about 60% of the time remains with a stream 40 times smaller, i.e. most of the load time is fixed XRT/shell overhead.

**How it was reached.** `bitdiff.py` keeps the template's skeleton, replaces frame writes by plain runs of the changed frames and recomputes ECC, all six CRC checks, `SW_CRC` and the length. Four checks: (1) an independent decoder replays the written frames onto the template image and compares with the decoded Vivado golden (0 mismatches over 77,185 to 77,270 frames, seven file/set combinations); (2) all CRC checks recomputed (6 of 6 valid); (3) every frame written is also written by Vivado's own difference stream at the same address with the same content (0 frames written only by `bitdiff.py`, 0 different; Vivado writes about 4,900 more frames); (4) a one-word corruption is detected (1 mismatch). Frame addresses were certified by walking from anchors (leave-one-out on 8,000 anchors: 7,953 reproduced, 0 wrong, 47 not certifiable). On the card, `swap_host` loads the template, runs, releases, loads the next xclbin and runs again, for the full and the difference variants; both second designs matched model A (0 of 65,536) and differed from the first in 65,533 words, with different UUIDs, so the card ran the new bitstream.

**Evidence.** [`bitpatch/results/e2_*.log`](bitpatch/results/), [`L/e2_L_*.log`](bitpatch/results/L/), [`precheck_diff_t3A.log`](bitpatch/results/precheck_diff_t3A.log), [`farwalk_loo.log`](bitpatch/results/farwalk_loo.log), [`card/fpga-results-20261101-220516-*`](bitpatch/results/card/), [`card/fpga-results-20261101-220612-*`](bitpatch/results/card/); [REPORT.md sections 4.5, 4.9](REPORT.md).

**Confidence and caveats.** Two card runs; the run-to-run spread of the load time is unmeasured, so "most of the load is overhead" is an observation, and no decomposition of the load time was made. The padding block lengths are copied from Vivado's difference stream (the reason for the padding was not established; shorter padding was not tried). Frames Vivado writes that the model could not address were not verified. Tested for t3 on the card only; cbt1 and L streams passed the offline checks.

## 4. The cost of updatability grows with table width but stays modest for learned tables

**Conclusion.** Template over trained LUT count is 1.00 to 1.02 at k = 6, 1.03 to 1.05 at k = 8, 1.12 to 1.13 at k = 10 and 1.16 to 1.30 at k = 12 for the simplified PolyLUT-, NeuraLUT- and DWN-style models; the faithful ports give 1.28 to 1.30 (PolyLUT JSC-M Lite), 1.40 to 1.42 (NeuraLUT JSC-2L) and 0.98 to 1.04 (DWN, k = 6); the 45,632-LUT6 model L gives 1.293; KANELE gives 1.06 (OpenML) and 1.33 (CERNBox). No consistent timing penalty was found.

**How it was reached.** 16 simplified and 8 faithful models were each built twice with the same Vivado script, wrapper and I/O registering: as a trained netlist (free optimisation) and as a dense-random template patched to the trained contents (explicit LUT6, `-no_lc`, `LOCK_PINS`, `DONT_TOUCH`). The ratio of CLB LUTs is the cost. The comparison is symmetric except for the template additions, which are the quantity being measured, and `-no_lc` can only add LUTs to the template, so ratios are conservative. Timing: WNS at 3.333 ns varied between -0.75 and +0.78 ns with no consistent sign, WNS before and after patching was equal, and at 1.0 ns (four models) the difference was -0.07 to +0.05 ns. The faithful ports were added to test whether the simplified models understated or overstated the cost on models of published quality: the k = 12 PolyLUT ratio (1.28 to 1.30) matches the simplified one (1.263), NeuraLUT is higher (1.40 to 1.42), and L (4x more neurons, same width) does not raise the ratio (1.293), so within the range tested the ratio depends on table width and content statistics, and network size has no visible effect.

**Evidence.** [`families/simplified/results_pr/summary.csv`](families/simplified/results_pr/summary.csv), [`results_clk1/summary.csv`](families/simplified/results_clk1/summary.csv), [`families/faithful/results/summary.csv`](families/faithful/results/summary.csv), [`families/simplified/cost_vs_width.png`](families/simplified/cost_vs_width.png), [`families/faithful/cost_vs_width.png`](families/faithful/cost_vs_width.png); [REPORT.md sections 5.2, 5.4, 5.5](REPORT.md).

**Confidence and caveats.** Single placement and seed per design, out-of-context flow, not `v++` links; WNS differences below about 0.1 to 0.3 ns are not significant and run-to-run spread was not measured, so "no timing penalty" means none detectable at this resolution. The higher NeuraLUT ratio and the KANELE CERNBox 1.33 were not explained. The trained netlists use `case` ROMs; another coding style could change the trained LUT count.

## 5. Dead neurons must be pruned by the generator

**Conclusion.** A template generated without removing neurons that cannot reach an output is 1.39 to 3.62 times the trained LUT count for PolyLUT/NeuraLUT-style models, against 1.00 to 1.30 when both netlists omit them; the generator must omit unreachable neurons.

**How it was reached.** The first full run left unreachable neurons in both netlists. Synthesis deleted them from the trained netlist while the `DONT_TOUCH` template cells kept them, giving ratios of 2.36 (`poly_w6`), 3.62 (`poly_w6b3`) and 2.10 (`poly_w12b3`). The table statistics exposed the anomaly (all bits with full support yet a trained LUT count below the table-bit count). Connectivity is fixed at template time, so the dead set is known then and its contents can never matter; `ir.prune` removes it from both netlists and `mk_model.py` asserts that the pruned golden equals the unpruned golden on all vectors. The 16 models were rebuilt; the unpruned run is kept as a supplement.

**Evidence.** [`families/simplified/results/summary.csv`](families/simplified/results/summary.csv) (unpruned), [`results_pr/summary.csv`](families/simplified/results_pr/summary.csv); [REPORT.md section 5.3](REPORT.md).

**Confidence and caveats.** One wiring seed: a different seed changes the pruned size, not the method. DWN has no dead neurons.

## 6. Learned tables use all their address bits, so the smooth-table curve overestimates the cost

**Conclusion.** The R0 post-synthesis curve (1.14, 1.33, 1.77, 2.85 for k = 6, 8, 10, 12) is an upper bound for compressible contents; learned tables have 0% constant output bits and full support (100% for k >= 8), so synthesis has nothing to drop and the measured ratios at k = 10 and 12 (1.12 and 1.16 to 1.30) lie below it.

**How it was reached.** R0 swept a single table of 4 to 12 address bits with random and smooth (tanh) contents: the template cost doubles with each address bit, while synthesis shrinks smooth tables (191 against 544 LUT6 at k = 12) and not random ones (584 against 544). Real KANELE tables gave 1.06 to 1.33. R2 then measured the support of every learned table (`table_stats.csv`) and found full support, so the full-model ratios sit below the smooth curve.

**Evidence.** [`template/results/sweep_summary.txt`](template/results/sweep_summary.txt), [`families/simplified/results/table_stats.csv`](families/simplified/results/table_stats.csv); [REPORT.md sections 5.1, 5.2](REPORT.md).

**Confidence and caveats.** The explanation (full support) is consistent with the numbers but was not tested by constructing a smooth-table model of the same architecture.

## 7. Runtime-writable baselines cost more LUTs and hold less data; the write is microseconds to a millisecond

**Conclusion.** LUTRAM from explicit RAM64M8 costs 1.21 to 1.33 times the template (inferred LUTRAM 1.9 to 2.5, CFGLUT5 about 2.0), the device holds about 2.3 times more table data as a template (52.5 against 22.6 Mbit for RAM64M8, 19.1 and 12.9 for the others), writes take 3 us to 1.39 ms for RAM64M8 and 0.85 to 54.6 us for CFGLUT5, a card rewrite took 0.341 ms (inferred LUTRAM, 77,824 entries), and only the template of the large model L meets 300 MHz.

**How it was reached.** Three writable implementations of the same R2 netlists were generated (only the table implementation differs) and built with the R2 flow for six models and for L. Cost is the CLB LUT count over the template of the same model; update time is cycles of the generated write sequence at 300 MHz; capacity is a linear extrapolation of the L build to the device's 871,680 LUTs (403,200 usable as memory). Function was checked by post-route simulation with tables zeroed at the start (load A, rewrite to B, two negative controls) for 19 builds, so the zero-mismatch results cannot come from initial values. Timing: all R2-size builds met 3.333 ns; L missed it in all three writable forms (RAM64M8 -0.268 ns, inferred -0.812 ns, CFGLUT5 -0.009 ns) while the L template had +0.188 ns. An earlier per-neuron RAM64M8 packing (1.16 to 1.26x at k >= 10, 4.0 to 7.5x at small k) was replaced by cross-neuron packing (7 slices per primitive, fill at least 92%) and its results kept. On the card, the `poly_w10` LUTRAM kernel was written twice through a stream: A (3.771 ms, first-run overhead) and B (0.341 ms), with 0 mismatches and controls 65,536 of 65,536.

**Evidence.** [`baselines/lutram_cfglut5/results/summary.csv`](baselines/lutram_cfglut5/results/summary.csv), [`capacity_L.csv`](baselines/lutram_cfglut5/results/capacity_L.csv), [`results/d6/`](baselines/lutram_cfglut5/results/d6/), [`results/card/`](baselines/lutram_cfglut5/results/card/fpga-results-20261101-204409-272e718fca8dd7594a9ffb839062a9f9/out/metrics.txt), [`results/old_perneuron/`](baselines/lutram_cfglut5/results/old_perneuron/); [REPORT.md section 4.8](REPORT.md).

**Confidence and caveats.** Single placement per design; -0.009 ns for CFGLUT5 on L is within noise, the other two L failures are not. L with the cross-neuron RAM64M8 and with inferred LUTRAM has no post-route function check (simulation impractical); the card kernel is the inferred variant, so RAM64M8 and CFGLUT5 were not run on hardware. The mapping of CFGLUT5 to `SRLC32E` rests on observed tool behaviour; no documentation states it. Capacity is an extrapolation without routing limits.

## 8. Link time: the template costs +7% for a small kernel and the traditional link is slower for L

**Conclusion.** For the 781-LUT6 OpenML kernel the template link is 3.6 min (7%) slower than the traditional link (53.3 against 49.7 min mean); for L the traditional link of the trained design is 5.4 to 5.9 min (6.5 to 7.1%) slower than the template links (89.1 against 83.2 and 83.7 min).

**How it was reached.** In R1 the identical OpenML template link varied between 40.7 and 73.8 min, so no difference was visible. In R2 four links were run sequentially, interleaved (template, traditional, template, traditional) on one node with the kernel IP cache emptied: repeat spread 0.6 and 0.1 min, difference 3.9 and 3.4 min, located in `place_design` (+110 s) and `route_design` (+115 s). In R3 the L template and trained-L traditional links were run on the same node: the kernel `synth_design` took 1,858 s for the trained netlist against 320 to 330 s for the template, which outweighs the template's longer placement and routing (place 1,236 s against 1,272 and 1,297 s).

**Evidence.** [`families/simplified/c5/res/`](families/simplified/c5/res/), [`families/simplified/c5/warm_run1/`](families/simplified/c5/warm_run1/), [`bitpatch/results/pair/`](bitpatch/results/pair/), [`hw/results/time_*.txt`](hw/results/); [REPORT.md section 4.2](REPORT.md).

**Confidence and caveats.** Two runs per OpenML design and one traditional L link (no repeat); the nodes were shared (load mean 13.9 and 29); an aborted attempt on another node took 40.9 min, so absolute times vary by more than the differences. The cause of the OpenML effect (pin locks on placement) is a plausible reading and was not tested. The conclusion covers only the sign change with size.

## 9. The template path pays from a few models

**Conclusion.** For OpenML on the measured figures, template link plus map plus `bitpatch.py` updates is cheaper than one traditional link per model from N = 4 models (3.17 h against 3.31 h for four builds), and 2 models for the Vivado patch path.

**How it was reached.** `amortise.py` computes total time to deploy N models from the measured inputs (traditional link 2,978 s; template link 3,199 s; map 8,191 s; patch 3.165 s; xclbin load 3.47 s; Vivado patch path 524.7 s) and finds the smallest N at which each strategy is no slower than traditional. It has a self-check (hand-computed crossovers 3.83 to 4 and 1.30 to 2, the limit of 18.03 s per model at N = 1000).

**Evidence.** [`baselines/amortise.py`](baselines/amortise.py), [`amortise_table.txt`](baselines/amortise_table.txt), [`amortise.png`](baselines/amortise.png); [REPORT.md section 4.12](REPORT.md).

**Confidence and caveats.** Arithmetic on single-run inputs from a loaded node; assumes the architecture does not change between models; the map time includes a difference-bitstream test. For L the same arithmetic gives a break-even of about three models, but that figure is hand-computed and not produced by the script. The LUTRAM row is not computed (no OpenML LUTRAM link).

## 10. byteman and bitman cannot produce this update alone; what `bitpatch.py` adds

**Conclusion.** byteman can write words into the U50 ULP partial but contains no INIT map, ECC or CRC code, ignores multi-frame writes, and writes an uncompressed rectangle without a configuration CRC check word; with positions and ECC words supplied from `bitpatch.py` it edited all 180 LUT frames correctly (180 of 180), with data bits alone 0 of 180. bitman could not be tested. `bitpatch.py` adds the map, ECC, CRC, multi-frame-write handling and a read-back check, at about ten times the tool time of a raw word edit.

**How it was reached.** byteman (commit 24752871) was built locally (4.7 s, sources read before building) and run on the real t3 template. Its reader discards `CMD MFW` and `MFWR` (42,128 member frames, 15,981 non-zero), its assembly listing is wrong for the stream, and its image of the unedited template differs from the template's frame image (24,202 reference frames unmatched), a property of reading and writing the stream, independent of the edit. Two edit variants were compared frame by frame: data bits only (all 180 frames differ in ECC words 45 and 46) and data plus ECC words (180 of 180 equal, no other frame changed). Tool time 0.065 s against `bitpatch.py` 0.738 s (1.264 s with the check). For bitman only static evidence exists: the binary's strings and README list no xcu50/VU35P and no CRC, ECC, compression or multi-frame-write words; the prebuilt binary was not run.

**Evidence.** [`baselines/byteman/logs/`](baselines/byteman/logs/) (`h2_*`, `h3_*`, `h1_bitman_static.log`), [`baselines/byteman/`](baselines/byteman/); [REPORT.md section 4.7](REPORT.md).

**Confidence and caveats.** One device, one template; the whole-image mismatch of byteman has an unknown cause (possible byteman defect, device-table mismatch or misuse by the commands used); acceptance of byteman's output by `xclbinutil` or a card was not tested; a decompress-edit-recompress workflow was not tried; the ECC words in the successful variant came from `bitpatch.py`.

## 11. Faithful ports reach published accuracy, so the cost numbers apply to real models

**Conclusion.** Re-implementations from the official sources reach the published JSC accuracy within 0.3 points on the official data split (PolyLUT JSC-M Lite 72.08% against 72; NeuraLUT JSC-2L 71.90% against 72; DWN 71.39, 74.01, 75.68% against 71.1, 74.0, 75.6), whereas the simplified R2 models are partly below published numbers (2-bit-input PolyLUT/NeuraLUT-style 64.5 to 66.9% against 72 to 75%; DWN-style 71.8 and 72.3% against 74.0 and 75.6%); the faithful cost ratios (1.28 to 1.42 at k = 12) are those of models of published quality.

**How it was reached.** The official repositories were read (not executed); quantisers, neurons, optimiser and schedule were ported with line references to the sources; the checkpoint was chosen on a held-out validation split and the test split was read once. Float-to-integer agreement was 100% on validation, the fast PolyLUT path was shown equal to the literal port (forward exactly, gradients to 1e-14) and the DWN gradient kernel to a brute-force implementation. The cost study was then repeated with these models in the same flow.

**Evidence.** [`families/faithful/results/train/*.json`](families/faithful/results/train/), [`logs/train/`](families/faithful/logs/train/), [`selftest.py`](families/faithful/selftest.py); [REPORT.md section 5.4](REPORT.md).

**Confidence and caveats.** Quantisers were not compared numerically with brevitas (not installable); DWN was trained on the R2 split because no official JSC loader exists, so its match is not a same-data comparison; PolyLUT/NeuraLUT on the R2 split score 1.5 to 1.6 points above the official split (cause not isolated); single seed; DWN md may be under-trained; JSC-XL and JSC-5L (14-bit first layer) were not run.

## 12. The FFFF rule affects layout, not configuration contents

**Conclusion.** Inverting the empirical rule "frames whose word 0 low half is `FFFF` are not merged with equal-content frames" changes the grouping into multi-frame writes (30,488,032 against 30,488,344 bytes) but not the frame contents: the frame images are identical (77,185 frames, 0 differ), and the inverted stream passes on the card (0 of 65,536 against V2).

**How it was reached.** The rule was derived from 9 of 22 t3 training streams and frozen; only t3 V2 exercises it among 17 held-out sets, and V2 was reproduced byte for byte. `ffff_inv.py` loaded the layout module in memory with the single line replaced, wrote V2, and compared with Vivado's V2 by an independent decoder: image-equal, 6 of 6 CRC checks valid in both, read-back check passed. Vivado groups the 3 patched frames of column 68 as their own group and leaves the template's group of 2 alone; the inverted rule forms one group of 5.

**Evidence.** [`bitpatch/results/ffff_t3_V2.log`](bitpatch/results/ffff_t3_V2.log), [`r2_exercise.log`](bitpatch/results/r2_exercise.log), [`card/fpga-results-20261101-230408-*`](bitpatch/results/card/); [REPORT.md section 4.6](REPORT.md).

**Confidence and caveats.** One set exercises the rule; the reason for Vivado's behaviour was not found (about 40 minutes spent; candidates are column or minor). The rule is a proxy, and a different template could expose a case it mispredicts; the read-back check would catch such a case.

## 13. The map must be learned; prjuray does not cover xcu50

**Conclusion.** No open database covers the xcu50 LUT-INIT-to-frame mapping, so it was learned from Vivado output at a one-off cost of about 30 Vivado writes per template (2.3 h for OpenML, 3.1 h for CERNBox, 2.73 h plus held-out for L).

**How it was reached.** The prjuray README names Kintex/Virtex UltraScale(+) and Zynq UltraScale+ parts (ZU3EG, XCKU025/035, XCZU2EG to XCZU7CG, possibly XCKU11P and XCVU13P) and `prjuray-db` holds only a `zynqusp` directory; neither lists xcu50, VU35P or VU37P, nor LUT INIT, ECC or CRC. The learning procedure then recovered a complete map (every INIT bit) for three templates and reproduced ECC and both CRCs. RapidWright's `updateUserStateBits` was tested as an alternative and writes nothing for LUT contents (0 differing bytes against its own round trip, while Vivado's patch changes 7,699 bytes).

**Evidence.** [`bitpatch/results/vivado_session_t3.log`](bitpatch/results/vivado_session_t3.log), [`vivado_session_cbt1.log`](bitpatch/results/vivado_session_cbt1.log), [`L/learn_sessions.txt`](bitpatch/results/L/learn_sessions.txt), [`template/results/rapidwright_test.log`](template/results/rapidwright_test.log); [REPORT.md sections 4.3, 4.4](REPORT.md).

**Confidence and caveats.** The prjuray statement rests on GitHub pages fetched on 31 Oct 2026 (not stored in the repository). A map is valid for one routed template, so every new template needs a new set of Vivado runs; the 2.3 to 3.1 h includes a difference-bitstream test.

## 14. Design-space rule: template update versus runtime-writable tables

**Conclusion.** From 4, 7 and 8: updating the INIT bits of a template costs 0 to 42% in LUTs on learned tables of up to 12 address bits, holds 300 MHz even for L, gives the largest table capacity per device (52.5 Mbit) and updates in seconds (bitstream path) plus a 2.4 to 4.0 s xclbin swap; runtime-writable LUTs update in microseconds to about a millisecond without reload, but cost 1.21 to 1.33x (RAM64M8) or about 2x (CFGLUT5) the template's LUTs, hold about 2.3 times less data per device and did not meet 300 MHz at the largest model built. Block RAM tables (one BRAM18 per neuron table) meet 300 MHz up to L with fewer than 500 LUTs and update like LUTRAM, but at the highest clock each design reaches they take 1.36 to 2.72 times the template's inference latency (1.80 to 3.76 times with the block RAM output register), and their count follows the number of tables (500 BRAM18, 18.6% of the device, for `dwn_md1`). The choice depends on the required update interval and on model size; the repository assumes no application requirement.

**How it was reached.** The measured rows of conclusions 2, 3, 4, 7 and 8 and the block RAM builds were compared in one table of update time, area, timing closure, interruption and device support.

**Evidence.** [REPORT.md sections 4.8, 4.10 and 5.5](REPORT.md), [`baselines/lutram_cfglut5/results/bram_compare.csv`](baselines/lutram_cfglut5/results/bram_compare.csv) and the evidence of conclusions 2, 3, 4, 7, 8.

**Confidence and caveats.** The rule inherits the caveats of its premises: single placements, one board, a runtime-writable kernel on hardware only for the inferred-LUTRAM variant, and no measured update-interval requirement (RQ3 finds drift over months, not hours, on network traffic, conclusion 15). The block RAM builds are out-of-context with one placement each, the latency comparison covers four models, and no block RAM kernel ran on the card. DFX was not evaluated.

## 15. Network traffic: a frozen classifier decays over a year and retraining recovers it; three weeks show no update need

**Conclusion.** On CESNET-TLS-Year22 (one sampled day per month of 2022, ISP backbone TLS traffic, 10 services), a LUT network is accurate enough to be useful (balanced accuracy 0.815 for `poly_s` against 0.904 for a float MLP; 0.933 for `poly_L` on 5 services against 0.949), the January model loses 0.251 [0.244, 0.258] by December (`poly_L` 0.104 [0.097, 0.110]), and the November model beats the January model on December by 0.241 [0.238, 0.245] (`poly_L` 0.111 [0.108, 0.115]). All three criteria of the pre-registered rule hold for both variants. On CESNET-QUIC22 (four Tuesdays of November 2022) the LUT networks are useful (0.706 against 0.787; 0.750 against 0.779) but there is no update need: one step between the first two days, flat afterwards, and retraining differences of both signs (-0.013 to +0.011). The result shows that a traffic classifier on this data needs model updates over months; it does not show that an update must take seconds rather than an overnight rebuild.

**How it was reached.**
- *Data.* `fetch.py` streamed one day's flow file out of each remote Zenodo archive by HTTP range requests on a cluster node and kept about 400,000 flows per day by seeded sampling; the rows seen equalled the dataset's per-day total on every day; identifiers (IP addresses, ports, ASN, SNI, user agent, JA3) were dropped while reading.
- *Features and models.* `early10` (first 10 packets, 20 features, top 10 services of the first day) with `poly_s` (PolyLUT JSC-M Lite recipe, 14,592 table LUT6), and `Lcompat` (first 8 packets, 16 features, top 5 services) with `poly_L` (the architecture of L; the wiring hash equals `bitpatch/L/arch.json` for all 16 `poly_L` models). One model per day, 100 epochs, one seed; LUT models scored through the integer golden model (float and integer agree on 100% of validation flows in all 32 LUT-model runs).
- *Decision rule.* Fixed in `evaluate.py` before any full result: useful (LUT at least MLP minus 0.10 and chance plus 0.20), drifts (first-day model loses at least 0.02 by the last day, CI excluding 0), recovers (the previous day's model beats the first-day model on the last day by at least 0.01, CI excluding 0). Stratified bootstrap within classes, 1,000 resamples.
- *Alternatives ruled out.* Class-share artefact: both datasets sample flows per service, so shares change between days by construction (google-ads 12 to 24% of a `early10` day); the rule uses balanced accuracy, which is insensitive to class shares. Weakness of the LUT network: the float MLP decays in the same way (January model 0.904 on its own month, 0.642 on December), so the drift is in the data. Harder later months rather than drift: models trained in later months score 0.810 to 0.870 on their own month (`poly_s`), so the later data can be learned; the loss is of the old model. On CESNET-QUIC22 the `poly_s` drift criterion is met narrowly (0.022 against 0.02), but the 1 November model scores 0.684 on all three later days and the later models score 0.676 to 0.690 on their own day, so the later days are harder for every model and retraining does not help.
- *Structure of the drift.* A step between March and April concentrated in teams, office365 and outlook (January `poly_s` recall from 0.62, 0.67, 0.65 on its own test split to 0.04, 0.16, 0.40 in April), a smaller step between September and October, and gradual decay: models trained from April to November lose 0.065 to 0.189 by December (`poly_s`).

**Evidence.** [`drift/cesnet/logs_tls/evaluate.log`](drift/cesnet/logs_tls/evaluate.log), [`results_tls/acc_matrix.csv`](drift/cesnet/results_tls/acc_matrix.csv), [`results_tls/bootstrap.csv`](drift/cesnet/results_tls/bootstrap.csv), [`results_tls/per_class.csv`](drift/cesnet/results_tls/per_class.csv), [`results_tls/class_shares.csv`](drift/cesnet/results_tls/class_shares.csv), [`results_tls/luts.csv`](drift/cesnet/results_tls/luts.csv), [`logs_tls/`](drift/cesnet/logs_tls/) (one log per training); [`drift/cesnet/logs_quic22/evaluate.log`](drift/cesnet/logs_quic22/evaluate.log), [`results_quic22/`](drift/cesnet/results_quic22/); [REPORT.md section 6.1](REPORT.md).

**Confidence and caveats.** Strong for the existence and size of the drift on this data (narrow intervals, the float reference shows the same pattern, and from May on every previous-month `poly_s` model beats the January model). Single seed, so training variation is not in the intervals; 100 of 1,000 official epochs, with the best validation epoch in the last five for 46 of 64 models, so the models may be under-trained; one day per month; closed world with the first day's classes. The cause of the April step is not established. The 12 TLS `poly_L` models fit the routed L template, but no traffic model was written into a bitstream or run on the card. The monthly time scale gives no requirement for update times of seconds.

## 16. Retraining part of the network recovers most of the drift; choosing tables by frame shrinks the update

**Conclusion.** Fine-tuning the January CESNET-TLS `poly_L` model on December data with only 20% of its 236 neurons trainable recovers 57 to 84% of the balanced accuracy lost to drift (random to gradient-importance choice), and 50% recovers 89 to 101% with every rule. Changed LUT cells scale with the neurons retrained, but changed configuration frames do not: neurons chosen by importance, layer or at random spread over the die, so 20% of them touch 73 to 82% of the frames. Choosing neurons by the frames they add (frame-aware rule) changes 972 of 3,504 frames at 20% (0.901 balanced accuracy, against 0.914 and 2,550 frames for importance) and gives the smallest difference file at equal accuracy up to about 0.93. About 656 KB of every difference file is fixed overhead.

**How it was reached.** Fine-tuning for 30 epochs with all other parameters, quantiser scales and BatchNorm statistics frozen, asserted after export to change only the chosen neurons' cells; nine fractions, four selection rules, three seeds; integer golden model on the December test split (5,071 flows). Frames and difference files were computed from the January model with the `bitdiff.py` functions and the L map, and all 114 non-empty difference files decode back correctly.

**Evidence.** [`drift/partial/results_mean.csv`](drift/partial/results_mean.csv), [`results.csv`](drift/partial/results.csv), [`partial_update.png`](drift/partial/partial_update.png), [`notes.md`](drift/partial/notes.md); heat maps [`bitpatch/heatmap/partial_frame_0.20.png`](bitpatch/heatmap/partial_frame_0.20.png), [`partial_importance_0.20.png`](bitpatch/heatmap/partial_importance_0.20.png); [REPORT.md sections 4.13, 6.2](REPORT.md).

**Confidence and caveats.** One start model, one target day, one architecture, three seeds; differences below 0.01 at one fraction are within the seed spread. The difference files were not compared with Vivado or loaded on the card. Row orientation of the heat maps is inferred.

## 17. The template carries over to signature matching, with the same trade-offs

**Conclusion.** A fixed-string matcher for 64 signatures of 16 bytes, built with its chunk tables as pin-locked LUT6 cells of a routed template, gave 0 mismatches after patching from random contents to signature set A and then B, with routes, placement and WNS unchanged, at 8, 32 and 64 bytes per cycle. It met 300 MHz at every width and reached 715 MHz at 8 bytes per cycle (1.0 ns target), against 520 MHz for block RAM tables. LUTRAM tables missed 300 MHz from 32 bytes per cycle and block RAM tables at 64 (then 71.4% of the device's block RAM). Signatures compiled in as constants in the same bit-sliced pipeline need 0.39 to 0.51 times the template's LUTs and a new build per change. The ordering of the mechanisms matches conclusion 14.

**How it was reached.** One bit-sliced structure in five variants (plain compare, bit-sliced constants, template, RAM64M8, `xpm` block RAM), generated by one script with a table-based golden model checked against a brute-force window compare; out-of-context builds on xcu50 at 3.333 ns (all variants and widths) and at 1.0 ns (P = 8 and 32); post-route functional simulation on traffic with planted matches at every byte alignment, with negative controls against the other set's golden; Vivado INIT patch of each template with a route and placement dump before and after.

**Evidence.** [`baselines/strmatch/results/summary.csv`](baselines/strmatch/results/summary.csv), [`results_clk1/summary.csv`](baselines/strmatch/results_clk1/summary.csv), per-build reports and `check_patch.txt` in [`results/`](baselines/strmatch/results/), [`notes.md`](baselines/strmatch/notes.md); [REPORT.md section 4.14](REPORT.md).

**Confidence and caveats.** Single placements, so WNS differences of 0.1 to 0.2 ns are not a ranking. Random signatures with equality tables; compiled-in sharing depends on the rule set. The template update was timed in Vivado (3.4 to 24.0 s for all cells); no bitstream map was learned for these templates, so the seconds-scale Vivado-free update is carried over from conclusions 2 and 3, not measured here. LUTRAM and block RAM update times are cycle counts. Nothing ran on the card.

## Not concluded

| Item | State |
|---|---|
| Update-time requirement | No application was identified that needs an update within seconds; conclusion 15 shows a need for updates over months on network traffic and sets no requirement on update speed. |
| RQ2 | Template-aware training (shaping a network to fit a cheaper template) was not studied; conclusion 16 studies the narrower step of choosing which tables an update retrains. |
| FFFF cause | The reason Vivado separates `FFFF` frames is unknown (conclusion 12). |
| L with cross-neuron RAM64M8 | No post-route function check (simulation impractical); no RAM64M8 or CFGLUT5 kernel on the card. |
| Difference-bitstream padding | Neither the need for the padding nor the loading of shorter padding was tested; `swap_diff_viv` was not run. |
| Other items | bitman execution, byteman whole-image mismatch cause, higher KANELE CERNBox ratio, larger kernels, other devices, HGQ-LUT and TreeLUT. See [REPORT.md section 8](REPORT.md). |
