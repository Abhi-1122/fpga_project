# Technical report: fast-updatable LUT neural networks

This report collects all results of the project. Each number links to the file in this repository that holds the evidence. Claims without a supporting file are marked. Conclusions with their derivation are in [CONCLUSIONS.md](CONCLUSIONS.md); rerun instructions are in [REPRODUCE.md](REPRODUCE.md); a repository map is in [README.md](README.md).

Contents: 1 Questions and setup; 2 Method; 3 RQ0 exactness; 4 Update mechanisms; 5 RQ1 cost of updatability; 6 RQ3 drift on network traffic; 7 Related work; 8 Limitations and future work; Appendix A bitstream anatomy; Appendix B glossary of names; Appendix C background from the proposal and literature survey; Appendix D scripts.

## 1. Questions and setup

### 1.1 Problem and research questions

A LUT neural network turns every neuron into a truth table stored in FPGA look-up tables (LUTs). The trained tables are part of the netlist, so in the standard flow a new model requires synthesis, placement and routing again (about one hour for the kernels built here, more for large networks). The project builds a content-independent **template** once (every table input wired, every table LUT able to hold arbitrary contents) and then updates a model by rewriting only the LUT contents (the `INIT` values of LUT6 cells).

| Question | Statement | Status in this repository |
|---|---|---|
| RQ0 | Can the LUT contents of a routed design be rewritten and still give a bit-exact network? | Answered: yes, in simulation and on a real Alveo U50 card (section 3). |
| RQ1 | What does updatability cost in area, Fmax and latency, across LUT-network families and update methods? | Answered for four families, two update styles and one large model (sections 4 and 5). |
| RQ2 | Can training be shaped to fit a cheaper template, and at what accuracy cost? | Not studied (section 8). |
| RQ3 | On drifting data, do frequent fine-tunes beat a frozen model, and is fine-tune plus deployment time shorter than the drift timescale? | Answered for network traffic: no drift over three weeks; over the twelve months of 2022 a frozen traffic classifier loses 10 to 25 points of balanced accuracy and retraining recovers them (section 6.1). Drift on traffic shows up over months, so the data say nothing on whether updates must take seconds. |

No application was identified that needs an update within seconds rather than an overnight rebuild, and this report claims none. Section 6.1 shows that a traffic classifier on ISP data needs model updates over months.

### 1.2 Hardware, tools and cluster

| Item | Value |
|---|---|
| Cluster | RCE cluster (`ssh fpga`), Slurm `-A <account>`, partition `debug`; Vivado/Vitis 2025.1; jobs run with `-x node04,node05` (GPU nodes fail for Vivado jobs). |
| Devices | `xcvu9p-flgb2104-2-i` (R0 feasibility work, no card), `xcu50-fsvh2104-2-e` (Alveo U50: out-of-context studies and all card runs). |
| Card access | Only through the cluster's card submission gate (`fpga-submit`), one host program per submission; the xclbin is placed as `design.xclbin`. |
| Local machine | Python 3.12 (standard library plus numpy/pandas/torch where noted), RTX 3070 Ti for training. |
| Cluster work directories | `~/lutnn_r0` to `~/lutnn_r3` are real cluster directories named after the project phases; they are kept in scripts and explained in [REPRODUCE.md](REPRODUCE.md). |

### 1.3 Designs used

| Name | What | Table LUT6 | Notes |
|---|---|---|---|
| OpenML / `t3` | KANELE pretrained JSC-OpenML (16 to 8 to 5, 83 tables) wrapped for the U50 | 781 | `t3` is the routed U50 link used as template for card work |
| CERNBox / `cbt1` | KANELE pretrained JSC-CERNBox (16 to 12 to 5, 184 tables) | 5,416 | `cbt1` is the U50 link |
| `L` | Large template: PolyLUT-style 4 fan-in, 3 bit, hidden 256/128/64, pruned to 156/57/18/5 neurons | 45,632 | wiring in [`bitpatch/L/arch.json`](bitpatch/L/arch.json) |
| Synthetic nets | KAN-like random networks, 2,048 / 24,576 / 98,304 LUT6 (xcvu9p) | up to 98,304 | generators in [`template/`](template/) |
| 16 R2 models, 8 R3 models | KANELE, PolyLUT, NeuraLUT, DWN families (out-of-context cost study) | 85 to 19,712 | [`families/`](families/) |

Content names: "A" is the trained model, "Brand" the dense random contents the template is built with, "Bpert" about 10% of A's entries moved by 1 to 3, "Brand2" a second random model. "H20", "V1" to "V4", "HA", "HB", "HC" are generated held-out content sets (section 4.4).

## 2. Method

**Template** ([`template/tmpl.py`](template/tmpl.py), [`template/gen_kanele.py`](template/gen_kanele.py)): every table is replaced by explicit `LUT6` cells (plus `MUXF7`/`MUXF8` for 7 and 8 address bits and a fixed LUT mux tree above), each `DONT_TOUCH`, synthesised with `-no_lc` (no LUT combining) and with `LOCK_PINS {I0:A1 ... I5:A6}` so the router cannot permute pins (logical INIT equals physical INIT). Adders, quantisers and registers are the unchanged original RTL.

**Dense contents.** The template must be built with dense (random) contents. Built from the trained sparse tables, slack went from +0.012 ns to -0.299 ns after patching, because some LUT inputs are logically irrelevant for trained contents (for example INIT `FFFFFFFFFFFFFF00` ignores I0 to I2) and Vivado ignores paths through irrelevant inputs. With random contents all inputs are relevant, so timing is content invariant (table 2.1). Evidence: [`template/results/openml_dense.log`](template/results/openml_dense.log), [`template/results/cernbox_dense.log`](template/results/cernbox_dense.log).

**Table 2.1: timing before and after patching, dense template (xcvu9p, 1.0 ns target)**

| Model | slack before patch | slack after patch (A / Bpert) | fresh traditional compile |
|---|---|---|---|
| OpenML | -0.012 ns | -0.012 / -0.012 ns | 0.000 ns |
| CERNBox | -0.069 ns | -0.069 / -0.069 ns | -0.164 ns |

The template reaches about 988 MHz (OpenML) and 936 MHz (CERNBox), the range of a normal compile (published KANELE: 987 and 870 MHz).

**Golden reference.** Every correctness claim compares against the original KANELE RTL (xpm ROMs) or, for the other families, a Python integer model ([`families/simplified/ir.py`](families/simplified/ir.py)) that is also the source of the emitted ROMs and of the INIT patch lines. A negative control (patched netlist against the golden of the old contents) must mismatch on nearly every vector, so a pass cannot come from a stuck output.

**Update paths.** (a) Vivado: open the routed checkpoint, `set_property INIT`, write the partial bitstream. (b) `bitpatch.py`: edit the bits of the template's bitstream directly (section 4.4). (c) `bitdiff.py`: write only the changed frames (section 4.5). (d) Runtime-writable LUTs (section 4.8).

## 3. RQ0: exactness of INIT-only patching

### 3.1 Feasibility in Vivado (R0, xcvu9p, no hardware)

**Table 3.1: checks on the real models** (details: [`template/results/`](template/results/))

| Check | OpenML (781 LUT6) | CERNBox (5,416 LUT6) |
|---|---|---|
| INIT read-back after patching | 781/781 | 5,416/5,416 |
| `LOCK_PINS` intact | 781/781 | 5,416/5,416 |
| Routes, LOC/BEL, utilisation before vs after | identical | identical |
| Post-route netlist vs original-RTL golden | identical, 20,040 words, targets A and Bpert | identical, 20,040 words, targets A and Bpert |
| Fresh traditional compile vs golden | identical | identical |
| Negative control | differs in 19,957 and 18,660 of 20,040 words | not run |

A two-table smoke test (6- and 8-bit address) patched an all-zero table in (normal synthesis deletes such a table): 0 unrouted nets, exhaustive simulation 0 mismatches, negative control 470 mismatches, patch time 8 ms. Evidence: [`template/results/step1_run.log`](template/results/step1_run.log), [`template/results/step1_util.txt`](template/results/step1_util.txt).

**Bitstream equivalence.** The bitstream written after patching a routed template is byte-for-byte identical to the bitstream of a fresh compile of the same contents (all xcvu9p, full-chip wrapper):

| Design | Result | Log |
|---|---|---|
| synthetic 2,048 LUT6 | identical | [`bit_small_synth.log`](template/results/bit_small_synth.log) |
| OpenML 781 LUT6, dense base to Brand2 | identical | [`bit_openml_controlled.log`](template/results/bit_openml_controlled.log) |
| synthetic 24,576 LUT6 | identical | [`bit_medium_scale.log`](template/results/bit_medium_scale.log) |
| synthetic 98,304 LUT6 | identical | [`bit_large_scale_full.log`](template/results/bit_large_scale_full.log) |

An earlier OpenML run (template built from the trained contents, compared against a compile built from random contents) differed in 31,699 bytes; the cause was a different placement because timing depends on contents, which led to the dense-template rule. Bits changed by an update (estimated from byte differences, 93-word frames, about 215k frames in the device): 2,048 LUT6 touch 0.14% of frames, OpenML 0.12% (about 253 frames), 24,576 LUT6 0.80%, 98,304 LUT6 2.84% ([`template/results/bitdiff_*.txt`](template/results/)).

### 3.2 First card run (Checkpoint 1, U50, 23 Oct 2026)

OpenML template (781 pin-locked LUT6) behind an AXI-stream wrapper (128-bit in, 32-bit out, latency 7, 300 MHz kernel clock) with HLS data movers; 65,536 random 96-bit inputs; golden outputs from xsim of the original KANELE RTL behind the same wrapper with random input gaps and output back-pressure. Pre-hardware checks: golden Brand identical for two gap/back-pressure seeds (latency 7 confirmed), template RTL equals golden Brand, golden A differs from golden Brand in 65,533 of 65,536 words.

**Table 3.2: Checkpoint 1 card runs** ([`hw/checkpoint1/results/`](hw/checkpoint1/results/))

| Run | xclbin | Contents | Mismatches vs expected | vs the other model | Load | Kernel median of 10 |
|---|---|---|---|---|---|---|
| 1 | build 1 | template as built (Brand) | 0 / 65,536 | 65,533 (A) | 3,469 ms | 0.273 ms |
| 1b | build 2 | same, second build | 0 / 65,536 | 65,533 (A) | 3,474 ms | 0.331 ms |
| 2 | patched to A, no recompile | A | 0 / 65,536 | 65,533 (Brand) | 3,476 ms | 0.320 ms |

Run 2 used the routed design of build 2 with 781 INITs rewritten and the new bitstream swapped into the xclbin (`xclbinutil --replace-section`). Throughput in run 2: 65,536 samples in 0.320 ms (about 204 Msample/s, including XRT launch overhead). Routed-design checks: INIT read-back 781/781, 265,905 nets all routed, WNS +0.055 ns at 300 MHz; re-writing the unpatched checkpoint reproduced the `v++` bitstream except 4 header (date/time) bytes. Failures and skips: the first host submission failed on an argument error (the gate names the file `design.xclbin`; the failed job did not touch the card); `v++` deletes the routed checkpoint unless `--save-temps`, so build 1's checkpoint was lost and the link repeated; hw_emu was skipped; the kernel-time spread (0.273 to 0.331 ms) was not investigated. Gate use: five submissions (one pipeline check with a `vadd` example kernel, four for this design).

### 3.3 CERNBox on the card (26 to 31 Oct)

Pre-card checks for CERNBox (128-bit input word): latency D = 7 confirmed by the two-seed xsim check; template RTL vs golden Brand 0/65,536; golden A vs golden Brand 65,531 differences ([`hw/results/cbsim_*.log`](hw/results/)). The six card submissions of 26 Oct were rejected by the gate before any user code ran (`bwrap: Creating new namespace failed ... ENOSPC`, status `error:sandbox-setup`; [`hw/results/gate_rejected/`](hw/results/gate_rejected/)); two of the six were retries one minute apart and added nothing. After the gate was fixed the runs passed on 31 Oct ([`hw/results/card_cb/`](hw/results/card_cb/)):

| Run | xclbin (sha256 prefix) | Mismatches vs A | vs Brand | Load | Kernel median | Gate status |
|---|---|---|---|---|---|---|
| template | `kan_cbt1.xclbin` (f298345c) | 65,531 | 0 | 3,577 ms | 0.265 ms | exit 1 (expected: the host exits 1 whenever one reference mismatches) |
| patched to A, no recompile | `kan_cbA.xclbin` (749ce88b) | 0 | 65,531 | 3,582 ms | 0.311 ms | completed |

A first 31 Oct submission passed `inputs/expected_A.bin` and the host stopped (`cannot open inputs/inputs/expected_A.bin`, exit 3, before touching the kernel). An attempt to simulate the post-route kernel netlist (`write_verilog -cell`) was abandoned after 30 minutes (undriven upper bits); the evidence for the patched CERNBox design before the card was the routed-design checks plus the RTL golden and template simulations.

### 3.4 Card runs of Vivado-free updates, L, difference bitstream, runtime-writable LUTs

| Card run (date) | Design | Result | Evidence |
|---|---|---|---|
| 1 Nov 00:14 | `kan_t3A_bp.xclbin`, `bitpatch.py` t3 to A | 0 / 65,536 vs A, 65,533 vs Brand; load 3,473.2 ms; kernel 0.305 ms | [`bitpatch/results/card/fpga-results-20261101-001410-53e4b18ca4b0349308525a6f56ebb83e/`](bitpatch/results/card/fpga-results-20261101-001410-53e4b18ca4b0349308525a6f56ebb83e/out/metrics.txt) |
| 1 Nov 00:16 | `kan_cbt1A_bp.xclbin`, `bitpatch.py` cbt1 to A | 0 vs A, 65,531 vs Brand; load 3,571.7 ms; kernel 0.301 ms | [`.../fpga-results-20261101-001610-088dec8efffeaf8893239c08c25456ac/`](bitpatch/results/card/fpga-results-20261101-001610-088dec8efffeaf8893239c08c25456ac/out/metrics.txt) |
| 1 Nov 20:44 | LUTRAM `poly_w10` kernel, table written through a stream | 0 / 0 mismatches for A and B, controls 65,536 / 65,536; load 3,798.1 ms; rewrite B 0.341 ms | [`baselines/lutram_cfglut5/results/card/`](baselines/lutram_cfglut5/results/card/fpga-results-20261101-204409-272e718fca8dd7594a9ffb839062a9f9/out/metrics.txt) |
| 1 Nov 22:05 | `swap_full`: template then full bitpatch xclbin | both 0 mismatches; swap 3,962.4 ms | [`bitpatch/results/card/fpga-results-20261101-220516-399461015c83fd31d231631a65814955/`](bitpatch/results/card/fpga-results-20261101-220516-399461015c83fd31d231631a65814955/out/metrics.txt) |
| 1 Nov 22:06 | `swap_diff`: template then difference bitstream (0.76 MB) | both 0 mismatches; swap 2,392.7 ms | [`bitpatch/results/card/fpga-results-20261101-220612-e56980bb531b5a947aa9afc51ed7d4d6/`](bitpatch/results/card/fpga-results-20261101-220612-e56980bb531b5a947aa9afc51ed7d4d6/out/metrics.txt) |
| 1 Nov 23:02 | `L_brand`: L template (45,632 LUT6) | 0 vs Brand, 65,536 vs A; load 3,678.7 ms; kernel 0.269 ms | [`.../fpga-results-20261101-230210-338bf31c8cdddea63a1215badb3dc098/`](bitpatch/results/card/fpga-results-20261101-230210-338bf31c8cdddea63a1215badb3dc098/meta/stdout.txt) |
| 1 Nov 23:03 | `L_trained`: L patched by `bitpatch.py` to the trained L | 0 vs T, 65,536 vs Brand; load 3,587.3 ms; kernel 0.330 ms | [`.../fpga-results-20261101-230310-2be51888461131222c7af131b11605d3/`](bitpatch/results/card/fpga-results-20261101-230310-2be51888461131222c7af131b11605d3/meta/stdout.txt) |
| 1 Nov 23:04 | `ffff_inv`: t3 V2 written with the FFFF rule inverted | 0 vs V2, 65,528 vs Brand; load 3,577.3 ms; kernel 0.330 ms | [`.../fpga-results-20261101-230408-37548a8c8acd4b930c5f77b3bdd8dc3e/`](bitpatch/results/card/fpga-results-20261101-230408-37548a8c8acd4b930c5f77b3bdd8dc3e/meta/stdout.txt) |

`L_random_A` and `swap_diff_viv` (a difference stream that keeps the unchanged small sections) were prepared but not submitted ([`bitpatch/results/card_expect/`](bitpatch/results/card_expect/)). Every card result self-verifies: the output of the patched design equals the golden of the new model and differs from the old model's output in nearly every word, so the card ran the new contents.

### 3.5 RQ0 across families (out-of-context, xcu50)

For 16 R2 models and 8 R3 models, the trained netlist, the dense-random template and the template patched to the trained contents were each built, routed and simulated post-route against the integer golden model. Result: 0 mismatches for every model on 10,000 (CERNBox KANELE) or 15,000 (all others) vectors; the patch changed no net route and no cell location/BEL ([`families/simplified/results_pr/*/check_patch.txt`](families/simplified/results_pr/poly_w12/check_patch.txt), [`families/faithful/results/*/check_patch.txt`](families/faithful/results/polylut_L/check_patch.txt)); the INIT read-back had 0 mismatches (for L: 45,632 of 45,632 cells); template slack was identical before and after patching in all models (largest change 0.001 ns). Negative controls mismatched on 14,895 to 15,000 of 15,000 vectors. The runtime-writable variants (LUTRAM, RAM64M8, CFGLUT5) passed the same post-route check in 19 builds with tables all zero at the start of each simulation (section 4.8).

## 4. Update mechanisms

### 4.1 Vivado patch path

The reference mechanism opens the routed checkpoint, sets `INIT` on every table LUT and writes the partial bitstream, then swaps it into the xclbin.

**Table 4.1: full-chip xcvu9p (R0), patch path against traditional recompile** ([`template/results/bit_*.log`](template/results/))

| Design (table LUT6) | Traditional recompile + bitstream | Patch path total | open checkpoint | set INIT | write bitstream | Speed-up |
|---|---|---|---|---|---|---|
| synthetic (2,048) | 224 s | 78.6 s | 20.1 s | 0.4 s | 58.1 s | 2.9x |
| OpenML (781) | 285 s | 90.8 s | 23.1 s | 0.2 s | 67.4 s | 3.1x |
| synthetic (24,576) | 699 s | 92.8 s | 25.2 s | 4.8 s | 62.7 s | 7.5x |
| synthetic (98,304) | 1,639 s | 191.7 s | 57.7 s | 28.0 s | 105.7 s | 8.5x |

Template full build plus bitstream: 214 s, 262 s, 365 s, 1,908 s. The patch path is dominated by two near-fixed costs (loading the device/checkpoint, writing the 80 MB bitstream). Traditional synthesis alone takes 413 s (medium) and 854 s (large). Without bitstream (out-of-context, 1.0 ns): dense template full build 342 s (OpenML) and 364 s (CERNBox) against 191 s and 465 s for a traditional recompile; patch open 25 s and 24 s, index plus set INIT 0.2 s and 1.4 to 1.8 s, table to INIT conversion in Python 7 ms and 47 ms. For small models the traditional recompile takes minutes, so the benefit is about 3x; it grows with design size.

**Table 4.2: U50 flow (`v++` link, 300 MHz), patch path** ([`hw/results/`](hw/results/), [`hw/checkpoint1/results/`](hw/checkpoint1/results/))

| Step | Checkpoint 1 OpenML | R1 OpenML (781 INITs) | R1 CERNBox (5,416 INITs) |
|---|---|---|---|
| open routed checkpoint | 136.0 s | 150.4 s | 152.5 s |
| index cells + set INITs | 0.08 + 0.46 s | 0.1 + 0.7 s | 0.2 + 4.9 s |
| write partial bitstream (`-cell level0_i/ulp`) | 316.0 s | 373.0 s | 382.9 s |
| `xclbinutil --replace-section` | 0.38 s | 0.5 s | 0.9 s |
| **Total** | **453 s (7.5 min)** | **524.7 s (8.7 min)** | **541.4 s (9.0 min)** |
| INIT read-back / routing / WNS | 781/781, 0 unrouted, +0.055 ns | 781/781, 0 unrouted, +0.055 ns | 5,416/5,416, 0 unrouted, +0.055 ns |

The patch path is almost flat in model size (+3% for 6.9x more table LUTs); setting INITs is below 1% of it. The bitstream written covers the whole user region (the patched xclbin is 30.8 MB); R0 measured the OpenML update itself at 0.13% of frames. Checks not needed for the patch (read-back, route summary, timing) took a further 24 to 34 s.

### 4.2 Link times (traditional against template)

**Table 4.3: `v++ -l` wall times** (HLS about 50 s and packaging about 1 min excluded)

| Source | Design | Times | Conditions |
|---|---|---|---|
| Checkpoint 1 | OpenML template | 61.6, 40.7 min | load not recorded |
| R1 ([`hw/results/time_*.txt`](hw/results/)) | OpenML template (t3) | 73.8 min | node01, four links concurrent, load 14.5 at start |
| R1 | OpenML traditional model A (o1, o2) | 69.4, 69.9 min | same node, load 16.0 |
| R1 | CERNBox template (cbt1) | 59.4 min | load 45.6 at start |
| R2 clean pair ([`families/simplified/c5/res/`](families/simplified/c5/res/)) | OpenML template (t1, t2) | 53.6, 53.0 min | one node, sequential, interleaved, load mean 13.9 (min 2.4, max 28.1), kernel IP cache emptied |
| R2 clean pair | OpenML traditional (o1, o2) | 49.7, 49.6 min | same |
| R3 ([`bitpatch/results/pair/`](bitpatch/results/pair/)) | L template (Lt1, Lt2) | 83.7, 83.2 min | node01, load mean 29 (11 to 78) |
| R3 | L traditional, trained (Ltr) | 89.1 min | same |

Phase times (seconds): OpenML template t1/t2: place 1214/1137, route 552/596; traditional o1/o2: place 1069/1061, route 459/460; link_design, opt_design, phys_opt and write_bitstream equal within 4 s (about 307, 88, 37, 390). L: template Lt1/Lt2 place 1297/1272, route 605/609; traditional Ltr place 1236, route 597; kernel `synth_design` 320/330 s for the template against 1,858 s for the trained netlist. Routed WNS at 300 MHz: +0.054 ns (all four R2 links), +0.050 ns (L template), +0.055 ns (L traditional).

Findings and caveats:

- R1 could not see a template-versus-traditional difference because identical template builds varied from 40.7 to 73.8 min (shared, contended nodes). In the R2 pair (repeat spread 0.6 and 0.1 min) the **template link is 3.6 min (7%) slower for the 781-LUT kernel**, located in `place_design` (+110 s) and `route_design` (+115 s); a plausible cause is the 781 `DONT_TOUCH` plus `LOCK_PINS` cells (not tested separately).
- For L the sign reverses: the **traditional link is 5.9 min (7.1%) slower than Lt2 and 5.4 min (6.5%) slower than Lt1**, because synthesising 45,632 behavioural ROM tables takes 31.0 min against 5.3 to 5.5 min for the template. At 781 table LUT6 the pin-lock cost on placement and routing decides, at 45,632 the synthesis cost of the trained kernel.
- Single runs: two per OpenML design, one traditional L link (no repeat), no idle node was available (an aborted first attempt on node06 took 40.9 min for a template link, [`families/simplified/c5/warm_run1/`](families/simplified/c5/warm_run1/), with node, load and cache state changed together). The kernel is a small part of a shell-dominated design; these numbers say nothing about larger kernels beyond L.
- Link time did not grow measurably from OpenML to CERNBox (59 against 41 to 74 min); the R0 xcvu9p results (ratio 2.9x to 8.5x from 2k to 98k LUT6) remain the evidence that the patch/recompile ratio grows with size.
- Patch-path speed-up over a link: 5.4x to 8.4x for OpenML (five links, two sessions), 6.6x for CERNBox (one build); 6.1x (template) and 5.7x (traditional) against the clean R2 pair.

### 4.3 RapidWright and a persistent Vivado session

RapidWright 2026.1.1 loads the routed checkpoint and the bitstream and exposes frame read/write, CRC rewriting and `ConfigArray.updateUserStateBits(cell)`. Setting `INIT` on all 781 table LUTs and calling `updateUserStateBits` on each wrote a file **identical to RapidWright's own unmodified round trip (0 differing bytes)**, while Vivado's patch of the same LUTs changes 7,699 bytes (about 254 frames) on xcvu9p. The call therefore does not write LUT-as-logic contents, a gap in the API ([`template/results/rapidwright_test.log`](template/results/rapidwright_test.log)). The RapidWright round trip also re-encodes the file (910k differing bytes against Vivado's file).

A persistent Vivado session (checkpoint opened once, successive patches applied) was measured on the U50 flow:

| Item | t3 | cbt1 |
|---|---|---|
| Open routed checkpoint (once) | 130.6 s | 146.7 s |
| Set INIT per update (median of later runs) | 0.46 s | 4.67 s |
| `write_bitstream -cell` per update (median, range) | 277.5 s (275.3 to 281.5) | 348.5 s (340.9 to 379.6) |
| First write after opening | 321.2 s | 371.3 s |
| **Per update, persistent session** | **278.0 s** | **353.2 s** |
| Vivado patch path of R1 | 524.7 s | 541.4 s |
| `write_bitstream -reference_bitfile` difference stream | 223.7 s, 2,181,672 bytes | 285.6 s, 2,406,924 bytes |

The persistent session removes the 130 to 150 s open and is 1.9x (t3) and 1.5x (cbt1) faster than the R1 path, still about 180 to 230 times slower than the Python writer. Evidence: [`bitpatch/results/vivado_session_t3.log`](bitpatch/results/vivado_session_t3.log), [`bitpatch/results/vivado_session_cbt1.log`](bitpatch/results/vivado_session_cbt1.log) (`grep '^RUN'`). Vivado's difference streams are valid (6 of 6 CRC checks and `SW_CRC` recompute correctly, [`diffbit_check.log`](bitpatch/results/diffbit_check.log)), 7.2% and 7.8% of the full file, and save only 18 to 19% of the write time. On xcvu9p (R0) the same option produced a 103 KB file for OpenML in 41.9 s (0.13% of the 80 MB bitstream; [`partial_bitstream_openml.log`](template/results/partial_bitstream_openml.log)); loading was not tested there, and a bare xcu50 bitstream fails an HBM card-safety rule (DRC PPURQ-1) unless the CATTRIP pin is driven, so bitstream timing was done on xcvu9p.

### 4.4 `bitpatch.py`: Vivado-free update (seconds)

`bitpatch.py` (standard library only) writes the ULP partial bitstream of an updated model from the template's bitstream, a per-template **map** from LUT INIT bits to frame bits, the per-frame ECC and both CRCs. `xclbinutil --replace-section BITSTREAM:RAW:out.bit` builds the xclbin. Structural facts it relies on are in Appendix A; the code is in [`bitpatch/`](bitpatch/).

**Coverage of open databases.** prjuray covers Kintex/Virtex UltraScale(+) and Zynq UltraScale+ (ZU3EG, XCKU025/035, XCZU2EG to XCZU7CG, possible XCKU11P and XCVU13P) but no xcu50, VU35P or VU37P, and documents no LUT INIT, ECC or CRC; `prjuray-db` holds only a `zynqusp` directory (GitHub pages fetched 31 Oct 2026). The map was learned from Vivado output.

**Learning a map (one-off per routed template)** ([`bitpatch/learn.py`](bitpatch/learn.py), [`learn.tcl`](bitpatch/learn.tcl)): one persistent Vivado session opens the routed checkpoint once, then for each content set runs `set_property INIT` and `write_bitstream -cell level0_i/ulp`. Content sets: all-zero (Z), 16 to 22 binary-code runs (logical bit i set to bit k of i+1 in run k), all-ones (O), S50 and S90 (50% and 90% of cells zeroed), Rnd3, S1. A physical bit belongs to logical bit i if its flip pattern over the code runs equals i+1 and it flips in O. ECC columns are solved by Gaussian elimination; layout classes (multi-frame-write groups) and the CRC (by linearity) are modelled.

**Table 4.4: maps**

| Template | Learning streams | Logical bits mapped | Physical bits | ECC columns | LUT frames | Vivado session |
|---|---|---|---|---|---|---|
| t3 (OpenML) | 23 | 49,984 / 49,984 | 49,984 | 1,472 solved, 0 inconsistent, 15,840 lane fields verified, 0 mismatches | 180 | 28 writes, 2.3 h (8,191 s incl. difference test) |
| cbt1 (CERNBox) | 26 | 346,624 / 346,624 | 359,680 (204 SLICEM cells store each INIT bit twice: 13,056 bits) | 2,752 solved, 0 inconsistent, 60,000 verified, 0 mismatches | 600 (576 + 24) | 30 writes, 3.1 h (11,150 s) |
| L | 29 (T0, Z, C00 to C21, O, S50, S90, Rnd3, S1) | 2,920,448 / 2,920,448 | 114,944 stored twice in 1,796 SLICEM cells | 2,880 solved, 0 inconsistent, 392,448 lane fields verified, 0 mismatches | 3,504 (132 + 3,372) | 29 learning writes, 2.73 h (305 to 366 s each) plus 9 held-out writes (4,037 s) |

Maps: [`maps/t3.npz`](bitpatch/maps/t3.npz) (171 KB, sha256 `e742b100...`), [`maps/cbt1.npz`](bitpatch/maps/cbt1.npz) (255 KB, `ed752e4d...`), [`maps/L.npz`](bitpatch/maps/L.npz) (1.04 MB, `3943552e...`, [`L.npz.sha256`](bitpatch/maps/L.npz.sha256)). A map is valid for one template bitstream; the map stores the template's sha256 and `bitpatch.py` refuses another file. Logs: [`learn_t3.log`](bitpatch/results/learn_t3.log), [`learn_cbt1.log`](bitpatch/results/learn_cbt1.log), [`L/learn.log`](bitpatch/results/L/learn.log), [`L/learn_sessions.txt`](bitpatch/results/L/learn_sessions.txt).

**Writer and checks.** `bitpatch.py <template.bit> <map.npz> <patch.txt> -o out.bit [--timing] [--no-verify]` flips the mapped data bits (both copies for SLICEM cells), updates ECC and the configuration CRC checks by linearity, regenerates the section body when a patched frame changes layout class (t3 only; cbt1 never needed it), recomputes `SW_CRC` and the length field, and keeps the template header. `--selftest` fails if an empty patch does not reproduce the template, or if a single-INIT-bit patch does not flip exactly the mapped bit(s), change only ECC bits and the CRC check word(s), and leave all 6 CRC checks and `SW_CRC` valid ([`selftest_t3.log`](bitpatch/results/selftest_t3.log), [`selftest_cbt1.log`](bitpatch/results/selftest_cbt1.log)). A **read-back check** (default on) decodes the output with a separate packet walker that does not use the writer's layout model, expands every `FDRI` run and multi-frame-write target into a frame image, compares every untouched frame with the template, every touched frame with template plus mapped bits plus recomputed ECC (derived again from the new INIT values), recomputes all CRC checks from the written words, and checks the header; on any mismatch the program exits with `READ-BACK CHECK FAILED, nothing written`. Three negative selftests (one-bit corruption with consistent header, the output of one patch checked against another, consistent CRCs with a wrong ECC field) are rejected for both maps. The check shares packet definitions and the ECC and CRC models with the writer, so it closes the layout-class gap but cannot find an error in those models; those were checked separately against Vivado output.

**Table 4.5: held-out byte identity against a fresh Vivado `write_bitstream -cell level0_i/ulp` of the same contents** (header differs only in the date and time fields; `verify.py`). The sets were never read by `harvest.py`, `learn.py` or the layout rule. H20 (seed 777) and V1 to V4 (seed 20261031) are generated, not taken from the repository ([`genruns.py`](bitpatch/genruns.py), [`genvalid.py`](bitpatch/genvalid.py)).

| Template | Sets | Result | Logs |
|---|---|---|---|
| t3 | A, Brand (empty patch), Bpert, Brand2, H20, V1 to V4 (9 sets; 25,077 / 0 / 25,102 / 25,018 / 4,488 / 7,316 / 18,515 / 24,857 / 14,061 differing INIT bits) | 9 of 9 identical | [`heldout_t3.log`](bitpatch/results/heldout_t3.log), [`heldout_t3_valid.log`](bitpatch/results/heldout_t3_valid.log) |
| cbt1 | A, Brand (empty), Bpert, H20, V1 to V4 (8 sets; 173,534 / 0 / 173,508 / 33,730 / 54,062 / 130,392 / 173,178 / 102,959 bits) | 8 of 8 identical | [`heldout_cbt1.log`](bitpatch/results/heldout_cbt1.log), [`heldout_cbt1_valid.log`](bitpatch/results/heldout_cbt1_valid.log) |
| L | HA, HB, HC (random seeds 2002 to 2004), V1, V2, V4, H20, Brand (empty), T (trained L) | 9 of 10 identical; **V3 refused** | [`L/heldout_L.log`](bitpatch/results/L/heldout_L.log), [`L/heldout_L_T.log`](bitpatch/results/L/heldout_L_T.log) |

"Brand" is the template's own contents, so those entries test that an empty update is the identity; the informative sets are the others. The 17 t3/cbt1 sets are also identical with the read-back check on. The t3-to-A output equals the 26 Oct Vivado-written `patched_t3A.bit` except 4 time-field bytes; the same holds for cbt1 ([`r1_reference_check.log`](bitpatch/results/r1_reference_check.log)); a fresh Vivado write of the unpatched checkpoint equals the `v++` xclbin bitstream except the time field ([`template_vs_fresh.log`](bitpatch/results/template_vs_fresh.log)). **V3 failure for L:** a deliberately structured set (half-word patterns, frames whose word 0 is `FFFF`) makes many frames equal; 132 LUT frames lie in section 1, which has no layout model, so the writer raises `NotImplementedError: patched frame may change class in section 1` instead of guessing. No random or trained set hit this. Other unsupported patches also raise errors (two sections changing layout, unknown frame address). The cluster-built (Python 3.6) L-to-A bitstream is byte-identical to the Vivado golden (command not logged in a file).

**Table 4.6: patch plus `xclbinutil`, median of 5** ([`bp_time_cluster.log`](bitpatch/results/bp_time_cluster.log), [`bpt_t3.log`](bitpatch/results/bpt_t3.log), [`bpt_cbt1.log`](bitpatch/results/bpt_cbt1.log), [`bpt_L.log`](bitpatch/results/bpt_L.log))

| Template | Setting | Total | Node / load | Speed-up over Vivado patch path |
|---|---|---|---|---|
| t3 | read-back on (default) | 3.165 s (range 3.132 to 3.739) | node01, load 4.4 | 166x (524.7 s) |
| t3 | `--no-verify` | 2.088 s | same | 251x |
| cbt1 | read-back on | 3.323 s | same | 163x (541.4 s) |
| cbt1 | `--no-verify` | 2.072 s | same | 261x |
| t3, before the check existed | none | 1.526 s | node06, load about 1 | 344x |
| cbt1, before the check existed | none | 1.533 s | same | 353x |
| t3 (R3 rerun) | read-back on / off | 3.11 s / 2.05 s | node01, load 15 to 18 | |
| cbt1 (R3 rerun) | read-back on / off | 3.27 s / 2.03 s | same | |
| L (R3) | read-back on / off | 8.00 s / 4.63 s | same | (no Vivado reference for L) |

The read-back check costs 1.08 s (t3) and 1.25 s (cbt1) on the cluster; both settings write identical bitstreams. A breakdown on the workstation (Python 3.12, t3 to A): load and parse 0.36 s, flips 0.01 s, frames and ECC 0.06 s, class check 0.37 s, write 0.70 s, CRC and file write 0.14 s, total 1.2 s without and 2.1 to 2.2 s with the check. Time depends little on model size (1.2 s for 25,077 flips, 1.2 to 1.8 s for 173,534 flips) but grows for L (1.46 M INIT bits).

Limits: a map is tied to one routed template (cell-to-site assignment), a new template needs a new set of about 30 Vivado runs; the template must be dense (with sparse templates many LUT frames become class members and the in-place path does not apply); the 46 prologue frames are taken unchanged from the template (never LUT frames); the layout model was tested on 23 + 9 streams (t3) and 26 + 8 (cbt1) only. Rule "R2" (section 4.6) is empirical.

### 4.5 `bitdiff.py`: Vivado-free difference bitstream

`bitdiff.py` writes only the frames that differ from the template. The template's header and command skeleton are kept (same 10 DESYNC-delimited sections, IDCODE, COR0, MASK, CTL0, CTL1, RCRC, GRESTORE, LFRM, START, DESYNC); in every frame section the frame-write packets are removed and the changed frames are written as plain runs; per-frame ECC is the learnt one; the six configuration CRC check words are recomputed (a correct CRC is written, the check is not disabled); `SW_CRC` and the length field are recomputed. The type-2 padding blocks in register 30 take their lengths from Vivado's own difference bitstream of the same template (`maps/<tag>.pads.json`); the reason for the padding and the rule that sets its length were not established.

**Frame addresses** ([`farwalk.py`](bitpatch/farwalk.py), [`farwalk_loo.log`](bitpatch/results/farwalk_loo.log)): the stream states explicit addresses for 43,905 frames of the big section. FAR increases strictly with rank; column sizes come from rank-adjacent anchors (422 distinct columns, none disagreeing between rows). An address is accepted only if walking from the nearest lower anchor to the frame and on to the next higher anchor reproduces that anchor exactly. All LUT frames of the big section were certified (t3: 167 walked + 13 exact of 180; cbt1: 570 + 6 of 576). Leave-one-out on 8,000 random anchors: 7,953 reproduced, 0 wrong, 47 not certifiable.

**Frame census** ([`census_t3_cbt1.log`](bitpatch/results/census_t3_cbt1.log), [`L/census_L.log`](bitpatch/results/L/census_L.log)): every real patch changes every LUT-INIT frame (dense contents), so the minimal update is the set of LUT-INIT frames.

| Template | Full ULP file | Frames in frame sections | LUT-INIT frames | INIT bits changed (A) | Runs | Frame data with run framing | Share of full file |
|---|---|---|---|---|---|---|---|
| t3 | 30,488,512 B | 77,185 | 180 | 25,077 | 15 | 73,020 B | 0.240% |
| cbt1 | 30,706,688 B | 77,256 | 600 | 173,534 | 50 | 243,400 B | 0.793% |
| L | 32,987,176 B | 77,270 | 3,504 | 1,461,001 | 292 | 1,421,456 B | 4.309% |

The L sets with sparse changes (H20, V1) change 3,416 and 3,444 frames.

**Table 4.7: validation** (`--verify GOLDEN --selftest`; golden = fresh Vivado write of the same contents; maps not learnt from these sets)

| Check | t3 A | t3 V2 | cbt1 A | cbt1 V2 | L A | L V2 | L T (trained) |
|---|---|---|---|---|---|---|---|
| 1 frame-image simulation by independent decoder (`framedec.py`): frames written / compared / mismatches | 180 / 77,185 / 0 | 176 / 77,185 / 0 | 600 / 77,256 / 0 | 600 / 77,256 / 0 | 3,504 / 77,270 / 0 | 3,496 / 77,270 / 0 | 3,504 / 77,270 / 0 |
| 2 CRC checks recomputed, bad | 6, 0 | 6, 0 | 6, 0 | 6, 0 | 6, 0 | 6, 0 | 6, 0 |
| header length and `SW_CRC` valid | yes | yes | yes | yes | yes | yes | yes |
| 4 negative test (one data word flipped, CRCs and header consistent): mismatches found | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| `diff.bit` size | 762,064 B | 760,576 B | 908,976 B | 908,976 B | 2,075,144 B | 2,072,960 B | 2,075,144 B |
| Vivado `-reference_bitfile` size | 2,181,672 B | 2,179,496 B | 2,406,924 B | 2,406,924 B | 3,893,948 B | 3,890,640 B | none made |

Logs: [`e2_t3_A.log`](bitpatch/results/e2_t3_A.log), [`e2_t3_V2.log`](bitpatch/results/e2_t3_V2.log), [`e2_cbt1_A.log`](bitpatch/results/e2_cbt1_A.log), [`e2_cbt1_V2.log`](bitpatch/results/e2_cbt1_V2.log), [`L/e2_L_A.log`](bitpatch/results/L/e2_L_A.log), [`L/e2_L_V2.log`](bitpatch/results/L/e2_L_V2.log), [`L/e2_L_T.log`](bitpatch/results/L/e2_L_T.log). Check 1 does not test addresses (the decoder uses `farwalk.py`'s addresses); check 3 (`checkdiff.py`) does, against Vivado's own difference bitstream: in all six cases every frame written is also written by Vivado at the same address with the same content (0 frames written only by `bitdiff.py`, 0 with different content); Vivado's file is a superset (about 4,900 more frames; those that could be addressed equal the template frame, the unaddressable ones in small sections were not verified). The pre-submission check on the t3 stream found the skeleton equal to Vivado's, the register-30 packets identical including padding lengths 37,690, 37,751, 52,258, 42,748, and 180 of 180 frames equal to Vivado's at the same address ([`precheck_diff_t3A.log`](bitpatch/results/precheck_diff_t3A.log)). Sizes: 0.76 MB (t3), 0.91 MB (cbt1), 2.08 MB (L) against full files of 30.5, 30.7, 33.0 MB.

**Timing** (median of 5, node01 load 15 to 18): `bitdiff.py` 1.89 s (t3), 2.17 s (cbt1), 4.23 s (L), against `bitpatch.py` without read-back 2.05, 2.03, 4.63 s.

**Card:** see section 4.9. Unchecked: whether shorter padding would also load, whether padding is needed at all, and the `swap_diff_viv` variant (keeping the unchanged small sections), which was prepared but not run. The `.ll` file (`-logic_location_file`, 514 MB for t3) does not list LUT-as-logic INIT bits (no line for LUT frame 0x00042201) and was deleted.

### 4.6 The FFFF rule

Rule R2 of the layout model: a patched LUT frame whose word 0 low half is `FFFF` is never merged with a template frame or class of equal content. It was derived from 9 of the 22 t3 training streams in which it changes the prediction and then frozen; of the 17 held-out and validation sets only t3 V2 exercises it, and V2 was reproduced byte for byte. In R3 ([`ffff_inv.py`](bitpatch/ffff_inv.py)) the rule was inverted in memory (nothing edited) and run on t3 V2 ([`ffff_t3_V2.log`](bitpatch/results/ffff_t3_V2.log)):

| Item | Result |
|---|---|
| R2 rule vs fresh Vivado V2 | byte-identical (header date/time only) |
| Inverted rule | 30,488,032 B instead of 30,488,344 B; read-back check passed inside `bitpatch.py` |
| Byte comparison, inverted vs Vivado | differs (13.1 M bytes after the first layout change: different grouping) |
| Frame image by independent decoder (`imgcmp.py`) | IMAGE-EQUAL: 77,185 frames, 0 differ; 6 of 6 CRC checks valid in both |
| Card (`ffff_inv`) | PASS, 0 mismatches vs V2, 65,528 vs Brand |

Vivado writes the 3 patched frames of column 68 (minors 5 to 7, word 0 = `0000ffff`) as their own multi-frame group and leaves the template's group of 2 (column 164) alone; the inverted rule makes one group of 5; the frame contents are the same. The rule therefore changes the layout (grouping into multi-frame writes) and leaves the configuration contents unchanged. **The reason for Vivado's behaviour was not found** (about 40 minutes spent; equal-content frames are often written as several groups in the template, so equal content alone is not the criterion; candidates are column or minor). A UG570 and prjuray search found no statement.

### 4.7 byteman and bitman against `bitpatch.py`

Workstation only; nothing run on the cluster or card ([`baselines/byteman/logs/`](baselines/byteman/logs/)).

**Table 4.8: capability of byteman (FPT 2022, commit 24752871, version 1.3, Apache-2.0, built locally in 4.7 s) on the real t3 template**

| # | Item | byteman |
|---|---|---|
| 1 | recognises xcu50 / VU35P | yes (`XCU50()` is an alias of `XCVU35P()`) ([`h2_1_device.log`](baselines/byteman/logs/h2_1_device.log)) |
| 2 | parses the compressed multi-frame-write partial | partial: reads without error but ignores `CMD MFW` and `MFWR` (all 42,128 member frames of the t3 template, 15,981 non-zero); its listing is wrong (5,791 `FDRI` lines against 3,878 real packets, 106,676 "Bad instruction" lines against 42,128 `MFWR`) and cannot be re-assembled ([`h2_2d_counts_and_controls.log`](baselines/byteman/logs/h2_2d_counts_and_controls.log)) |
| 3 | single frames or bits | yes, at word granularity with a mask (`-change word`) |
| 4 | LUT INIT map | no (no LUT, INIT, SLICE or ECC code); an external map is needed |
| 5 | recomputes ECC and CRC | no; the output writes `CMD RCRC` but never the CRC register, and the header `SW_CRC`/`COMPRESS` fields are not produced |
| 6 | writes a partial or difference bitstream | partial: a rectangle of whole columns at clock-region-row granularity, uncompressed; no difference command; part name rewritten to `xcu50-fsvh2104-2lv-e` |

**t3 to A with byteman** (glue in [`baselines/byteman/`](baselines/byteman/); frame labels come from byteman's listing of its own uncompressed output; positions from `bitpatch/maps/t3.npz`):

| Check | V1 data bits only (2,564 commands) | V2 data bits plus ECC words from `bitpatch.py` (2,923 commands) |
|---|---|---|
| 180 LUT frames equal to the reference frame at the same position | 0 of 180 (all differ only in ECC words 45 and 46) | 180 of 180 |
| other frames of byteman's image changed | 0 | 0 |
| whole image vs golden A (non-zero frame multiset) | not equal (24,382 reference frames without a match, 12,032 extra) | not equal (24,202, 11,852) |
| same comparison for the unedited template read and written back | not equal (24,202, 11,852) | same |

The whole-image mismatch is identical for the unedited template, so it is a property of byteman's reading and writing of this stream; its cause was not found (extra frames are not run pads or multi-frame-write buffers; not tested: column range against byteman's xcu50 column count, SLR switching). The edit's partial output is 709,657 bytes, 1,892 frames (rows 0 to 1, columns 18 to 46), uncompressed and without a configuration CRC check word; acceptance by `xclbinutil` or a card was not tested. Median of 5 on the workstation: byteman 0.065 s (partial) and 0.111 s (full device, 56.6 MB) for the tool alone with commands prepared elsewhere (glue `mk_byteman_cmds.py` 1.169 s); `bitpatch.py` 0.738 s without and 1.264 s with the read-back check ([`h3_6_timing.log`](baselines/byteman/logs/h3_6_timing.log)).

**What `bitpatch.py` adds** (measured against byteman on this device and file): the INIT-bit map and ECC columns for xcu50; application of multi-frame-write groups and class-layout regeneration; the configuration CRC checks and `SW_CRC`; a compressed output with the template's header, byte-identical to Vivado for 17 of 17 held-out sets; a read-back check by an independent decoder. It does not add a faster raw edit (byteman's word edits are about ten times faster for the tool alone), a general device model, or any claim for other devices; whether byteman could do the update with a different workflow (decompress, edit, recompress) was not tried.

**bitman** (DATE 2017): no public source was found; a repository with prebuilt binaries and headers exists (`khoapham/bitman`, last commit 27 Mar 2020). The binary was not executed (running the unauditable prebuilt binary was blocked by the permission check and not worked around). Static evidence only ([`h1_bitman_static.log`](baselines/byteman/logs/h1_bitman_static.log)): the binary's strings list `XCKU025/035/040`, `XCVU9P`, `XCZU3EG`, `XCZU9EG` and no `xcu50`, `vu35`, `vu37` or `u50`; the README documents `-S COL ROW LUT value_h value_l`; the words `crc`, `ecc`, `compress`, `mfw`, `multiple` do not occur in its README or header. All other rows are "not tested".

**Correction of the earlier FAR layout (found by this comparison).** The frame address register layout is **block[26:24], row[23:18], column[17:8], minor[7:0]**; the earlier anatomy note (block 25:23, row 22:17, column 16:7, minor 6:0) was one bit position off. In the 44,607 FAR values of the t3 template bits 17 and 23 are never set under the old reading; under the new reading the blocks are {0, 1} and the rows {0, 1, 2, 3} (old reading: {0, 2} and {0, 2, 4, 6}); in 2,113 of 2,115 template runs with a unique first frame, byteman's (column, minor) label equals the FAR fields under the new layout ([`h3_4_farlayout_and_placement.log`](baselines/byteman/logs/h3_4_farlayout_and_placement.log)). `bitpatch.py` does not decode FAR fields and is unaffected; `relayout.py` tests `fars[0] >> 23 == 2` for block type 1, which agrees with the corrected layout.

### 4.8 Runtime-writable baselines: LUTRAM, RAM64M8, CFGLUT5

Three writable implementations of the R2 netlist (same wiring, input register, per-neuron output register and output format; only the table implementation differs), xcu50 out-of-context, 3.333 ns, R2 flow without the template additions ([`baselines/lutram_cfglut5/`](baselines/lutram_cfglut5/)): **LUTRAM from explicit `RAM64M8` primitives (primary baseline)**, LUTRAM inferred from behavioural Verilog, and CFGLUT5. RAM64M8 groups seven 64-entry slices across neurons of a layer per primitive (port H cannot hold an eighth slice, its read address equals the write address) and writes one row of a group per cycle (64 cycles per group, write bus 21 to 27 bits). Vivado 2025.1 expands the `CFGLUT5` macro into `SRLC32E` cells with no `CFGLUT5` cell left; each RAM64M8 appears as 8 `RAMD64E` (checked in the routed design: no group was split across slices). The UG974 CFGLUT5 page does not state the shift direction; it was taken from the Xilinx simulation model (`data <= {data[30:0], CDI}`). The UG574 page does not mention CFGLUT5, so the SRL mapping is an inference from tool behaviour.

**Table 4.9: area and timing** (template = R2 template LUT count of the same model; [`results/summary.csv`](baselines/lutram_cfglut5/results/summary.csv))

| Model | RAM64M8 LUT (x template) | Inferred LUTRAM LUT (x) | CFGLUT5 LUT (x) | Template LUT | WNS RAM64M8 / inferred / CFGLUT5 / template (ns) |
|---|---|---|---|---|---|
| poly_w6 | 120 (1.333) | 222 (2.467) | 180 (2.000) | 90 | 1.853 / 1.714 / 1.875 / 2.512 |
| poly_w8 | 679 (1.326) | 1,115 (2.178) | 1,088 (2.125) | 512 | 0.975 / 0.738 / 0.648 / 2.078 |
| poly_w10 | 3,516 (1.277) | 5,780 (2.099) | 5,508 (2.000) | 2,754 | 0.325 / 0.340 / 0.523 / 1.449 |
| poly_w12 | 14,494 (1.211) | 24,813 (2.073) | 24,432 (2.041) | 11,968 | 0.182 / 0.040 / 0.182 / 0.291 |
| poly_w12b3 | 15,002 (1.212) | 24,747 (2.000) | 25,218 (2.038) | 12,376 | 0.069 / 0.206 / 0.161 / 0.593 |
| dwn_md1 | 746 (1.260) | 1,437 (2.427) | 1,085 (1.833) | 592 | 0.918 / 0.488 / 1.020 / 1.350 |
| L | 61,690 (1.272) | 93,471 (1.928) | 98,720 (2.036) | 48,484 | **-0.268 / -0.812 / -0.009** / +0.188 |

Slices are packed across neurons within a layer, 7 per RAM64M8 (fill 92% for `poly_w6`, at least 97.5% elsewhere). The earlier per-neuron packing (kept in [`results/old_perneuron/`](baselines/lutram_cfglut5/results/old_perneuron/)) gave 4.0x (`poly_w6`), 2.04x (`poly_w8`), 7.5x (`dwn_md1`) and 1.16 to 1.26x at k >= 10, with 64 cycles per neuron and update times of 16 us (`poly_w10`) and 50 us (`L`). All R2-size builds meet 3.333 ns (slack 0.04 to 1.9 ns); the large model `L` does **not** meet 300 MHz in any writable form (single placement each; -0.009 ns is within placement noise, the other two are not), while the `L` template built with the unchanged R2 flow has +0.188 ns. No BRAM and no DSP in any build.

**Functional check (D4):** post-route functional simulation (15,000 vectors, 10,000 for `L`, tables zero at the start): load A gives 0 mismatches against golden A, rewrite to B gives 0 against golden B, both negative controls mismatch on every vector, for 6 models x 3 implementations plus `L` CFGLUT5 (19 builds; the six RAM64M8 builds were redone after the packing change; [`results/*/funcsim.log`](baselines/lutram_cfglut5/results/)). `L` CFGLUT5 funcsim took 3.0 h. **Not run:** `L` with inferred LUTRAM (load of 966,656 cycles) and with the cross-neuron RAM64M8 (417,280 cycles, about 10 h of xsim for two loads; stage cancelled, [`results/L_lutram8/stages.log`](baselines/lutram_cfglut5/results/L_lutram8/stages.log)). The earlier per-neuron `L` RAM64M8 netlist did pass D4 ([`results/old_perneuron/L_lutram8/funcsim.log`](baselines/lutram_cfglut5/results/old_perneuron/L_lutram8/funcsim.log)), but that is a different netlist.

**Table 4.10: update time at 300 MHz** (cycles from the generators; bytes on the write bus)

| Model | RAM64M8 | Inferred LUTRAM | CFGLUT5 | Payload |
|---|---|---|---|---|
| poly_w6 | 896 cycles, 2.99 us | 2,560, 8.53 us | 256, 0.85 us | 720 B |
| poly_w10 | 23,808, 79.4 us (bus 23 bits, 68,448 B) | 77,824, 259.4 us | 4,096, 13.65 us | 20,736 B |
| poly_w12 | 103,040, 343.5 us (322,000 B) | 339,968, 1,133 us | 16,384, 54.6 us | 90,112 B |
| dwn_md1 | 4,672, 15.6 us (12,264 B) | 32,000, 106.7 us | 64, 0.21 us | 4,000 B |
| L | 417,280, 1,390.9 us (1,408,320 B) | 966,656, 3,222 us | 16,384, 54.6 us | 365,056 B |

(Other rows in [`results/summary.csv`](baselines/lutram_cfglut5/results/summary.csv).) CFGLUT5 needs 32 x longest chain cycles. In the D6 card format the inferred LUTRAM sends one 16-byte stream beat per entry (1,245,184 B for `poly_w10`, 60 times the payload); a packed format was not built. Parallel write ports multiply the inferred LUTRAM speed (`L` at P = 32: 32,768 cycles, generator only).

**Capacity** (linear extrapolation of the `L` build; whole device, out-of-context reports, no routing limit, not the Vitis dynamic region; [`capacity_L.csv`](baselines/lutram_cfglut5/results/capacity_L.csv)): 871,680 CLB LUTs, of which 403,200 can be LUT as memory (46.3%).

| Kind | LUT per 1,000 table bits (L) | Binding resource | Largest table payload | In units of the L payload (2.92 Mbit) |
|---|---|---|---|---|
| template (LUT6 INIT) | 16.60 | CLB LUTs | 52.5 Mbit | 18.0 |
| LUTRAM RAM64M8 (cross-neuron) | 21.12 | LUT as memory | 22.6 Mbit | 7.7 |
| LUTRAM inferred | 32.01 | LUT as memory | 19.1 Mbit | 6.5 |
| CFGLUT5 (SRLC32E) | 33.80 | LUT as memory | 12.9 Mbit | 4.4 |

**Card (D6):** `poly_w10` with the inferred-LUTRAM top, the table written through a second `mm2s` stream (kernel `rtw_axis`; wrapper simulation with random gaps 0 mismatches for A and B and 2,000 control mismatches; link 82:51 min on node01, WNS +0.054 ns; [`results/d6/`](baselines/lutram_cfglut5/results/d6/)). The gate run of 1 Nov 20:44 passed: mismatches A/B 0/0 over 65,536 vectors, controls 65,536/65,536, load 3,798.1 ms; write A 3.771 ms (first-run overhead, 0.534 ms sync); **write B 0.341 ms stream and 0.439 ms host sync** (77,824 entries: 4.4 ns per entry against 3.33 ns if one beat per cycle, i.e. about 80 us of overhead); inference runs 0.405 and 0.349 ms. The host was rebuilt with a 10 s timeout on every wait before submission. The kernel is the inferred-LUTRAM variant, not the RAM64M8 one (not rebuilt after the packing change); nothing was verified on hardware for RAM64M8 or CFGLUT5.

**Block RAM tables.** The same netlists with every neuron table in its own block RAM, written through the RAM's second port while the network runs (generator `gen_lutram.py` with `BRAM=1` or `BRAM=2`, same write interface as the inferred LUTRAM, same out-of-context flow). Two variants: `bram` reads in one clock cycle, so the block RAM's read register replaces the neuron's output register and the network has the same number of cycles as the template; `bram2` adds the block RAM's output register, one more cycle per layer, for a higher clock rate. For `bram`, Vivado rejected `ram_style = "block"` (warning Synth 8-6849) and fell back to LUTRAM, so that variant instantiates the `xpm_memory_sdpram` macro (block primitive, read latency 1); `bram2` is inferred. Every build placed one BRAM18 per neuron table and no table in LUTs.

**Table 4.9b: block RAM tables at 300 MHz** (3.333 ns target; single placement per design; [`results/bram_compare.csv`](baselines/lutram_cfglut5/results/bram_compare.csv), built by [`bram_compare.py`](baselines/lutram_cfglut5/bram_compare.py))

| Model | Neuron tables | BRAM18 (share of 2,688) | LUT `bram` / `bram2` | Template LUT | WNS `bram` / `bram2` / template (ns) | Cycles `bram` / `bram2` / template |
|---|---|---|---|---|---|---|
| poly_w6 | 40 | 40 (1.5%) | 42 / 42 | 90 | 1.044 / 1.468 / 2.512 | 4 / 7 / 4 |
| poly_w10 | 76 | 76 (2.8%) | 79 / 82 | 2,754 | 0.501 / 0.461 / 1.449 | 4 / 7 / 4 |
| poly_w12 | 83 | 83 (3.1%) | 87 / 87 | 11,968 | 0.519 / 0.564 / 0.291 | 4 / 7 / 4 |
| dwn_md1 | 500 | 500 (18.6%) | 485 / 478 | 592 | 0.125 / 0.289 / 1.350 | 4 / 6 / 4 |
| L | 236 | 236 (8.8%) | 240 / 241 | 48,484 | 0.145 / 0.445 / +0.188 | 5 / 9 / 5 |

Every block RAM build meets 300 MHz, including `L`, which no LUT-based writable form met. At 300 MHz `bram` therefore has the template's latency in cycles and in nanoseconds. Post-route functional simulation (D4, 15,000 vectors) gave 0 mismatches for A and for B and mismatches on every vector for both negative controls in all eight small builds, and the same for both `L` builds over 10,000 vectors (966,656 load cycles per table set; 33 and 72 min of simulation) ([`results/*_bram*/funcsim.log`](baselines/lutram_cfglut5/results/)).

**Table 4.9c: inference latency at the highest clock reached** (1.0 ns target, the four models of the 1.0 ns template study in section 5.2; achieved period = the larger of target minus WNS and target minus pulse-width slack; [`results_clk1/`](baselines/lutram_cfglut5/results_clk1/))

| Model | Template: period, latency | `bram`: period, latency (x template) | `bram2`: period, latency (x template) |
|---|---|---|---|
| poly_w6 | 0.775 ns, 3.10 ns | 1.736 ns, 6.94 ns (2.24x) | 1.569 ns, 10.98 ns (3.54x) |
| neura_w10 | 1.207 ns, 4.83 ns | 2.073 ns, 8.29 ns (1.72x) | 1.569 ns, 10.98 ns (2.27x) |
| poly_w12 | 1.551 ns, 6.20 ns | 2.111 ns, 8.44 ns (1.36x) | 1.594 ns, 11.16 ns (1.80x) |
| dwn_md1 | 0.992 ns, 3.97 ns | 2.699 ns, 10.80 ns (2.72x) | 2.487 ns, 14.92 ns (3.76x) |

A BRAM18 on this part has a minimum clock period of 1.569 ns (637 MHz, the pulse-width check in the timing reports); it sets the period of two of the four `bram2` builds (`poly_w6`, `neura_w10`), while the fastest template reached 0.775 ns. Pushed to its highest clock, a block RAM network takes 1.36 to 2.72 times the template's latency with the same cycles and 1.80 to 3.76 times with the output register. The block RAM count follows the number of neuron tables, not the table bits: `dwn_md1` uses 500 BRAM18 (18.6% of the device) for 32,000 table bits that the template holds in 592 LUTs, and the device holds at most 2,688 tables. A linear extrapolation of the `L` build by BRAM18 count gives 11.4 L-sized networks per device, 33.3 Mbit of tables (template 52.5 Mbit, RAM64M8 22.6 Mbit), with the LUTs left free. Writes take one entry per cycle per write port, the same cycle counts as the inferred LUTRAM in Table 4.10 (`poly_w10` 77,824 cycles, 259.4 us; `L` 966,656 cycles, 3,222 us at one port); no block RAM kernel ran on the card.

Deviations: `kan_openml` dropped (KANELE is VHDL with one `xpm` ROM per table, not an IR model); `L` has random A/B contents (seeds 101, 102) in the writable study; single placement per design; capacity is an extrapolation; the write path adds flip-flops absent from the R2 netlists.

### 4.9 Service interruption (downtime) on the card

`swap_host.cpp` ([`bitpatch/swap_host.cpp`](bitpatch/swap_host.cpp)) loads `design.xclbin`, runs 11 times, compares with the first expected file, releases kernels and buffers, loads the next xclbin, re-creates kernels and buffers, runs and compares with the second expected file. It records release, load, re-setup and run-0 times and their sum (last first output to first second output). Exit 0 only if both mismatch counts are 0. A 10 s timeout on both kernel waits was added before the runs.

| Folder | Second xclbin | Bitstream | FIRST load | SECOND load | Release | Re-setup | Run 0 | **Downtime** | SECOND mismatches own / first model |
|---|---|---|---|---|---|---|---|---|---|
| `swap_full` | `kan_t3A_bp.xclbin` | full, 30.5 MB | 3,469.9 ms | 3,949.0 ms | 0.30 ms | 7.02 ms | 6.07 ms | **3,962.4 ms** | 0 / 65,533 |
| `swap_diff` | `kan_t3_diffA.xclbin` | `bitdiff.py`, 0.76 MB | 3,585.9 ms | 2,374.3 ms | 0.24 ms | 9.60 ms | 8.52 ms | **2,392.7 ms** | 0 / 65,533 |

Both second designs gave the expected output of model A (0 mismatches over 65,536 samples) and differ from the Brand output in 65,533 words; the UUIDs differ from the first (`same_uuid_as_first=0`). The difference stream loads and takes effect on the U50 through XRT. The kernel median was unchanged (0.303 and 0.311 ms; 0.307 and 0.313 ms). The load time falls only from about 3.9 s to about 2.4 s for a bitstream 40 times smaller, so most of the load is fixed XRT/shell overhead; this rests on two runs and the run-to-run spread of the load time was not measured. Evidence: [`bitpatch/results/card/`](bitpatch/results/card/) (`out/metrics.txt` and `meta/stdout.txt` of the two 22:05 and 22:06 folders), host build [`e3_build_swap.log`](bitpatch/results/e3_build_swap.log), xclbin UUIDs [`e3_build_xclbins.log`](bitpatch/results/e3_build_xclbins.log). The t3 expected files are those of the earlier runs; `expected_V2.bin` comes from an RTL simulation of the t3 template with the V2 INITs, and the same flow with the A INITs reproduced the earlier `expected_A.bin` byte for byte ([`simt3_A.log`](bitpatch/results/simt3_A.log)). With a runtime-writable table the interruption is the write itself: 0.341 ms for 77,824 entries (section 4.8), with no xclbin load.

### 4.10 Comparison of ways to change a deployed LUT-network kernel

Device for all project measurements: Alveo U50, Vivado 2025.1, kernel at 300 MHz. "Not evaluated" means the project holds no number and no source was fetched.

| Method | What changes per update | Update time | Toolchain at deployment | Timing closure per update | Area cost | Service interruption | Device support |
|---|---|---|---|---|---|---|---|
| Trained netlist, full rebuild | whole design | 49.7 min mean of two clean `v++ -l` links (OpenML); 89.1 min for L | Vitis/Vivado | yes, every build (WNS +0.054 ns) | reference (1.00) | xclbin load about 3.5 s | any supported part; only xcu50 measured |
| DFX partial reconfiguration of a rebuilt module | one module re-implemented | not evaluated | not evaluated (UG909 describes a Vivado flow) | not evaluated | not evaluated | not evaluated (module swapped while the rest runs, per UG909) | UltraScale+ and Versal named in UG909 |
| Vivado INIT patch | INIT of 781 or 5,416 table LUT6 in a routed checkpoint, then a partial bitstream | 524.7 s OpenML, 541.4 s CERNBox (persistent session: 278.0 s, 353.2 s) | Vivado + routed checkpoint | none (routing unchanged, WNS +0.055 ns) | 1.00 to 1.42 over 24 models | xclbin load 3.58 s | xcu50 only |
| `bitpatch.py` | INIT bits, ECC, CRCs, `SW_CRC` of the ULP partial | 3.165 s (t3), 3.323 s (cbt1), 8.00 s (L) with read-back; 2.09, 2.07, 4.63 s without | none: Python plus `xclbinutil`; one-off map 2.3 h, 3.1 h, 2.73 h of Vivado session | none; byte-identical to Vivado on 17 of 17 (t3, cbt1) and 9 of 10 (L) held-out sets | as above | xclbin load 3.47 s (t3), 3.57 s (cbt1), downtime 3,962 ms | xcu50 only; map tied to one routed template |
| Difference bitstream (`bitdiff.py`) | only the changed frames (0.24% to 4.3% of the file) | 1.89 s (t3), 2.17 s (cbt1), 4.23 s (L); Vivado-written equivalent 223.7 s, 285.6 s | as `bitpatch.py` | none | as above | **downtime 2,392.7 ms** (PASS, two runs) | xcu50, one template |
| LUTRAM (RAM64M8 / inferred) | table written through the write port | 79.4 us (`poly_w10`), 1.39 ms (L) for RAM64M8; card rewrite 0.341 ms (inferred) | Vivado for a new design only | the writable design must itself meet timing (L fails at 300 MHz) | 1.21 to 1.33x template (RAM64M8); 1.9 to 2.5x (inferred) | the write itself, no xclbin load | needs SLICEM LUTs (46.3% of device LUTs) |
| CFGLUT5 (maps to SRLC32E) | 32 bits shifted in serially per 5-input LUT | 13.7 us (`poly_w10`), 54.6 us (L) | as above | L: -0.009 ns | about 2.0x template | the shift itself | SLICEM; UltraScale and UltraScale+ |
| Block RAM tables (one BRAM18 per neuron table) | table written through the RAM's second port | 259.4 us (`poly_w10`), 3,222 us (L) at one write port, from cycle counts | as LUTRAM | meets 300 MHz up to L (+0.145 ns); at the highest clock 1.36 to 2.72x the template's inference latency (Table 4.9c) | 40 to 500 BRAM18 and under 500 LUTs; one BRAM18 per table | the write itself, no xclbin load | block RAM; at most 2,688 tables on the xcu50 |

The speed ratios among the measured rows: 49.7 min / 8.7 min = 5.7 for the Vivado patch, 2,978 s / 3.165 s = 941 for `bitpatch.py` (arithmetic on the cited rows). The area figure applies to the model widths measured (sections 5 and 4.8). Link times are single runs on a shared, loaded node.

### 4.11 Build and map cost of a new template

| Item | Value | Evidence |
|---|---|---|
| L template link (R1 flags, 300 MHz) | 1 h 23 min 42 s, WNS +0.050 ns, WHS +0.009 ns, 0 failing endpoints over 448,222 endpoints, 45,632 cells pin-locked; no 200 MHz fallback needed | [`bitpatch/results/L/link_summary.txt`](bitpatch/results/L/link_summary.txt) |
| L map | 29 learning writes (2.73 h session) + 9 held-out writes (4,037 s) + trained L (451 s); 3,035,392 positions with code, 0 rejected | [`bitpatch/results/L/learn_sessions.txt`](bitpatch/results/L/learn_sessions.txt), [`learnT_run.txt`](bitpatch/results/L/learnT_run.txt) |
| t3 / cbt1 maps | 28 and 30 Vivado writes, 2.3 h and 3.1 h | section 4.4 |
| L architecture | `TableNet("poly", F=4, beta=3, hidden=[256,128,64], obits=4, deg=2, N=8, seed=11)`, 256/128/64/5 neurons pruned to 156/57/18/5; 12 address bits in every layer; 48 input bits, 20 output bits; 45,632 table LUT6 (the plan expected 70k to 90k); `src_sha256` `c090c97a...7bd4` | [`bitpatch/L/arch.json`](bitpatch/L/arch.json), `mkarch.py --check` |

The sha256 is taken over the concatenation, for l = 0..3 of the pruned network, of the ASCII header `layer %d %d %d %d\n` (l, n_l, k_l, nb_l) followed by the pruned source matrix as little-endian int32. The trained L of the faithful PolyLUT recipe has the same wiring hash ([`families/faithful/L/MANIFEST.txt`](families/faithful/L/MANIFEST.txt)); `mk_trained_L.py` asserts it again. The L template contents are `ir.random_like(seed 1101)`, not the seed-7 template of the R2 flow. An RTL simulation of L (first 2,048 outputs, since elaboration alone takes 25 minutes) gave 0 mismatches for Brand and for the trained contents ([`L/simL_Brand.log`](bitpatch/results/L/simL_Brand.log), [`L/simL_T.log`](bitpatch/results/L/simL_T.log)).

### 4.12 Amortisation: when does the template path pay?

[`baselines/amortise.py`](baselines/amortise.py) (stdlib; figure [`amortise.png`](baselines/amortise.png), table [`amortise_table.txt`](baselines/amortise_table.txt)) computes the total time to deploy N models for OpenML on the figures above (each strategy also pays the 3.47 s xclbin load per model).

| Strategy | N = 1 | N = 10 | N = 100 | N = 1000 | Break-even N vs traditional |
|---|---|---|---|---|---|
| traditional (one link per model) | 49.7 min | 8.28 h | 82.82 h | 828.19 h | - |
| template + map + `bitpatch.py` | 3.17 h | 3.18 h | 3.35 h | 5.01 h | **4** |
| template + Vivado patch | 62.1 min | 2.36 h | 15.56 h | 147.60 h | 2 |
| template + LUTRAM write | not computed | | | | |

| Input | Value | Source |
|---|---|---|
| traditional link | 2,978.0 s | [`families/simplified/c5/res/time_o1.txt`](families/simplified/c5/res/time_o1.txt), `time_o2.txt` (mean) |
| template link | 3,199.0 s | `time_t1.txt`, `time_t2.txt` (mean) |
| map | 8,191.0 s | [`bitpatch/results/vivado_session_t3.log`](bitpatch/results/vivado_session_t3.log) (includes the difference-bitstream test) |
| `bitpatch.py` patch | 3.165 s | [`bitpatch/results/bp_time_cluster.log`](bitpatch/results/bp_time_cluster.log) |
| xclbin load | 3.4732 s | card run 1 Nov 00:14 |
| Vivado patch path | 524.7 s | [`hw/results/patch_t3A.log`](hw/results/patch_t3A.log) |

The break-even of 4 models is the smallest N at which the template route (link plus map plus N updates) is no slower than N traditional links; at large N the cost per model tends to 6.64 s. For L the traditional link is 89.1 min and the map about 4 h of Vivado session, so the break-even is also a few models (arithmetic on the cited figures, not produced by the script). The LUTRAM row is not computed because no OpenML LUTRAM link exists (the D6 kernel was `poly_w10`, link 82.9 min). The comparison treats the template link as the first of the N builds and assumes the model architecture is unchanged between updates.

### 4.13 Where an update lands in the configuration memory

[`bitpatch/heatmap/`](bitpatch/heatmap/) draws the configuration frames of the L template on the device grid: x is the configuration column (FAR column index), y the clock-region row (FAR row index), one panel per SLR. Frame addresses are decoded as block [26:24], row [23:18], column [17:8], minor [7:0] (Appendix A). [`heatmap.py`](bitpatch/heatmap/heatmap.py) takes two patch files (through the learned map, no bitstream needed), two bitstreams, or a list of frame addresses; `--clean` drops all tick labels for slides. Notes and commands: [`heatmap/notes.md`](bitpatch/heatmap/notes.md).

| Quantity (L template) | Value |
|---|---|
| Frame writes holding table-LUT INIT bits | 3,504, on 3,372 distinct addresses (132 SLICEM frames are written twice, in two stream sections, with the same data) |
| Placement of those frames | 107 configuration columns (3 to 201), clock-region rows 0, 1, 2 (1,284, 1,104 and 984 frames), all in SLR0, block type 0, minors 0 to 11 |
| Table INIT bits | 2,920,448 logical, 3,035,392 physical (SLICEM cells twice); at most 2,000 table bits in one frame of 2,976 data bits |
| Full update Brand to trained T | 1,460,227 data bits flip (50.0%), in all 3,372 addresses; equals `logical_flips` of the `bitdiff.py` run |

Checks: the frames that differ between the template bitstream and `L_T.bit` are exactly the 3,504 frame writes reported by `bitdiff.py`, all in CLB columns; the per-frame table computed from the two bitstreams is byte-identical to the one computed from the two patch files through the map. Two points are inferred, not verified: that the top-level frame stream is SLR0 (Vivado reports SLR0 as master and the second, nested stream holds no table bits), and the orientation of the row index (row 0 drawn at the bottom). A probe that settles the orientation (LUTs at known sites, difference bitstreams) is written ([`probe.tcl`](bitpatch/heatmap/probe.tcl)) but was not run. Figures: [`L_lut_frames_zoom.png`](bitpatch/heatmap/L_lut_frames_zoom.png), [`L_full_update_zoom.png`](bitpatch/heatmap/L_full_update_zoom.png); partial updates in section 6.2.

### 4.14 A non-neural workload: fixed-string signature matching

The template keeps any constants that live in LUTs rewritable, not only neural-network tables. Line-rate packet inspection compiles its signatures in as LUT constants, so each rule change needs a new bitstream. [`baselines/strmatch/`](baselines/strmatch/) builds the same matcher with the tables of section 4.8: 64 signatures of 16 bytes, P bytes per cycle (P = 8, 32, 64), one bit-sliced structure in which each 6-bit chunk of the 16-byte window at every byte position looks up a table that holds one bit per signature, followed by an AND over chunks and an OR over positions. Variants: `const` (plain `window == SIG` compare), `constbs` (constants in the same bit-sliced pipeline), `tmpl` (one pin-locked LUT6 per position, signature and chunk, built with dense random INITs), `lutram` (RAM64M8, written through a port), `bram` (`xpm_memory_sdpram`, 9-bit chunks). Out-of-context builds on xcu50, Vivado 2025.1, 3.333 ns target, single placement; notes and commands in [`strmatch/notes.md`](baselines/strmatch/notes.md).

**Table 4.14a: area, clock and exactness at 3.333 ns** ([`results/summary.csv`](baselines/strmatch/results/summary.csv); A/B: post-route funcsim against the golden model after loading or patching to signature set A, then B; negative control: mismatching cycles against the other set's golden, expected value in brackets)

| P | Variant | LUT | BRAM18 | WNS (ns) | MHz | Gbit/s | Mismatches A / B | Negative control |
|---|---|---|---|---|---|---|---|---|
| 8 | `const` | 22,144 | 0 | +0.315 | 331 | 21.2 | 0 / - | 2,453 (2,453) |
| 8 | `constbs` | 7,155 | 0 | +0.335 | 334 | 21.3 | 0 / - | 2,453 (2,453) |
| 8 | `tmpl` | 13,952 | 0 | +0.367 | 337 | 21.6 | 0 / 0 | 2,453 (2,453) |
| 8 | `lutram` | 15,668 | 0 | +0.167 | 316 | 20.2 | 0 / 0 | 2,453 (2,453) |
| 8 | `bram` | 1,669 | 240 | +0.292 | 329 | 21.0 | 0 / 0 | 2,453 (2,453) |
| 32 | `const` | 88,640 | 0 | +0.132 | 312 | 80.0 | 0 / - | 2,642 (2,642) |
| 32 | `constbs` | 22,742 | 0 | +0.475 | 350 | 89.6 | 0 / - | 2,642 (2,642) |
| 32 | `tmpl` | 55,872 | 0 | +0.099 | 309 | 79.2 | 0 / 0 | 2,642 (2,642) |
| 32 | `lutram` | 62,579 | 0 | -0.118 | 290 | 74.2 | 0 / 0 | 2,642 (2,642) |
| 32 | `bram` | 6,725 | 960 | +0.109 | 310 | 79.4 | 0 / 0 | 2,642 (2,642) |
| 64 | `const` | 177,280 | 0 | +0.039 | 304 | 155.4 | 0 / - | 2,387 (2,387) |
| 64 | `constbs` | 43,406 | 0 | +0.264 | 326 | 166.8 | 0 / - | 2,387 (2,387) |
| 64 | `tmpl` | 111,744 | 0 | +0.034 | 303 | 155.2 | 0 / 0 | 2,387 (2,387) |
| 64 | `lutram` | 125,107 | 0 | -0.245 | 279 | 143.1 | 0 / 0 | 2,387 (2,387) |
| 64 | `bram` | 13,449 | 1,920 | -0.173 | 285 | 146.0 | 0 / 0 | 2,387 (2,387) |

**Table 4.14b: highest clock at a 1.0 ns target** (build only, no simulation; period = max(target - WNS, target - WPWS); [`results_clk1/summary.csv`](baselines/strmatch/results_clk1/summary.csv))

| P | `const` | `constbs` | `tmpl` | `bram` |
|---|---|---|---|---|
| 8 | 1.584 ns (631 MHz) | 1.149 ns (870 MHz) | 1.398 ns (715 MHz) | 1.923 ns (520 MHz) |
| 32 | 2.625 ns (381 MHz) | 1.364 ns (733 MHz) | 1.899 ns (527 MHz) | 2.905 ns (344 MHz) |

The 1.0 ns `lutram` builds were stopped unfinished after 3.2 and 4.5 hours.

**Table 4.14c: update cost**

| Variant | One changed signature | All 64 signatures | Measured |
|---|---|---|---|
| `const`, `constbs` | new build | new build | synthesis to phys_opt 4.0 to 15.0 min (P = 8 to 64), no bitstream, a lower bound |
| `tmpl` | 22 x P LUT INITs (176 / 704 / 1,408) | 1,408 x P INITs | Vivado `set_property INIT` on all cells 3.4 s, 16.9 s, 24.0 s after opening the checkpoint (29 to 39 s); no bitstream map was learned for this template |
| `lutram` | at most 256 cycles (0.85 us at 300 MHz) | 12,928 cycles (43.1 us) | cycle counts, independent of P (writes broadcast to all positions) |
| `bram` | 30 word writes with equality tables and a shadow copy; 7,680 cycles for general tables | 7,680 cycles (25.6 us) | cycle counts, independent of P |

**Findings.**
- **Exact.** Every simulated build gave 0 mismatches against a table-based golden model that was itself checked against a brute-force window compare. The template was patched from its random contents to A and then to B with routes, cell locations, `LOCK_PINS` and WNS unchanged (`check_patch.txt`, all three P). Negative controls mismatch on exactly the cycles whose A and B outputs differ.
- **Clock.** The template meets 300 MHz at every P and reaches 715 MHz at P = 8 against 520 MHz for block RAM, whose BRAM18 minimum period (1.569 ns) caps it as in section 4.8. `lutram` misses 300 MHz from P = 32 and routed slowest (108 min at P = 32, 3.4 h at P = 64); `bram` misses it at P = 64 and then needs 71.4% of the device's block RAM.
- **Area.** The template needs one LUT6 per position, signature and chunk (1,744 LUTs per byte position with the AND tree, linear in P), 0.63 times the plain compiled-in compare (`const`) and 2.0 to 2.6 times a compiled-in bit-sliced matcher (`constbs`), in which Vivado shares chunk comparators across signatures with equal chunk values. `lutram` needs 1.12 times the template's LUTs.
- **Same map as for the networks.** The four mechanisms order themselves on this workload as on the LUT networks: compiled-in constants are smallest and need a build per change; the template keeps LUT speed and updates by rewriting INITs; LUTRAM updates in microseconds and loses clock at width; block RAM saves LUTs and loses clock and block RAM at width.

Caveats: single placements; out-of-context, no packet framing; random signatures with equality tables only (no wildcard sets built); the template update was timed in Vivado, and no bitstream was written or loaded for it; LUTRAM and block RAM update times are cycle counts; nothing ran on the card.

## 5. RQ1: cost of updatability

### 5.1 Width sweep and real KANELE tables (R0, post-synthesis, xcvu9p)

Single table, n = 8 data bits, post-synthesis LUT6 count, normal synthesis against the template ([`template/results/sweep_summary.txt`](template/results/sweep_summary.txt), [`sweep_raw.txt`](template/results/sweep_raw.txt)):

| k (address bits) | random: plain / template | smooth (tanh): plain / template |
|---|---|---|
| 4 to 5 | 4 / 8 (template 2x: one LUT6 per output bit where synthesis packs two outputs per LUT) | same |
| 6 | 8 / 8 | 7 / 8 (1.14x) |
| 8 | 40 / 32 | 24 / 32 (1.33x) |
| 10 | 144 / 136 | 77 / 136 (1.77x) |
| 12 | 584 / 544 | 191 / 544 (2.85x) |

Template cost doubles with each address bit (every entry is stored); synthesis cost does not for compressible (smooth) contents; for incompressible (random) contents the template matches or beats synthesis. Real KANELE tables (10 per width, template over plain LUT): OpenML L0 (k = 6) 1.13x (per table 1.00 to 1.40), OpenML L1 (k = 7) 1.06x (1.00 to 1.20), CERNBox L0 (k = 8) 1.33x (1.07 to 2.00). Whole models with random contents: OpenML template 1,299 to 1,314 CLB LUTs against 1,301 traditional; CERNBox template 6,767 LUTs + 2,708 F7 + 1,354 F8 against 8,097 LUTs traditional (template 16% smaller). Fmax: table 2.1. Evidence: [`template/results/step1_util.txt`](template/results/step1_util.txt), [`openml_dense.log`](template/results/openml_dense.log), [`cernbox_dense.log`](template/results/cernbox_dense.log).

### 5.2 Four families, simplified ports (R2, xcu50, out-of-context, 3.333 ns)

Models: KANELE OpenML and CERNBox (the pretrained shipped models, no retraining), six PolyLUT-style, six NeuraLUT-style and two DWN-style models, each built as a trained netlist (`case` ROM tables, free optimisation) and as a dense-random template patched to the trained contents (explicit `LUT6`, `-no_lc`, `LOCK_PINS`, `DONT_TOUCH`). Dataset: OpenML `hls4ml_lhc_jets_hlf` (id 42468, 664,000 train / 166,000 test, 16 features, 5 classes), with a 10% validation split of train for all choices; the test split was evaluated once per model at the end through the integer golden model. The models are minimal re-implementations: PolyLUT degree 2 (published 4 to 6), NeuraLUT sub-network of depth 2 (published 4), DWN with fixed random mapping (published: learnable). HGQ-LUT is out of scope (its tables come from heterogeneous per-weight quantised arithmetic).

**Table 5.1: primary results, dead neurons pruned from both netlists** ([`families/simplified/results_pr/summary.csv`](families/simplified/results_pr/summary.csv); per-model reports in [`results_pr/`](families/simplified/results_pr/))

| Model | Family | k | Test acc % | Trained LUT | Template LUT | Ratio | WNS trained ns | WNS template (patched) ns | Sim mismatches |
|---|---|---|---|---|---|---|---|---|---|
| kan_openml | KANELE | 6/7 | 75.95 | 1,205 | 1,282 | 1.064 | 1.79 | 1.042 | 0/15000 |
| kan_cernbox | KANELE | 8 | n/a | 4,960 | 6,597 | 1.330 | 0.906 | 1.686 | 0/10000 |
| poly_w6 | PolyLUT-style | 6 | 64.52 | 90 | 90 | 1.000 | 2.537 | 2.512 | 0/15000 |
| poly_w6b3 | PolyLUT-style | 6 | 66.84 | 85 | 86 | 1.012 | 2.649 | 2.47 | 0/15000 |
| poly_w8 | PolyLUT-style | 8 | 65.86 | 499 | 512 | 1.026 | 1.882 | 2.078 | 0/15000 |
| poly_w10 | PolyLUT-style | 10 | 66.60 | 2,457 | 2,754 | 1.121 | 1.177 | 1.449 | 0/15000 |
| poly_w12 | PolyLUT-style | 12 | 66.72 | 10,297 | 11,968 | 1.162 | 0.626 | 0.291 | 0/15000 |
| poly_w12b3 | PolyLUT-style | 12 | 72.64 | 9,802 | 12,376 | 1.263 | 0.79 | 0.593 | 0/15000 |
| neura_w6 | NeuraLUT-style | 6 | 65.57 | 89 | 90 | 1.011 | 2.607 | 2.512 | 0/15000 |
| neura_w6b3 | NeuraLUT-style | 6 | 67.74 | 85 | 86 | 1.012 | 2.674 | 2.47 | 0/15000 |
| neura_w8 | NeuraLUT-style | 8 | 66.28 | 488 | 512 | 1.049 | 1.856 | 2.079 | 0/15000 |
| neura_w10 | NeuraLUT-style | 10 | 66.85 | 2,435 | 2,754 | 1.131 | 1.324 | 1.449 | 0/15000 |
| neura_w12 | NeuraLUT-style | 12 | 66.93 | 9,795 | 11,968 | 1.222 | 0.769 | 0.291 | 0/15000 |
| neura_w12b3 | NeuraLUT-style | 12 | 72.90 | 9,503 | 12,376 | 1.302 | 0.501 | 0.593 | 0/15000 |
| dwn_sm | DWN-style | 6 | 71.81 | 218 | 222 | 1.018 | 1.989 | 2.019 | 0/15000 |
| dwn_md1 | DWN-style | 6 | 72.27 | 585 | 592 | 1.012 | 1.63 | 1.35 | 0/15000 |

Template over trained LUT by table input width k: 1.00 to 1.02 at k = 6 (DWN 1.01 to 1.02), 1.03 to 1.05 at k = 8, 1.12 to 1.13 at k = 10, 1.16 to 1.22 at k = 12 with 2-bit inputs and 1.26 to 1.30 with 3-bit inputs; KANELE 1.06 (OpenML) and 1.33 (CERNBox). The CERNBox model sits above the other k = 8 points (1.33 against 1.03 to 1.05) and equals R0's smooth-table value at k = 8; its wrapper, 128-bit I/O and two 8-bit layers differ, and the reason was not isolated. FF counts differ at k = 12 (for example `poly_w12`: 696 trained, 1,228 template), cause not analysed. Plots: [`cost_vs_width.png`](families/simplified/cost_vs_width.png), [`cost_vs_width_unpruned.png`](families/simplified/cost_vs_width_unpruned.png). Template synthesis time does not grow with k (46 to 48 s at k = 12 against 278 to 358 s for the trained behavioural ROMs); place takes 90 to 120 s for all designs, route 17 to 39 s. No BRAM or DSP in any design. Other evidence: [`results_pr/*/tr_util.rpt`](families/simplified/results_pr/poly_w12/tr_util.rpt), `pa_util.rpt`, `*_summary.txt`.

**Learned tables use all their address bits.** [`results/table_stats.csv`](families/simplified/results/table_stats.csv): 0% constant output bits; 100% full support for k >= 8, 92 to 99.8% for k = 6, mean support 5.8 to 6.0 of 6 bits (PolyLUT-, NeuraLUT- and DWN-style models only). Synthesis has no logic to drop, unlike in the smooth R0 tables, so the R0 smooth-table curve (1.14 / 1.33 / 1.77 / 2.85 for k = 6 / 8 / 10 / 12) lies above these points at k >= 10.

**Timing.** At the 3.333 ns target all designs meet timing with 0.29 to 2.7 ns slack; template minus trained WNS ranges from -0.75 to +0.78 ns with no consistent sign (placement noise; at a relaxed target this measures noise plus slack). Template WNS before and after the patch is equal in all 16 models (largest change 0.001 ns). At a 1.0 ns target (4 models, [`results_clk1/`](families/simplified/results_clk1/summary.csv)) the difference is -0.07 to +0.05 ns:

| Model | k | Trained LUT | Template LUT | Ratio | WNS trained | WNS template | dWNS |
|---|---|---|---|---|---|---|---|
| dwn_md1 | 6 | 630 | 634 | 1.006 | 0.028 | 0.008 | -0.020 |
| neura_w10 | 10 | 2,454 | 2,754 | 1.122 | -0.255 | -0.207 | +0.048 |
| poly_w12 | 12 | 10,499 | 11,968 | 1.140 | -0.589 | -0.551 | +0.038 |
| poly_w6 | 6 | 90 | 90 | 1.000 | 0.343 | 0.276 | -0.067 |

No timing penalty is measurable at the resolution of one placement per design; differences below about 0.1 to 0.3 ns are not significant. KANELE was not rerun at 1.0 ns on the U50; R0 on xcvu9p gave -0.012 ns (OpenML) and -0.069 ns (CERNBox) for the template.

### 5.3 Dead neurons must be pruned by the generator

Connectivity is fixed at template time, so neurons that cannot reach an output are known then; synthesis deletes them from the trained netlist while `DONT_TOUCH` cells keep them in the template. `ir.prune` removes them from both netlists, and `mk_model.py` asserts that the pruned golden equals the unpruned golden on all vectors. Unpruned supplement ([`families/simplified/results/summary.csv`](families/simplified/results/summary.csv)):

| Model | Ratio pruned (primary) | Trained LUT unpruned | Template LUT unpruned | Ratio unpruned | Neurons kept / total |
|---|---|---|---|---|---|
| poly_w6 | 1.000 | 90 | 212 | 2.356 | 40 / 101 |
| poly_w6b3 | 1.012 | 85 | 308 | 3.624 | 27 / 101 |
| poly_w8 | 1.026 | 500 | 848 | 1.696 | 59 / 101 |
| poly_w10 | 1.121 | 2,457 | 3,568 | 1.452 | 76 / 101 |
| poly_w12 | 1.162 | 10,298 | 14,312 | 1.390 | 83 / 101 |
| poly_w12b3 | 1.263 | 9,803 | 20,592 | 2.101 | 59 / 101 |
| neura_w12b3 | 1.302 | 9,501 | 20,592 | 2.167 | 59 / 101 |
| dwn_sm, dwn_md1 | 1.018, 1.012 | 218, 585 | 222, 592 | 1.018, 1.012 | all kept |

The unpruned range over PolyLUT/NeuraLUT models is 1.39 to 3.62. The 1.00 to 1.30 ratios of the primary table are what remains once reachability is handled; other content-dependent savings of the trained design are not available to a template. The table statistics exposed this after the first full run (all bits full support yet a trained LUT count below the table-bit count), and all 16 models were rerun.

### 5.4 Faithful ports (R3, same flow) and the trained large model L

Faithful ports were written from the official repositories (PolyLUT `22fdfb8`, NeuraLUT v1.0.0 `610c8a2`, DWN `9f887a0`, brevitas `67be9b5`, read only; nothing imported or executed from the clones): quantisers re-implemented from the brevitas source, PolyLUT degree-6 neurons, NeuraLUT F to N to N to N to 1 neurons with two skip linears, official optimiser and schedule (AdamW betas 0.5/0.999, cosine warm restarts T0 = 100 epochs, batch 1024, 1,000 epochs), DWN distributive thermometer, learnable mapping and the extended-finite-difference kernel as a batched torch port. Differences from the official code: no brevitas (quantisers not compared numerically against brevitas), checkpoint selection on a held-out 10% validation split (the official script keeps the best test-accuracy epoch), a fast PolyLUT forward path that equals the literal port (forward exactly, gradients to 1e-14 relative; [`selftest.py`](families/faithful/selftest.py)), float32 training, DWN trained on the R2 split because no official JSC loader exists (32-epoch schedule), a different random draw order than the official seeds. Skipped by the width rule: PolyLUT JSC-XL and NeuraLUT JSC-5L (first layer 14 input bits); DWN lg and the paper's JSC-M were not run.

**Table 5.2: accuracy of the integer golden model against published numbers** ([`families/faithful/results/train/*.json`](families/faithful/results/train/), key `test_acc_int`; the test split was read once per model after the checkpoint was fixed by validation)

| Model | Data | Best epoch | Val % | Test % | Published % | Gap |
|---|---|---|---|---|---|---|
| polylut_mlite_cernbox | official split | 304 | 72.36 | **72.08** | 72 | +0.08 |
| neuralut_2l_cernbox | official split | 527 | 72.26 | **71.90** | 72 | -0.10 |
| polylut_mlite_r2 | R2 split | 620 | 74.21 | 73.59 | 72 | +1.59 |
| neuralut_2l_r2 | R2 split | 738 | 73.73 | 73.53 | 72 | +1.53 |
| dwn_sm10_r2 | R2 split | 21 | 71.69 | 71.39 | 71.1 | +0.29 |
| dwn_sm50_r2 | R2 split | 10 | 74.38 | 74.01 | 74.0 | +0.01 |
| dwn_md360_r2 | R2 split | 31 | 75.99 | 75.68 | 75.6 | +0.08 |
| polylut_L (no published row) | R2 split | 776 | 74.61 | 74.22 | n/a | n/a |

Every model on the official split or with a published DWN row is within 0.3 points of the published number (PolyLUT arXiv 2309.02334 Table IV, NeuraLUT arXiv 2403.00849 Table III, DWN arXiv 2410.11112 Table 2). The R2 split gives 1.5 to 1.6 points more than the official split for PolyLUT and NeuraLUT (cause not isolated). Float and integer golden agree on 100% of validation predictions in all models. Data: the official split (710,500 / 78,944 / 197,362) from the CERNBox file (md5 `3b91f16a1949cb6cf855442867cc26a1`, 986,806 rows; the download was truncated twice and completed by range requests); the R2 split is 597,600 / 66,400 / 166,000. The DWN md best epoch is the last (31), so it may be under-trained. Compute: 31,740 s summed training time (processes overlapped on one GPU).

**Accuracy of the R2 simplified models, correction.** The R2 simplified models are **below published numbers** except where noted. KANELE OpenML 75.95% (published 76.0%; the port of the input quantiser without brevitas gives 126,075 of 166,000 correct, 20 fewer than the checkpoint's recorded value, and the KANELE script evaluates on the test split, so this is not a clean held-out number); 3-bit-input PolyLUT/NeuraLUT-style models 72.64 and 72.90% (published 72% class, in range, though the NeuraLUT-style architecture differs); the 2-bit-input models 64.5 to 66.9% (PolyLUT/NeuraLUT published 72 to 75%, gap -5 to -8 points) are width points built to measure the cost curve, not claimed as competitive; DWN-style 71.81 and 72.27% against published 74.0 and 75.6% (gap -2 to -3 points; likely causes, not tested: no learnable mapping, 40 epochs, one seed, quantile thermometer). The R3 faithful ports match the published numbers (Table 5.2), so the cost numbers of Table 5.3 apply to models of published quality, which the simplified 2-bit models do not.

**Table 5.3: cost of updatability, faithful models** ([`families/faithful/results/summary.csv`](families/faithful/results/summary.csv))

| Model | k | Pruned neurons kept | Trained LUT | Template LUT | Ratio | WNS trained / template (ns) | dWNS | Sim mismatches | Negative control |
|---|---|---|---|---|---|---|---|---|---|
| polylut_mlite_cernbox | 12 | 66 of 101 | 10,334 | 13,464 | 1.303 | 0.604 / 0.634 | +0.030 | 0/15000 | 14999/15000 |
| neuralut_2l_cernbox | 12 | 19 of 37 | 3,650 | 5,168 | 1.416 | 1.196 / 0.653 | -0.543 | 0/15000 | 15000/15000 |
| polylut_mlite_r2 | 12 | 66 of 101 | 10,533 | 13,464 | 1.278 | 0.657 / 0.634 | -0.023 | 0/15000 | 14999/15000 |
| neuralut_2l_r2 | 12 | 19 of 37 | 3,693 | 5,168 | 1.399 | 1.189 / 0.653 | -0.536 | 0/15000 | 15000/15000 |
| dwn_sm10_r2 | 6 | 10 of 10 | 19 | 19 | 1.000 | 2.774 / 2.775 | +0.001 | 0/15000 | 14895/15000 |
| dwn_sm50_r2 | 6 | 50 of 50 | 90 | 94 | 1.044 | 2.187 / 2.283 | +0.096 | 0/15000 | 14998/15000 |
| dwn_md360_r2 | 6 | 360 of 360 | 870 | 852 | 0.979 | 1.025 / 1.022 | -0.003 | 0/15000 | 15000/15000 |
| **polylut_L** | 12 | 236 of 453 | 37,488 | 48,484 | 1.293 | 0.496 / 0.188 | -0.308 | 0/15000 | 15000/15000 |

The faithful PolyLUT ratio at k = 12 (1.28 to 1.30) matches R2's `poly_w12b3` (1.263), and L (1.293, 45,632 table LUT6) shows that the ratio does not grow with a 4x larger network of the same table width. NeuraLUT JSC-2L has the highest ratio (1.40 to 1.42, against R2's `neura_w12b3` 1.302); its trained tables are smaller than PolyLUT's (3,650 trained LUT for 19 neurons against 10,334 for 66), which synthesis shrinks more (not examined further). Its dWNS of -0.54 ns is the largest negative difference; the sign varies across models and the run-to-run spread of one design was not measured, so it is not claimed as a timing penalty. DWN at k = 6 costs between -2% and +4% in LUTs, as in R2; `dwn_md360` uses 870 trained LUT against 720 quoted by the DWN paper (different flow: input register bank of 3,200 bits, popcount adders; gap not analysed). L resources: trained F7/F8 11,958/4,993 and FF 2,283; template 24,242/12,121 and FF 4,511; synthesis 399 s (trained) against 134 s (template). The R2-split and official-split models of one architecture share an identical template (same wiring). Plot with R2 points in grey: [`cost_vs_width.png`](families/faithful/cost_vs_width.png). Trained L delivered as [`L_trained.npz`](families/faithful/L/L_trained.npz) (IR, unpruned) with [`L_trained.json`](families/faithful/L/L_trained.json); its wiring hash equals that of `bitpatch/L/arch.json`.

### 5.5 Cost summary across families

| Table width and family | Template / trained LUT | Source |
|---|---|---|
| k = 6, learned tables (PolyLUT-, NeuraLUT-, DWN-style) | 1.00 to 1.02 (DWN 0.98 to 1.04 faithful) | Tables 5.1, 5.3 |
| k = 8 | 1.03 to 1.05 (KANELE CERNBox 1.33) | Table 5.1 |
| k = 10 | 1.12 to 1.13 | Table 5.1 |
| k = 12, 2-bit inputs | 1.16 to 1.22 | Table 5.1 |
| k = 12, 3-bit inputs (simplified) | 1.26 to 1.30 | Table 5.1 |
| k = 12, faithful PolyLUT / NeuraLUT | 1.28 to 1.30 / 1.40 to 1.42 | Table 5.3 |
| L (k = 12, 45,632 table LUT6, faithful PolyLUT) | 1.293 | Table 5.3 |
| smooth tables (R0 post-synthesis, upper bound) | 1.14 / 1.33 / 1.77 / 2.85 at k = 6 / 8 / 10 / 12 | section 5.1 |
| runtime-writable, RAM64M8 (relative to template) | 1.21 to 1.33 | Table 4.9 |
| runtime-writable, CFGLUT5 (relative to template) | about 2.0 | Table 4.9 |

Rule that follows from sections 4.8, 4.11, 4.2 and this section: the INIT-patched template costs 0 to 42% in LUTs on learned tables of up to 12 address bits, no measurable Fmax and keeps the design at 300 MHz even for L, at the price of an update time of seconds (bitstream path) or the 3 to 4 s xclbin load; a runtime-writable LUT design updates in microseconds to a millisecond with no reload, at 1.21 to 1.33x (RAM64M8) or about 2x (CFGLUT5) the template's LUTs, with about 2.3x less table capacity per device (22.6 against 52.5 Mbit for RAM64M8), and for the largest model built here it did not meet 300 MHz while the template did. The choice between them depends on the required update interval and model size; no application requirement is assumed in this report.

## 6. RQ3: does updating help on drifting data? Network traffic

A retraining test of the same kind as in section 6.1 was run on two years (731 days) of Binance 1-second data for BTC, ETH and SOL: fine-tuning the tables at intervals from 5 minutes to 1 day raised the Matthews correlation coefficient (MCC) on BTC by +0.0073 at hourly updates (the primary comparison, fixed on validation data) and by at most +0.0103 (6 h), gave no gain on SOL, and intervals below 6 hours gave no further gain.

### 6.1 Network traffic: CESNET-QUIC22 and CESNET-TLS-Year22

Code and results are in [`drift/cesnet/`](drift/cesnet/): [`results_quic22/`](drift/cesnet/results_quic22/) and [`logs_quic22/`](drift/cesnet/logs_quic22/) for CESNET-QUIC22, [`results_tls/`](drift/cesnet/results_tls/) and [`logs_tls/`](drift/cesnet/logs_tls/) for CESNET-TLS-Year22. The check asks three questions of a traffic classifier: is a LUT network accurate enough to be useful, does a frozen model lose accuracy over time, and does a model trained on recent data recover it.

| Question | CESNET-QUIC22 (three weeks) | CESNET-TLS-Year22 (twelve months) |
|---|---|---|
| Is a LUT network useful? | Yes: balanced accuracy 0.706 (`poly_s`) against 0.787 for a float MLP; 0.750 (`poly_L`) against 0.779 | Yes: 0.815 against 0.904; 0.933 against 0.949 |
| Does a frozen model decay? | No update need: one step between 1 and 8 November, flat afterwards | Yes: the January `poly_s` model loses 0.251 [0.244, 0.258] by December, `poly_L` 0.104 [0.097, 0.110] |
| Does retraining recover? | No consistent effect (-0.007 and +0.011) | Yes: the November model beats the January model on December by 0.241 [0.238, 0.245] (`poly_s`) and 0.111 [0.108, 0.115] (`poly_L`) |

**Data.** Two public datasets of flow records with packet sequences from ISP backbone lines of CESNET, labelled with the web service (CC BY 4.0). CESNET-QUIC22 (Luxemburk et al., Data in Brief 2023; `luxemburk2023` in [`related/refs.bib`](related/refs.bib)) comes from the CESNET2 network; Zenodo record 7963302 (version 2 of DOI 10.5281/zenodo.7409923) was read for the four Tuesdays 1, 8, 15 and 22 November 2022. CESNET-TLS-Year22 (Hynek et al., Scientific Data 2024; `hynek2024`) comes from the CESNET3 network (as stated in its paper); Zenodo record 10608607 was read for the second Tuesday of each month of 2022, except December, where 13 December is empty in the archive and 6 December was used (12 days). [`fetch.py`](drift/cesnet/fetch.py) ran as a Slurm job on a cluster node and streamed one day's flow file out of the remote zip by HTTP range requests (the 21 GB and 30 GB archives were not downloaded). Each row was kept with probability 400,000 over the day's saved flows, with a generator seeded by the day, which left 398,828 to 401,032 flows per day ([`logs_quic22/prep.log`](drift/cesnet/logs_quic22/prep.log), [`logs_tls/prep.log`](drift/cesnet/logs_tls/prep.log)). The rows seen equalled the total in the dataset's statistics file on every day (per-day `meta.json` files, kept with the raw data outside the repository). IP addresses, ports, ASN, SNI, user agent and JA3 fields were dropped while reading and never stored.

**Features and classes** ([`prep.py`](drift/cesnet/prep.py)). Variant `early10`: signed payload size and log1p inter-packet time of the first 10 packets (20 features), classes the 10 most frequent services of the first day. Variant `Lcompat`: the same two values for the first 8 packets (16 features) and the 5 most frequent services, which is the interface of the large template L (16 inputs of 3 bits, 5 outputs). The task is closed world: flows of other services and the background label are dropped. Features are standardised with the mean and standard deviation of the first day's training split on every day; each day is split 80/10/10 (train, validation, test) before the closed-world drop. Flows shorter than the window are zero padded: 1.3 to 2.2% of the `early10` flows of CESNET-QUIC22 and 27 to 35% of those of CESNET-TLS-Year22 ([`class_shares.csv`](drift/cesnet/results_tls/class_shares.csv), column `frac_padded`). Classes of CESNET-TLS-Year22: google-ads, appnexus, google-www, facebook-graph, snapchat (both variants), plus office365, microsoft-update, rubiconproject, teams and outlook (`early10` only). Classes of CESNET-QUIC22: instagram, facebook-media, facebook-graph, facebook-web, google-services (both), plus youtube, google-www, google-play, discord and google-gstatic.

**Models** ([`train.py`](drift/cesnet/train.py)). `poly_s` uses the PolyLUT JSC-M Lite recipe of section 5.4 (hidden 64/32, 3-bit activations, fan-in 4, degree 6) on `early10`: 14,592 table LUT6 after pruning to 45/21/10 neurons ([`luts.csv`](drift/cesnet/results_tls/luts.csv)). `poly_L` is `polylut_L` (hidden 256/128/64, wiring seed 11) on `Lcompat`: 45,632 table LUT6, pruned to 156/57/18/5 neurons. `train.py` asserts that the wiring hash of every `poly_L` model equals that of [`bitpatch/L/arch.json`](bitpatch/L/arch.json), and the check passed for all 16 `poly_L` models (4 + 12), so their tables fit the routed L template and could be written by `bitpatch.py` without a new build. No traffic model was run on the card; difference bitstreams of the traffic models were written for section 6.2, and `bitpatch.py` refuses them as full bitstreams (section 6.2, caveats). A float ReLU MLP (256/128) on both variants serves as an accuracy reference. Recipe: AdamW (lr 1e-3, betas 0.5/0.999), cosine warm restarts with T0 = 10 epochs, batch 1024, 100 epochs (the official recipe runs 1,000), seed 1697, checkpoint at the best validation accuracy. One model per variant, model type and day: 16 trainings for CESNET-QUIC22 and 48 for CESNET-TLS-Year22. LUT models are scored through the integer golden model; float and integer predictions agree on 100% of the validation flows in all 32 LUT-model runs.

**Metric and decision rule** ([`evaluate.py`](drift/cesnet/evaluate.py); the rule was fixed before any full result was seen). The score is balanced accuracy (mean per-class recall). Both datasets store a per-service sample of the traffic (the CESNET-QUIC22 statistics list seen and saved flows per service; the CESNET-TLS-Year22 paper describes per-service sampling ratios), so class shares differ between days by construction, and plain accuracy would mix that sampling into the drift; in CESNET-TLS-Year22 `early10`, google-ads makes up 12 to 24% of a day. Plain accuracy is in [`acc_matrix.csv`](drift/cesnet/results_tls/acc_matrix.csv) alongside. A model trained on day i is scored on its own 10% test split (j = i) and on the whole of every later day j. Confidence intervals come from 1,000 bootstrap resamples within each class (paired when two models are scored on the same flows, unpaired otherwise). Criteria: **useful** if the LUT model's same-day score is at least the float MLP's minus 0.10 and at least chance plus 0.20; **drifts** if the first-day model loses at least 0.02 between its test split and the last day with a CI excluding 0; **recovers** if, on the last day, the model of the previous sampled day beats the first-day model by at least 0.01 with a CI excluding 0.

**Table 6.1: decision, balanced accuracy** ([`logs_quic22/evaluate.log`](drift/cesnet/logs_quic22/evaluate.log), [`logs_tls/evaluate.log`](drift/cesnet/logs_tls/evaluate.log), [`results_tls/bootstrap.csv`](drift/cesnet/results_tls/bootstrap.csv))

| Dataset, variant, LUT model | LUT, first day | Float MLP, first day | Loss of the first-day model by the last day [95% CI] | Previous-day model minus first-day model on the last day [95% CI] | Criteria met |
|---|---|---|---|---|---|
| QUIC22, `early10`, `poly_s` | 0.706 | 0.787 | 0.022 [0.015, 0.029] | -0.007 [-0.009, -0.005] | useful, drifts; does not recover |
| QUIC22, `Lcompat`, `poly_L` | 0.750 | 0.779 | 0.010 [0.003, 0.018] | +0.011 [+0.008, +0.013] | useful; no drift |
| TLS-Year22, `early10`, `poly_s` | 0.815 | 0.904 | 0.251 [0.244, 0.258] | +0.241 [+0.238, +0.245] | all three |
| TLS-Year22, `Lcompat`, `poly_L` | 0.933 | 0.949 | 0.104 [0.097, 0.110] | +0.111 [+0.108, +0.115] | all three |

First, previous and last days: 1, 15 and 22 November 2022 (QUIC22); 11 January, 8 November and 6 December 2022 (TLS-Year22). Chance is 0.10 (`early10`) and 0.20 (`Lcompat`).

**CESNET-QUIC22.** The `poly_s` drift criterion is met narrowly (0.022 against the 0.02 threshold), but the loss is one step: the 1 November model scores 0.706 on its own test split and 0.684 on each of the three later days, and models trained on the later days score 0.676 to 0.690 on their own day, so the later days are harder for every model rather than moving away from the first. Retraining differences have both signs (-0.013 to +0.011 over the four comparisons in [`results_quic22/bootstrap.csv`](drift/cesnet/results_quic22/bootstrap.csv)). Three weeks of this data give no update need.

**CESNET-TLS-Year22: drift matrix.** Table 6.2 shows selected cells; the full matrix (all train and test months, both variants, both model types, plain and balanced accuracy) is in [`results_tls/acc_matrix.csv`](drift/cesnet/results_tls/acc_matrix.csv).

**Table 6.2: balanced accuracy by training month (rows) and test month (columns), CESNET-TLS-Year22** (own month = the model's held-out test split; "-" = test month not after the training month)

| Model, training month | Own month | Mar | Apr | Sep | Oct | Dec |
|---|---|---|---|---|---|---|
| `poly_s`, Jan | 0.815 | 0.803 | 0.600 | 0.627 | 0.579 | 0.564 |
| `poly_s`, Mar | 0.842 | - | 0.564 | 0.579 | 0.544 | 0.537 |
| `poly_s`, Apr | 0.810 | - | - | 0.735 | 0.706 | 0.666 |
| `poly_s`, Sep | 0.865 | - | - | - | 0.801 | 0.755 |
| `poly_s`, Nov | 0.870 | - | - | - | - | 0.805 |
| float MLP (`early10`), Jan | 0.904 | 0.897 | 0.642 | 0.684 | 0.663 | 0.642 |
| `poly_L`, Jan | 0.933 | 0.905 | 0.821 | 0.850 | 0.821 | 0.829 |
| `poly_L`, Nov | 0.955 | - | - | - | - | 0.940 |

Reading:

- **A step between March and April.** Every model trained in January to March falls by 0.20 to 0.30 from March to April (`poly_s`). The float MLP falls in the same way (January model 0.897 on March, 0.642 on April), so the change lies in the data and affects LUT and float models alike. The step is concentrated in three Microsoft services: the January `poly_s` model's recall on teams, office365 and outlook goes from 0.62, 0.67 and 0.65 on its own test split to 0.04, 0.16 and 0.40 in April, and stays low for the rest of the year ([`results_tls/per_class.csv`](drift/cesnet/results_tls/per_class.csv)). `Lcompat` has none of these classes, which is consistent with its smaller April step (`poly_L` January model 0.905 to 0.821). The cause of the April change was not established; the per-class data locate the change but do not explain it.
- **A smaller step between September and October** (for example the April model 0.735 to 0.706, the September model 0.865 to 0.801).
- **Gradual decay.** Models trained from April to November lose 0.065 to 0.189 between their own test split and December (`poly_s`; float MLP 0.057 to 0.152).
- **Retraining recovers.** Models trained in later months score 0.810 to 0.870 on their own month (`poly_s`, February to December). From May on, the model of the previous sampled month beats the January model on the next month by 0.166 to 0.242 (`poly_s`); in April the March model scores 0.036 below the January model, as both predate the step. For `poly_L` the previous-month model beats the January model by 0.006 to 0.111 in every month except September, where the August model scores 0.044 lower.
- **Class shares move** between months (google-ads 12 to 24% of the `early10` flows; [`results_tls/class_shares.csv`](drift/cesnet/results_tls/class_shares.csv)), which balanced accuracy removes from the scores.

**Caveats.** One seed per training, and the bootstrap intervals cover flow sampling only, not training variation. 100 of the official 1,000 epochs; the best validation epoch is in the last five epochs for 46 of the 64 models (range 35 to 99), so the models may be under-trained. One day per month, about 400,000 flows per day before the closed-world drop. Closed world with the classes of the first day; labels are the datasets' own. The decision thresholds are arbitrary, though fixed in advance. The cause of the April step is unknown.

**Interpretation.** A traffic classifier deployed on this data needs new models over a year, and LUT networks reach 0.016 (`poly_L`) to 0.089 (`poly_s`) below a float MLP on it. The drift is visible at monthly sampling; the data do not show that an update must reach the device within seconds rather than through an overnight rebuild, and no application requirement for update time follows from it.

### 6.2 Partial updates after drift

Code, data and figure are in [`drift/partial/`](drift/partial/) ([`notes.md`](drift/partial/notes.md) holds the commands). The question: after the drift of section 6.1, does fine-tuning only some of the network's tables recover the accuracy, and does such an update change less of the bitstream than a full model change?

**Setup.** Start: the January `poly_L` model of CESNET-TLS-Year22, which scores 0.8247 balanced accuracy on the December test split (5,071 flows); the December model trained from scratch scores 0.9311. The January model was fine-tuned on the December training split for 30 epochs (AdamW, checkpoint at the best validation accuracy), with only a chosen set of the 236 live neurons trainable: their polynomial weights, bias and BatchNorm affine parameters. Everything else was frozen, including the per-layer quantiser scales and the BatchNorm statistics, because a change in a shared scale would change the tables of unchosen neurons too. [`finetune.py`](drift/partial/finetune.py) asserts after export that every LUT cell whose INIT differs from the January patch file belongs to a chosen neuron; the assertion passed for every model. Fractions: 1, 2, 5, 10, 20, 35, 50, 75 and 100% of the neurons. Selection rules: random; layer-wise (output layer first); gradient importance (norm of the gradient of the December training loss with respect to the neuron's parameters, computed once on the January model); frame-aware (greedy: importance divided by one plus the number of configuration frames the neuron adds to those already touched, frames taken from the L map). Three seeds (1697 to 1699; batch order and the random orders change). Accuracy is that of the integer golden model.

**Update size.** Measured as an update from the January model already on the device: LUT cells whose INIT changes, configuration frames that differ, and the size of a real difference bitstream holding exactly those frames ([`update_size.py`](drift/partial/update_size.py), built with the functions of `bitdiff.py` and the address anchors of the other two maps; every one of the 114 non-empty diffs was decoded back and matched frame count, frame contents, CRC words and header). Frame counts here are frame writes (3,504 for every L table frame); the heat maps count distinct addresses (3,372).

**Table 6.3: partial updates, mean of three seeds** ([`results_mean.csv`](drift/partial/results_mean.csv); every run in [`results.csv`](drift/partial/results.csv); recovered = (accuracy - 0.8247) / (0.9311 - 0.8247))

| Selection rule | Neurons retrained | LUT cells changed | Frames changed (of 3,504) | Difference file | Balanced accuracy | Recovered |
|---|---|---|---|---|---|---|
| none (January model) | 0% | 0 | 0 | 656 KB (fixed part) | 0.825 | 0.00 |
| frame-aware | 10% | 4,406 | 660 | 923 KB | 0.873 | 0.45 |
| frame-aware | 20% | 8,194 | 972 | 1,050 KB | 0.901 | 0.72 |
| frame-aware | 35% | 14,312 | 1,532 | 1,278 KB | 0.924 | 0.93 |
| frame-aware | 50% | 20,085 | 2,055 | 1,489 KB | 0.929 | 0.98 |
| gradient importance | 5% | 2,333 | 1,116 | 1,112 KB | 0.869 | 0.42 |
| gradient importance | 10% | 4,558 | 1,782 | 1,379 KB | 0.892 | 0.63 |
| gradient importance | 20% | 8,458 | 2,550 | 1,695 KB | 0.914 | 0.84 |
| gradient importance | 50% | 20,538 | 3,235 | 1,969 KB | 0.932 | 1.01 |
| layer-wise | 20% | 8,629 | 2,550 | 1,693 KB | 0.900 | 0.71 |
| random | 20% | 8,234 | 2,854 | 1,817 KB | 0.886 | 0.57 |
| random | 50% | 20,215 | 3,397 | 2,034 KB | 0.920 | 0.89 |
| all parameters fine-tuned | 100% | 40,224 | 3,502 | 2,075 KB | 0.934 | 1.03 |
| December model from scratch | 100% | 43,376 | 3,493 | 2,071 KB | 0.931 | 1.00 |

Figure: [`partial_update.png`](drift/partial/partial_update.png) (accuracy against neurons retrained; frames against neurons retrained; accuracy against difference-file size).

Reading:

- **A part of the network recovers most of the accuracy.** Retraining 20% of the neurons recovers 57% (random) to 84% (gradient importance) of the lost balanced accuracy; 50% recovers 89 to 101% with every rule. Gradient importance is the best ranking for accuracy from 2 to 20%; random is the worst. At 1% (two neurons) no rule is above the noise.
- **Cells scale with neurons, frames do not.** About 170 to 190 cells change per retrained neuron, but the 64 INIT bits of one LUT lie in several frames and one neuron's cells are spread over the die, so 5% of the neurons chosen by importance, layer or at random already touch 31 to 37% of the frames, and 20% touch 73 to 82%.
- **Frame-aware selection is the only rule that shrinks the update.** At 20% of the neurons it changes 972 frames (28% of a full update) against 2,550 for importance, at 0.901 against 0.914 balanced accuracy. At equal accuracy it gives the smallest difference file up to about 0.93 (third panel). The heat maps show the reason: with the same number of flipped bits (about 158,000, seed 1697), the frame-aware 20% update touches 924 distinct frames in 60 columns and two rows ([`partial_frame_0.20.png`](bitpatch/heatmap/partial_frame_0.20.png)), the importance 20% update 2,449 frames in 94 columns ([`partial_importance_0.20.png`](bitpatch/heatmap/partial_importance_0.20.png)), and the from-scratch December model 3,361 frames ([`partial_scratch.png`](bitpatch/heatmap/partial_scratch.png)).
- **The difference file has a fixed part.** About 656 KB of every difference file (header, command skeleton and the padding blocks taken from Vivado's own difference stream) does not shrink with the update; it is 32% of the full 2.07 MB file. The variable part of the frame-aware 50% update is 833 KB against 1,415 KB for the from-scratch model.

**Caveats.** One start model (January), one target day (December), one architecture; three seeds; the bootstrap interval of one accuracy is about ±0.008, so differences below 0.01 at one fraction are within the seed spread. Fine-tuning all neurons from the January start ends above the from-scratch model (0.937 to 0.941 restricted), because it gets 30 more epochs from a good start; recovery above 1.0 is therefore not a gain from adaptation alone. The full-bitstream writer `bitpatch.py` refuses the January, December and partial traffic models (`FAR of rank 34967 unknown` and `patched frame may change class in section 1`, the layout gap behind the L V3 refusal of section 4.4), so the difference files were built from the template with the `bitdiff.py` functions; they were checked by decoding, but none was compared with a Vivado write or loaded on the card.

## 7. Related work

All entries were looked up by fetching the page named in [`related/refs_checked.csv`](related/refs_checked.csv) (arXiv abstract page, Crossref record of the DOI, publisher or AMD documentation page, or the official repository) on 2026-11-01; [`related/refs.bib`](related/refs.bib) holds the same entries. The two CESNET dataset papers of section 6.1 were added on 2026-11-13 after checking title, authors, venue, year and DOI on their PubMed Central pages. Of the 32 entries checked on 2026-11-01, 30 have a fetched primary or record page and 2 (`xapp290`, `goren2013`) only a record (title, authors, venue). Statements about other works rest on the fetched abstract, README or text.

**LUT-based neural networks.** LogicNets (neuron = truth table, under 15 ns on two tasks), PolyLUT (polynomial neurons), PolyLUT-Add (sums of sub-neurons, 2.0 to 13.9x fewer LUTs reported), NeuraLUT (a sub-network per LUT), DWN (weightless networks, extended finite difference), KANELE (spline edge per table, FPGA 2026), TreeLUT (gradient-boosted trees), HGQ-LUT (LUT-aware training layers, over 100x faster training), AmigoLUT (ensembles of small LUT networks), LUTNet (native LUTs for binarised networks). In all of these the tables are baked into the netlist, so a new model means a new build. Four families were tested here with the template flow (KANELE, PolyLUT-style, NeuraLUT-style, DWN); TreeLUT and AmigoLUT were not evaluated; HGQ-LUT concerns training speed, the step before the one studied here.

**Bitstream manipulation.** JBits (1999, LUT edits through an API on XC4000/Virtex), bitman (DATE 2017, Virtex-6 to UltraScale+), byteman (FPT 2022), BIL (FPL 2012, bitstream to XDL), RapidWright (FCCM 2018, checkpoint level), Project X-Ray (7-series), prjuray (UltraScale(+) and Zynq UltraScale+ parts, no xcu50), IceStorm and Trellis (Lattice). byteman and bitman were compared with `bitpatch.py` in section 4.7 (bitman only statically); RapidWright's `updateUserStateBits` does not write LUT contents (section 4.3).

**Partial reconfiguration.** UG909 (DFX), XAPP290 (difference-based partial reconfiguration; only title, version and date retrievable), Goren 2013 (record only), Papadimitriou 2011 (survey and cost model from ICAP experiments: reconfiguration time cannot be ignored even for small bitstreams), Vipin 2018 (survey). The 3.5 s load times here are those of a gated xclbin flow through XRT, not an ICAP measurement, and are not comparable with that model.

**Runtime-writable LUTs.** UG974 (CFGLUT5: 5-input LUT loaded serially, chainable), AM005 (LUTRAM, Versal manual used for the concept), Swierczynski 2015 (AES S-box obfuscation with CFGLUT5), Roy 2015, DyRecMul (TRETS 2024, approximate multiplier from dynamically reconfigurable LUTs). Not found: any paper using LUTRAM or CFGLUT5 to update the tables of a LUT-based neural network (DyRecMul is the nearest verified work, for multipliers).

**Updating models in deployment.** Hoang et al. (ICML 2026, on-device fixed-point online training of KANs with sparse spline updates) learn on the device, whereas here training is off-device; hls4ml (JINST 2018) and the CMS L1 anomaly-detection autoencoder (ICHEP 2024) show deployed low-latency networks whose update path is a rebuild; the sources say nothing on update practice and none is claimed.

**Not found or not supported.** No Level-1 trigger source describing how network firmware is updated; no continual or online learning on FPGAs with LUT-network table updates other than the on-device KAN work; the content of XAPP290; Dyer, Plessl, Platzner (FPL 2002) and a CFGLUT5 FIR-filter snippet were not fetched and not cited; NeuraLUT-Assemble, HGQ (2405.00645), LUTMUL (2411.11852) and the survey 2506.07367 were seen in search results only; dl.acm.org returned HTTP 403 for AmigoLUT (Crossref and the GitHub README were used); dblp was blocked by a bot check. KANELE names hot-swapping edge tables as future work. The prior art closest in mechanism is dynamic circuit specialisation with tunable LUTs (Ghent group; reconfiguration time named as its main limitation) and Vivado's ECO flow; no work was found that applies it to LUT neural networks. These last statements come from the earlier literature survey and the proposal's gap check (searches of arXiv and the web), which are not stored as files in this repository.

## 8. Limitations and future work

**Future work:**

| Item | State |
|---|---|
| RQ2 (template-aware training) | Not studied. The literature survey noted that "constrain training to fit a smaller template" largely means narrow tables, which several published families already use; a distinct angle (cost of capping width at a fixed LUT budget, a regulariser choosing wide or narrow tables, training compatible with a frozen template over many rounds) remains for future work. |
| Update-time requirement | No application was identified that needs an update within seconds. RQ3 finds drift over months on ISP traffic (section 6.1), which sets no required update time. |

**Further open technical points:** the cause of the FFFF rule (section 4.6); whether the difference-bitstream padding is needed and whether shorter padding loads; the `swap_diff_viv` and `L_random_A` card runs; D4 for `L` with the cross-neuron RAM64M8, and any RAM64M8 or CFGLUT5 kernel on the card (only the inferred-LUTRAM `poly_w10` kernel ran); loading a Vivado-written difference stream; bitman execution; the byteman whole-image mismatch cause and acceptance of its streams; the cause of the higher KANELE CERNBox ratio (1.33) and of FF growth at k = 12; sparse (non-dense) templates; maps for other devices (a map takes about 30 Vivado runs per template); HGQ-LUT and TreeLUT; larger kernels (the largest here is L, 45,632 table LUT6, against multi-hour published flows); the cause of the April 2022 change in the CESNET-TLS-Year22 Microsoft classes (section 6.1).

**Limitations of the evidence:**

- Cost builds use a single placement per design in an out-of-context flow, not `v++` links, and one seed; WNS differences below about 0.1 to 0.3 ns are not significant; no confidence intervals.
- Build times, kernel times and WNS are single runs or two runs; the spread of identical builds was measured only for the OpenML template pair (0.6 min) and not for placement; the load-time spread of the xclbin was not measured, and the three Checkpoint 1 kernel medians (0.273 to 0.331 ms) are unexplained.
- The trained netlists of the PolyLUT/NeuraLUT/DWN families use `case` ROMs; another coding style was not compared. KANELE uses the original xpm distributed ROMs.
- The R2 simplified models are partly below published accuracy (section 5.4); the cost ratios depend on table width and content statistics, not on reaching published accuracy, which the faithful ports (R3) address for PolyLUT, NeuraLUT and DWN.
- The faithful quantisers were not compared numerically against brevitas; DWN was trained on the R2 split (no official loader), so its match with the published numbers is not a same-data comparison.
- KANELE OpenML accuracy is not a clean held-out number; KANELE CERNBox has no accuracy (the CERNBox JSC variant used by KANELE was not obtained; only random vectors were simulated).
- The card checks use 65,536 random vectors per run, one run per configuration; card runs go through the cluster's card submission gate and its host program.
- Maps and the FFFF-related layout rule are learned from a limited number of streams; the layout model was tested on 23 + 9 (t3) and 26 + 8 (cbt1) streams.
- All numbers refer to one board model (U50) and Vivado 2025.1.
- The traffic study (section 6.1) uses one seed per training, 100 of the official 1,000 epochs, one sampled day per month and a closed world of the first day's top services; its intervals cover flow sampling only. No traffic model was run on the card.
- `bitpatch.py` refuses the traffic models of section 6.2 as full bitstreams (a frame whose layout class changes in a section without a layout model, as for L V3); only difference files were written for them, checked by decoding but not against Vivado or on the card.
- The partial-update study (section 6.2) uses one start model, one target day and one architecture; the heat-map row orientation and SLR assignment are inferred (section 4.13).
- The signature-matching study (section 4.14) uses random signatures, single placements and out-of-context builds; its template update was timed in Vivado and no bitstream was written for it.
- The template must be built dense; a template built from the trained contents loses timing.
- The literature survey's claim of a gap (no prior work making LUT networks updatable without recompilation) rests on searches that were not stored as files.

## Appendix A: anatomy of the U50 ULP partial bitstream

Statements below were obtained from the bitstreams written by Vivado 2025.1 for the two templates (`t3`, `cbt1`) and for the learning runs. Parsers: [`bitparse.py`](bitpatch/bitparse.py), [`framedec.py`](bitpatch/framedec.py), [`anatomy.py`](bitpatch/anatomy.py); logs: [`anatomy_census.txt`](bitpatch/results/anatomy_census.txt), [`anatomy_diff_t3_A.txt`](bitpatch/results/anatomy_diff_t3_A.txt). No external database covers the part, so every item was derived from data and checked by script.

**A.1 File header.**

| Item | Value |
|---|---|
| Preamble | `00 09 0f f0 0f f0 0f f0 0f f0 00` then `00 01` |
| Field `a` (len16 + string) | `level0_wrapper;UniqueID=...;ParentID=...;UserID=0XFFFFFFFF;PARTIAL=TRUE;COMPRESS=TRUE;Version=2025.1;SW_CRC=xxxxxxxx` |
| Field `b` | part name `xcu50-fsvh2104-2-e` |
| Fields `c` / `d` | date `YYYY/MM/DD` / time `HH:MM:SS` of the write (the only run-dependent fields) |
| Field `e` | 32-bit big-endian payload length in bytes, followed directly by the payload |
| Header size | 196 bytes (t3, cbt1) |
| Payload start | 16 dummy words `FFFFFFFF`, bus-width detect `000000BB 11220044`, two more `FFFFFFFF`, sync word `AA995566` (payload byte 80) |

Compression is on (`COMPRESS=TRUE`), the file is a partial bitstream. `SW_CRC` is a plain CRC-32 of the payload and does not depend on the date and time fields: a fresh Vivado write of the template and the bitstream inside the `v++` xclbin have identical payloads and `SW_CRC` ([`swcrc_check.log`](bitpatch/results/swcrc_check.log): 71 streams, 0 mismatches). The payload equals the BITSTREAM section of the `v++` xclbin byte for byte (`xclbinutil --dump-section`); only field `d` differs.

**A.2 Command sequence.** The payload is a sequence of 9 DESYNC-delimited sections (the difference-stream work counts 10 in the written file); four carry configuration frames, the others are short IDCODE, SHUTDOWN/RCRC and `0xFFFFFFFF` padding sections framing the SLR sequence. Packets are type 1 (`0x3000....`, count in bits 10:0) or type 1 with count 0 followed by type 2 (`0x5000....`) for payloads longer than 2047 words; NOP is `0x20000000`.

| Step | Packets |
|---|---|
| Section start | dummy words, bus-width pattern, sync, NOPs, `CMD RCRC`, NOPs |
| Device setup | `IDCODE`, `COR0`, `MASK`, `CTL0`, `CTL1` |
| Frame data | repeated `FAR`, `CMD WCFG`, NOP, `FDRI` |
| Section end | `MASK`/`CTL1` writes, `FAR 07FC0000`, `CRC` check word, `CMD DESYNC` (13), then a type-1 write to register 30 followed by a type-2 packet of `FFFFFFFF` words |
| Big section only | `CMD GRESTORE`, `CMD LFRM`, `CMD START` before the end |

The big section (73,416 frames for both templates) holds the whole user region and all LUT frames of t3; cbt1 has LUT frames in two sections (24 frames in a 1,532-frame section, 576 in the big one).

**A.3 Frames and compression.** Frame length is 93 words (372 bytes). **The device address (FAR) layout is block type[26:24] | row[23:18] | column[17:8] | minor[7:0]** (corrected from an earlier note that placed every field one bit lower; see section 4.7). An `FDRI` write of (k+1) x 93 words writes k frames to consecutive addresses; the last 93 words stay in the frame buffer (the "pad"). *Multi-frame write (MFW):* `CMD MFW`, then for every target `FAR`, NOPs, one `MFWR` packet (14 zero words), NOPs; the frame buffer is written to every target. NOP counts are regular (62 after `CMD MFW`, 12 before the first `MFWR`, 1 before the others, 2 after each `MFWR`; 12 after `MFWR` for block type 2 groups); every group ends with `CMD NULL` and one NOP. *Class model* (verified on every learning stream, [`layout_check.log`](bitpatch/results/layout_check.log)): frames with the same content in the same (block type, row) form a class when they occur at least twice; a class is written once at its first member in address order as an MFW group listing all members sorted by address; all other frames are literal and are written in runs; runs are cut where the successor address is not the next device address (84 such cuts in the t3 body, taken from the template); a small prologue (46 frames of special columns, written while `CTL0 = 0x400`) is outside the model and never changes. One empirical exception is the FFFF rule (section 4.6). Consequence: a patch normally changes the data of literal frames in place; the layout changes only if a patched frame becomes equal to another (for example all-zero tables). In t3 the layout differs from the template in 20 of the 22 non-template training streams and in 6 of the 8 held-out and validation sets whose contents differ from the template; in cbt1 all 34 streams have the same length and the layout never changed.

**A.4 Frame ECC.** Words 45 and 46[15:0] of every frame hold four interleaved 12-bit check fields: bit 4j+L of word 45 (j = 0..7) and of word 46 (j = 0..3) for lane L = 0..3. Lane L protects the data bits whose index in the frame is congruent to L modulo 4. The change of the check bits caused by a change of data bits is linear (XOR over GF(2)); the 12-bit column of every LUT data position was solved from the training streams with 0 inconsistent equations (15,840 and 60,000 lane fields checked; [`learn_t3.log`](bitpatch/results/learn_t3.log), [`learn_cbt1.log`](bitpatch/results/learn_cbt1.log)). Flipping 32 aligned bits of one word leaves the ECC unchanged, so the first code run changed no ECC bit.

**A.5 Checksums.**

| Item | Definition | Check |
|---|---|---|
| Configuration CRC | CRC-32C (reflected, polynomial `0x82F63B78`), initial state 0; every register write word is folded in (32 data bits LSB first, then the 5 register-address bits); `CMD RCRC` and each CRC check reset the state; NOPs and packet headers are not counted; the value is checked by a type-1 write to register 0 | recomputed for all 6 CRC checks of t3, cbt1, the A stream and all learning streams |
| `SW_CRC` (header) | CRC-32, polynomial `0x04C11DB7`, MSB first, initial value 0, no final xor, over the payload zero-padded to a multiple of 16 bytes | recomputed for 71 streams, 0 mismatches |

Both are affine over GF(2), so the writer updates the configuration CRC by propagating the change of each patched frame to the end of its CRC segment, and recomputes `SW_CRC` with the C-speed `zlib` CRC (bit-reversed bytes, constants removed through the CRC of an all-zero buffer).

**A.6 Template versus patched-to-A (t3).** Sizes 30,488,512 and 30,488,636 bytes; header differences: `SW_CRC`, length `e` (the layout changes), date and time; 180 frames differ (178 literal frames with changed data, 2 literal frames that become members of a new two-frame class), all in the big section; 25,077 data bits and 4,079 ECC bits differ; one of six configuration CRC words changes; one run of 56 frames is cut into runs of 48 and 6 frames around a new multi-frame-write group of 2 frames (+2 tokens, +124 bytes). A plain byte-wise comparison of the two files shows about 13 million differing bytes because everything after the first layout change shifts by 124 bytes. The earlier figure of "7,699 differing bytes" was measured on a different device (xcvu9p full chip) and is not comparable.

## Appendix B: names and abbreviations

| Name | Meaning |
|---|---|
| L-LUT / P-LUT | logical table of a neuron / physical LUT6 |
| template | content-independent netlist of explicit LUT6 cells, built once with dense random contents |
| patch path | Vivado route: open checkpoint, set INIT, write bitstream |
| ULP | the user logic partition of the U50 shell, the part of the bitstream that changes |
| map | per-template table from logical INIT bits to frame bits and ECC columns |
| MFW / MFWR | multi-frame write command / write register |
| FAR | frame address register |
| OOC | out-of-context synthesis |
| WNS / WHS | worst negative slack / worst hold slack |
| balanced accuracy | mean of the per-class recalls; equal to accuracy when all classes are equally frequent (section 6.1) |
| `early10`, `Lcompat` | traffic feature variants of section 6.1: first 10 packets, 20 features, 10 services; first 8 packets, 16 features, 5 services (the input and output interface of L) |
| `poly_s`, `poly_L` | LUT models of section 6.1: the PolyLUT JSC-M Lite recipe (14,592 table LUT6) and `polylut_L` (the architecture of L, 45,632 table LUT6) |
| t3, cbt1, L | the OpenML, CERNBox and large routed U50 templates |
| A, Brand, Bpert, Brand2, H20, HA to HC, V1 to V4, T | content sets (trained model; template random contents; perturbed; second random; held-out generated sets; trained L) |
| R0 to R3 | project phases that produced the evidence (feasibility, hardware, Vivado-free updates and families, faithful ports and baselines). They survive only in cluster directory names (`~/lutnn_r0` to `~/lutnn_r3`) and in a few log contents. |

## Appendix C: background carried over from the proposal and literature survey

The following facts come from the original project proposal (in [`reports/`](reports/)) and the literature survey made before the experiments. They are background, not results of this repository, and the sources are not stored here (the arXiv identifiers and venues are in [`related/refs.bib`](related/refs.bib) where they were verified).

**Proposal.** Title: Fast-Updatable LUT Neural Networks for Low-Latency Inference on Drifting Data. Approach: (1) a fixed template with content-independent LUT decomposition; (2) a fast update flow (fine-tune on a GPU, regenerate truth tables, write them into the routed design, regenerate the bitstream); (3) template-aware training (RQ2). Listed baselines: full Vivado re-implementation, LUTRAM tables, a frozen model. Listed risks: large template overhead, LUT rewriting may not work smoothly on the device, frequent retraining may not help, data limitations. This repository covers (1), (2) with three update mechanisms, the LUTRAM/CFGLUT5 baselines and RQ0, RQ1, RQ3; (3) was not done.

**Update-latency spectrum used to frame RQ1.** Tier 0 full re-synthesis (hours); tier 1 Vivado `set_property INIT` on the routed checkpoint (minutes; measured 8.7 to 9.0 min, section 4.1); tier 2 direct bitstream patching (seconds; measured 2 to 8 s, section 4.4); tier 3 partial reconfiguration of the affected frames through ICAP (estimated 0.1 to 1 ms for about 5k LUTs; not measured, the board is reachable only through XRT xclbin loads of 2.4 to 4.0 s); tier 4 runtime-writable LUTs (LUTRAM, CFGLUT5; measured 0.85 us to 1.4 ms in cycle counts and 0.341 ms on the card, section 4.8).

**The "2.5 hours" figure.** From Lou, Wu, Leong (IEEE TCAD 2026, arXiv 2601.09773), Table IX: one PolyLUT (D = 2) MNIST model, Vivado 2020.1, xcvu9p-flgb2104-2-i, out-of-context: connectivity search 2.6 h, LUT-DNN training 3.9 h, RTL generation 1.4 h, synthesis plus place and route 2.5 h. It is a single example on a large model and does not generalise; the measured baselines of this repository are 49.7 min (OpenML) and 89.1 min (L).

**Datasets considered.** UNSW-NB15 and jet substructure tagging (hls4ml LHC jet dataset, CERNBox and OpenML versions; the OpenML version was used for the cost study).

**Corrections of the proposal found during the survey.** Reference 7 is Lou, Wu, Leong (TCAD 2026); KANELE's future-work sentence on hot-swapping edge tables is the stated gap; CFGLUT5 and TreeLUT were added as baselines; the HGQ-LUT best-paper claim rests on secondary sources only; T-KAN is a single-author student-journal paper and was cited lightly; for RQ2, constraining training to a smaller template largely means narrow tables, which several published families already use for other reasons, so a distinct angle is needed; every paper uses xcvu9p or xcvu13p out-of-context while the board available here is the U50.

## Appendix D: scripts

Every hand-written source file outside the evidence directories (`results/`, `logs/`, `results_*/`, `logs_*/`), with its purpose and the section it serves. Cluster paths in the scripts (`~/lutnn_r*`) are explained in [REPRODUCE.md](REPRODUCE.md) section 2. Files copied unchanged from another folder are marked as copies.

### D.1 `template/` (R0, xcvu9p)

| Script | Purpose |
|---|---|
| `tmpl.py` | Template generator: a table becomes explicit `DONT_TOUCH` LUT6/MUXF7/MUXF8 cells with deterministic names, plus INIT patch lines (2) |
| `gen_kanele.py` | KANELE firmware directory to `orig/` (original RTL, xpm ROMs, mem files of A/Brand/Bpert), `tmpl/` (template RTL) and `patch_*.txt` (2, 3.1) |
| `gen_openml/`, `gen_cernbox/` | Output of `gen_kanele.py` for the two KANELE models: `orig/`, `tmpl*/` (template RTL with the named contents), `patch_*.txt`, `tb.v` (3.1) |
| `gen_smoke.py`, `gen/` | Two-table smoke test (6- and 8-bit address, 4-bit data), contents A and B; `gen/` holds its output: `template.v`, `plain_B.v`, `tb.v`, `patch_A.tcl`, `patch_B.tcl`, reference hex (3.1) |
| `gen_sweep.py` | Width sweep: one table of k address bits as template and as plain RTL, random and smooth contents, plus real KANELE tables (5.1) |
| `gen_scale.py` | Synthetic KAN-like networks of growing size (2,048 to 98,304 LUT6) for the update-time scaling runs; writes the git-ignored `gen_scale_*` (3.1, 4.1) |
| `retarget.py` | Copies `tmpl/` to `tmpl_<tag>/` with INITs from `patch_<tag>.txt`, the fresh-compile reference for bitstream equivalence (3.1) |
| `common.tcl` | Shared Vivado helpers: timing stamps, WNS, and a dump of cell locations and net routes |
| `build.tcl`, `patch.tcl`, `sim.sh`, `run_smoke_tables.sh` | Smoke test: build the two-table template, patch A to B on the routed design, compare state before and after, exhaustive simulation (3.1) |
| `build_kan.tcl`, `patch_kan.tcl` | KANELE template or original-RTL build (synth to phys_opt) and INIT patch of the routed template with WNS before and after (2, 3.1) |
| `sim_kanele.sh` | Simulation of the original KANELE RTL (golden) or of a post-route netlist (3.1) |
| `run_kan_trained.sh` | Template built with the trained contents A, patched to Brand and Bpert, against goldens and a traditional compile; the run that exposed content-dependent timing (2) |
| `run_kan_dense.sh` | Dense template (contents Brand) patched to A and Bpert, with the same checks (2, 3.1) |
| `worst_path.tcl` | Worst setup path of the routed template and the patched checkpoint of `run_kan_trained.sh` (2) |
| `chip.v`, `bit_build.tcl`, `patch_bit.tcl`, `run_bit.sh` | Full-chip build with a 4-pin serial shell, bitstream written; patch path against recompile timing (3.1, 4.1) |
| `patch_diff_partial.tcl`, `run_diff_partial.sh` | Patch plus full bitstream and `-reference_bitfile` difference bitstream on xcvu9p (4.3) |
| `byte_diff.py` | Differing bytes and bits of two bitstreams and an estimate of the 93-word frames touched (3.1) |
| `rapidwright_test.py`, `run_rapidwright.sh` | Jython test of RapidWright `updateUserStateBits` on the routed OpenML template, compared with Vivado's patch (4.3) |
| `cmp_bytes.py` | Differing bytes and bits of two files, used for the RapidWright comparison (4.3) |
| `sweep.tcl`, `run_sweep.sh` | Out-of-context synthesis of every sweep table as plain and template, six jobs in parallel (5.1) |
| `smoke/` (`Makefile`, `hls_config.cfg`, `run_smoke.sh`, `src/kernel.cpp`, `src/kernel_tb.cpp`, `src/host.cpp`) | Toolchain check on the cluster: HLS double-loop kernel with C testbench, `v++` link and XRT host that checks every output |

### D.2 `hw/` (U50 card kernel, R1)

| Script | Purpose |
|---|---|
| `kan_axis.v`, `kan_axis_cernbox.v` | AXI-stream wrapper around the KANELE `top` (OpenML, CERNBox with 128-bit input), latency D, credit-limited output FIFO (3.2, 3.3) |
| `movers.cpp`, `hls_mm2s.cfg`, `hls_s2mm.cfg`, `hls.sh` | HLS data movers `mm2s` and `s2mm` and their build to `.xo` (3.2) |
| `pack.sh`, `pack.tcl` | Package the wrapper and template RTL as an `ap_ctrl_none` RTL kernel `.xo` |
| `link.sh`, `link.cfg`, `lock.tcl` | `v++` link with the `opt_design` pre-hook that pin-locks the table LUT6 cells; writes the xclbin and node/load/wall-time file (3.2, 4.2) |
| `patch.sh`, `patch_hw.tcl` | Vivado patch path: open the routed checkpoint, set INITs, `write_bitstream -cell level0_i/ulp`, read-back and route checks (4.1) |
| `gen_io.py`, `hex2bin.py` | 65,536 random input vectors as `.bin` and `.hex`; simulation output hex to little-endian `.bin` |
| `sim.sh`, `tb_axis.v` | Golden xsim of the wrapper with random input gaps and output back-pressure (3.2, 3.3) |
| `host.cpp` | XRT host: load the xclbin (timed), 1 warm-up and 10 timed runs, compare with each expected file (3.2) |
| `checkpoint1/` (`gen_io.py`, `pack.sh`, `pack.tcl`, `link.sh`, `link_build2.sh`, `patch.sh`, `sim.sh`) | First card run: 96-bit inputs, packaging, builds 1 and 2, patch of build 2 to A, golden and template simulation (3.2) |

### D.3 `bitpatch/` (Vivado-free updates, R2 and R3)

| Script | Purpose |
|---|---|
| `bitpatch.py` | Rewrites LUT6 INITs in the ULP partial bitstream: data bits, ECC, CRCs, layout class, `SW_CRC`; `--selftest`; read-back check on by default (4.4) |
| `bitparse.py`, `framedec.py` | Header and packet parser; independent decoder of a partial bitstream into frames keyed by (section, rank) (4.4, A) |
| `readback.py`, `mk_crc_cache.py` | Read-back check of a written stream; per-template cache of CRC contributions it uses (4.4) |
| `relayout.py`, `layout.py`, `serialize.py` | Layout-class model: re-lay out a section when patched frames change class, rank walk into runs and multi-frame-write groups, token to words (4.4, A.3) |
| `crc32c_bit.py`, `swcrc.py`, `npzlite.py` | Configuration CRC (CRC-32C) in linear form; header `SW_CRC`; `.npz` reader for the standard library (A.5) |
| `genruns.py`, `genvalid.py` | Vivado run lists for map learning (training and held-out sets); four extra validation sets V1 to V4 (4.4) |
| `learn.sh`, `learn.tcl`, `learn_valid.sh` | One persistent Vivado session writing one bitstream per content set, for the training runs and for the validation sets (4.4) |
| `learn_generic.sh`, `learn_generic.tcl` | Generalised copy of the learning job with the manifest chosen by argument (L, 4.4) |
| `harvest.py`, `learn.py` | Decode a learning batch; learn the INIT-bit map and ECC columns from the training streams only (4.4) |
| `coverage.py`, `layoutcheck.py` | Map coverage of every patched cell; oracle test of the layout model on the learning streams (4.4) |
| `verify.py`, `run_heldout.py`, `heldout_L.py` | Byte identity against a Vivado write, header date/time excepted; held-out runs for t3/cbt1 and for L (4.4) |
| `mkarch.py` | Architecture L to `L/arch.json` with the wiring hash; `--check` (4.11) |
| `mk_L_inputs.py`, `mk_trained_L.py` | L template RTL, patch files and run lists; trained L to patch file, golden, trained-netlist RTL and held-out run (4.11) |
| `set_init_vhd.py`, `set_init_v.py` | Replace LUT6 INITs named in a patch file in VHDL or Verilog sources (simulation of patched templates) |
| `sim_t3.sh`, `sim_L_template.sh`, `sim_L_trained_brand.sh` | RTL xsim of the OpenML or L template with a patch file's INITs through the R1 wrapper and testbench; L runs for T and Brand (4.9, 4.11) |
| `L/hw/` (`kan_axis.v`, `tb_axis.v`, `pack.sh`, `pack.tcl`, `link.sh`, `link.cfg`, `lock.tcl`, `sim.sh`) | Copies of the `hw/` flow for L (48-bit input, 20-bit output, latency 5, Verilog RTL) (4.11) |
| `link_pair_L.sh`, `parse_link_pair.py` | Traditional link of trained L and second template link on one node; wall, load and phase times (4.2) |
| `time_bitpatch.sh`, `time_update_tools.sh`, `time_update_tools_all.sh` | Median-of-5 timing of `bitpatch.py` (check on and off) and `bitdiff.py`, each with `xclbinutil`; builds the bitpatch xclbins (4.4, 4.5) |
| `bitdiff.py` | Vivado-free difference bitstream of the changed frames; `--selftest` runs the validation checks (4.5) |
| `farwalk.py`, `farwalk_loo.py` | Frame addresses from rank by walking between anchors; leave-one-out evidence (4.5) |
| `census.py` | Frames and runs a difference bitstream needs, per template and patch (4.5) |
| `checkdiff.py`, `precheck_diff.py` | Frame set of `bitdiff.py` against Vivado's difference stream; pre-submission skeleton and padding checks (4.5) |
| `vivado_diffbits.sh`, `vivado_diffbits.tcl`, `vivado_diffbits_all.sh` | Template bitstream and Vivado `-reference_bitfile` difference streams for t3, cbt1 and L (4.3, 4.5) |
| `run_diff_checks.sh` | Repeats the difference-bitstream validation for t3 and cbt1 into `results/e2_*.log` (4.5) |
| `imgcmp.py`, `diffclass.py` | Frame-image comparison of two streams with CRC recomputation; classification of the difference between two streams (4.6, A.6) |
| `ffff_inv.py` | `bitpatch.py` with the FFFF rule inverted in memory (4.6) |
| `anatomy.py` | Structural facts of a stream for Appendix A |
| `swap_host.cpp`, `build_swap_host.sh`, `buildhost.sh` | Host that loads a template xclbin, runs, loads a second xclbin and runs again with timed downtime; its build and the generic host build (4.9) |
| `build_cards_t3.sh`, `mk_card_folders.sh`, `mk_card_folders_L.sh` | Build the t3 difference and inverted-FFFF xclbins and assemble card folders (copies only, nothing submitted) (3.4, 4.9) |
| `sim_then_cards_t3.sh`, `run_card_folders_L.sh`, `run_card_folders_all.sh` | Sequential jobs: expected outputs by simulation, swap-host build and card folders (3.4) |
| `results/card_expect/` | Card folders as submitted (`submit.sh`, `expect.txt`) (3.4) |

### D.4 `families/` (cost study, R2 and R3)

| Script | Purpose |
|---|---|
| `simplified/train_fams.py` | Minimal PolyLUT-, NeuraLUT- and DWN-style training on JSC, exports the integer table IR to `~/rq1_work/ir` (5.2) |
| `simplified/ir.py`, `faithful/ir.py` (copy) | LUT-network IR, integer golden model, dead-neuron pruning and Verilog emitters for trained and template netlists (5.2, 5.3) |
| `simplified/jsc.py`, `simplified/get_data.sh` | OpenML JSC split (664k/166k, validation from train) and its download from the KANELE repository (5.2) |
| `simplified/kanele.py`, `simplified/mk_kanele.py` | KANELE golden model from the generated mem tables; model directory of the KANELE rows (5.2) |
| `simplified/mk_model.py`, `faithful/mk_model.py` (copy) | Trained and template RTL, `patch.txt`, test vectors and goldens of one IR model (5.2) |
| `*/build.tcl`, `*/patch.tcl`, `*/common.tcl` (copies) | Out-of-context build (template adds `-no_lc` and `LOCK_PINS`) and INIT patch of the routed template (5.2, 5.4) |
| `*/xsim.sh` (copies) | Post-route netlist simulation against expected hex files (5.2, 5.4) |
| `*/build_and_sim.sh`, `*/deploy.sh` | Cluster job per model: trained build, template build, patch, three simulations; local model generation, copy and submission (5.2, 5.4) |
| `*/collect.py`, `*/tables.py` | Reports and training JSON to `summary.csv` and `cost_vs_width.png`; markdown tables (5.2, 5.4) |
| `simplified/table_stats.py` | Constant bits and support size of the learned tables, `results/table_stats.csv` (5.2) |
| `simplified/selftest.py` | Vectorised golden against a per-sample loop, patch INITs against IR tables, KANELE accuracy |
| `simplified/c5/link_pair_openml.sh`, `c5/parse_links.py`; `c5/link.sh`, `link.cfg`, `lock.tcl`, `pack.sh`, `pack.tcl` (copies of `hw/`) | Four interleaved OpenML links on one node and their parse into wall, load and phase times (4.2) |
| `faithful/qnn.py`, `faithful/train.py` | Ports of the official PolyLUT and NeuraLUT models and training recipe (5.4) |
| `faithful/dwn.py`, `faithful/run_dwn.sh` | Port of DWN (thermometer, learnable mapping, EFD) and the three JSC runs (5.4) |
| `faithful/data.py` | Official CERNBox JSC loader port and the R2 split (5.4) |
| `faithful/recheck_accuracy.py` | Rebuilds a net from its checkpoint and recomputes validation and test accuracy through the golden (5.4) |
| `faithful/selftest.py` | Fast PolyLUT path against the literal port, golden against float, DWN EFD against brute force (5.4) |

### D.5 `baselines/`

| Script | Purpose |
|---|---|
| `amortise.py` | Total time to deploy N models per strategy, break-even, self-check, `amortise_table.txt` and `amortise.png` (4.12) |
| `byteman/bt_common.py` | Glue between byteman's `.bitasm` frame labels and `framedec.py` frame contents (4.7) |
| `byteman/mk_byteman_cmds.py` | byteman `-change word` commands for t3 to A (data bits only, or with ECC words) (4.7) |
| `byteman/cmp_lut_frames.py`, `byteman/cmp_images.py` | Position-exact check of the 180 LUT frames; frame-image multiset comparison with a reference stream (4.7) |
| `byteman/timing.sh` | Median-of-5 wall times of byteman and `bitpatch.py` (4.7) |
| `lutram_cfglut5/gen_ram64m8.py`, `gen_lutram.py`, `gen_cfglut.py`, `rtwlib.py` | RAM64M8, inferred-LUTRAM (`BRAM=1`, `BRAM=2`: block RAM) and CFGLUT5 versions of an IR model with load files and testbench; shared top-level rewriting (4.8) |
| `lutram_cfglut5/selftest.py` | Write and shift-chain replays rebuild the IR tables; primitive counts (4.8) |
| `lutram_cfglut5/check_arch.py`, `mk_L_template_rtl.py` | Regenerates and checks L's wiring hash; template RTL of L for the reference build (4.8) |
| `lutram_cfglut5/build.tcl`, `build_tmpl.tcl` (copy of `families/simplified/build.tcl`), `common.tcl` | Out-of-context build of the writable netlists and of the L template reference (4.8) |
| `lutram_cfglut5/build_and_sim.sh`, `build_L_template_ref.sh`, `xsim.sh`, `deploy.sh` | Cluster job per model and implementation (behavioural sim, build, funcsim); L template reference build; functional check; model generation and copy (4.8) |
| `lutram_cfglut5/collect.py`, `tables.py`, `capacity.py` | `results/summary.csv` (with achieved period and inference latency), markdown tables, device capacity extrapolated from L (4.8) |
| `lutram_cfglut5/bram_compare.py` | Block RAM builds against the template at 3.333 ns and 1.0 ns: `results/bram_compare.csv` (Tables 4.9b, 4.9c) |
| `lutram_cfglut5/gen_card.py`, `hw/rtw_axis.v.in`, `hw/tb_rtw.v`, `hw/wrap_sim.sh` | Card kernel inputs: LUTRAM top, AXI wrapper with a table-write stream (template filled by `gen_card.py`), behavioural testbench and its run (4.8) |
| `lutram_cfglut5/hw/card_kernel_prep.sh`, `hw/pack.sh`, `hw/pack.tcl`, `hw/link.sh`, `hw/link.cfg` | Wrapper simulation, packaging, host build; `v++` link with two `mm2s` movers (4.8) |
| `lutram_cfglut5/host_rtw.cpp` | Host that writes tables A and B through the stream (timed), runs and compares each (4.8) |
| `lutram_cfglut5/card_lutram_poly_w10/` | Card folder as submitted (`submit.sh`, `expect.txt`) (4.8) |
| `strmatch/gen_strmatch.py` | Signature matcher RTL for the five variants, signature sets, traffic with planted matches, golden model and `--selftest` against a brute-force compare (4.14) |
| `strmatch/build.tcl`, `patch.tcl`, `common.tcl`, `build_and_sim.sh`, `xsim.sh`, `deploy.sh`, `fetch.sh` | Out-of-context build, template INIT patch with route and placement check, cluster job, simulation, model copy and result fetch (4.14) |
| `strmatch/collect.py`, `mktable.py` | `results/summary.csv`, `results_clk1/summary.csv` and the tables of `notes.md` (4.14) |

### D.6 `drift/cesnet/` (6.1)

| Script | Purpose |
|---|---|
| `fetch.py`, `fetch.sh` | Streams one day's flow file out of the remote Zenodo zip by HTTP range requests, samples about 400,000 flows, drops identifiers; Slurm wrapper |
| `prep.py` | Feature matrices `early10` and `Lcompat`, splits, classes and class shares; `--selftest` |
| `train.py` | Trains `poly_s`, `poly_L` or the float MLP on one day and scores every prepared day; checks the L wiring hash |
| `evaluate.py` | Accuracy matrix, bootstrap intervals, LUT counts and the pre-registered decision |
| `run_all.sh` | Prep, all trainings and evaluation for one dataset; smoke mode |

**`drift/partial/` (6.2).** `finetune.py` fine-tunes the January `poly_L` model with only chosen neurons trainable (four selection rules, nine fractions) and exports patch files with the changed-cell assertion; `update_size.py` counts changed cells and frames and writes and decodes back the difference bitstream from the January model; `make_report.py` writes `results.csv`, `results_mean.csv` and `partial_update.png`.

**`bitpatch/heatmap/` (4.13).** `heatmap.py` draws changed or occupied configuration frames on the device grid from two patch files, two bitstreams or a frame list; `lutframes.py` builds the per-frame table of the L template; `make_figures.sh` redraws the figures; `geom.tcl`/`geom.sh` dump the device geometry; `probe.tcl`/`probe.sh`/`probe.py` are the unrun row-orientation probe.

### D.7 Renamed scripts

Raw logs and results keep the names the scripts had when they ran.

| Old name | New name |
|---|---|
| `baselines/byteman/cmp180.py` | `baselines/byteman/cmp_lut_frames.py` |
| `baselines/byteman/cmpimg.py` | `baselines/byteman/cmp_images.py` |
| `baselines/byteman/mkcmds.py` | `baselines/byteman/mk_byteman_cmds.py` |
| `baselines/lutram_cfglut5/hw/d6a.sh` | `baselines/lutram_cfglut5/hw/card_kernel_prep.sh` |
| `baselines/lutram_cfglut5/job.sh` | `baselines/lutram_cfglut5/build_and_sim.sh` |
| `baselines/lutram_cfglut5/job_tmpl.sh` | `baselines/lutram_cfglut5/build_L_template_ref.sh` |
| `baselines/lutram_cfglut5/mk_Ltmpl.py` | `baselines/lutram_cfglut5/mk_L_template_rtl.py` |
| `bitpatch/bpt_all.sh` | `bitpatch/time_update_tools_all.sh` |
| `bitpatch/bp_time.sh` | `bitpatch/time_bitpatch.sh` |
| `bitpatch/bpt.sh` | `bitpatch/time_update_tools.sh` |
| `bitpatch/buildpair.sh` | `bitpatch/link_pair_L.sh` |
| `bitpatch/build_swap.sh` | `bitpatch/build_swap_host.sh` |
| `bitpatch/cards_t3.sh` | `bitpatch/build_cards_t3.sh` |
| `bitpatch/chain1.sh` | `bitpatch/sim_then_cards_t3.sh` |
| `bitpatch/chain2.sh` | `bitpatch/run_card_folders_L.sh` |
| `bitpatch/chain3.sh` | `bitpatch/run_card_folders_all.sh` |
| `bitpatch/chain4.sh` | `bitpatch/sim_L_trained_brand.sh` |
| `bitpatch/diffll_all.sh` | `bitpatch/vivado_diffbits_all.sh` |
| `bitpatch/diffll.sh` | `bitpatch/vivado_diffbits.sh` |
| `bitpatch/diffll.tcl` | `bitpatch/vivado_diffbits.tcl` |
| `bitpatch/learnv.sh` | `bitpatch/learn_valid.sh` |
| `bitpatch/mkcache.py` | `bitpatch/mk_crc_cache.py` |
| `bitpatch/mkfolders_L.sh` | `bitpatch/mk_card_folders_L.sh` |
| `bitpatch/mkfolders.sh` | `bitpatch/mk_card_folders.sh` |
| `bitpatch/mkL.py` | `bitpatch/mk_L_inputs.py` |
| `bitpatch/mkT.py` | `bitpatch/mk_trained_L.py` |
| `bitpatch/pairparse.py` | `bitpatch/parse_link_pair.py` |
| `bitpatch/run_e2.sh` | `bitpatch/run_diff_checks.sh` |
| `bitpatch/simL.sh` | `bitpatch/sim_L_template.sh` |
| `bitpatch/subinit.py` | `bitpatch/set_init_vhd.py` |
| `bitpatch/subinit_v.py` | `bitpatch/set_init_v.py` |
| `families/faithful/job.sh` | `families/faithful/build_and_sim.sh` |
| `families/faithful/recheck.py` | `families/faithful/recheck_accuracy.py` |
| `families/simplified/c5/c5_parse.py` | `families/simplified/c5/parse_links.py` |
| `families/simplified/c5/c5_run.sh` | `families/simplified/c5/link_pair_openml.sh` |
| `families/simplified/job.sh` | `families/simplified/build_and_sim.sh` |
| `families/simplified/stats.py` | `families/simplified/table_stats.py` |
| `hw/checkpoint1/link2.sh` | `hw/checkpoint1/link_build2.sh` |
| `hw/io.cpp` | `hw/movers.cpp` |
| `hw/kan_axis_c.v` | `hw/kan_axis_cernbox.v` |
| `template/bitdiff.py` | `template/byte_diff.py` |
| `template/patch_dpr.tcl` | `template/patch_diff_partial.tcl` |
| `template/run_dpr.sh` | `template/run_diff_partial.sh` |
| `template/run_kan2.sh` | `template/run_kan_dense.sh` |
| `template/run_kan.sh` | `template/run_kan_trained.sh` |
| `template/run_rw.sh` | `template/run_rapidwright.sh` |
| `template/run_step1.sh` | `template/run_smoke_tables.sh` |
| `template/rwcmp.py` | `template/cmp_bytes.py` |
| `template/rw_test.py` | `template/rapidwright_test.py` |
| `template/simk.sh` | `template/sim_kanele.sh` |
| `template/wnsctl.tcl` | `template/worst_path.tcl` |
