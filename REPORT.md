# Technical report: fast-updatable LUT neural networks

This report collects every result of the project in one place. Each number links to the file in this repository that holds the evidence. Claims without a supporting file are marked. Conclusions with their derivation are in [CONCLUSIONS.md](CONCLUSIONS.md); how to rerun things is in [REPRODUCE.md](REPRODUCE.md); a repository map is in [README.md](README.md).

Contents: 1 Questions and setup; 2 Method; 3 RQ0 exactness; 4 Update mechanisms; 5 RQ1 cost of updatability; 6 RQ3 drift (6.1 and 6.2 cryptocurrency data, 6.3 network traffic); 7 Related work; 8 Limitations and future work; Appendix A bitstream anatomy; Appendix B glossary of names; Appendix C background from the proposal and literature survey.

## 1. Questions and setup

### 1.1 Problem and research questions

A LUT neural network turns every neuron into a truth table stored in FPGA look-up tables (LUTs). The trained tables are part of the netlist, so a new model normally requires synthesis, placement and routing again (about one hour for the kernels built here, more for large networks). The project builds a content-independent **template** once (every table input wired, every table LUT able to hold arbitrary contents) and then updates a model by rewriting only the LUT contents (the `INIT` values of LUT6 cells).

| Question | Statement | Status in this repository |
|---|---|---|
| RQ0 | Can the LUT contents of a routed design be rewritten and still give a bit-exact network? | Answered: yes, in simulation and on a real Alveo U50 card (section 3). |
| RQ1 | What does updatability cost in area, Fmax and latency, across LUT-network families and update methods? | Answered for four families, two update styles and one large model (sections 4 and 5). |
| RQ2 | Can training be shaped to fit a cheaper template, and at what accuracy cost? | Not studied (section 8). |
| RQ3 | On drifting data, do frequent fine-tunes beat a frozen model, and is fine-tune plus deployment time shorter than the drift timescale? | Answered for two domains. Cryptocurrency 1 s data: small gains, none below 6 h intervals (sections 6.1, 6.2). Network traffic: no drift over three weeks; over the twelve months of 2022 a frozen traffic classifier loses 10 to 25 points of balanced accuracy and retraining recovers them (section 6.3). Drift on traffic shows up over months, so the data say nothing on whether updates must take seconds. |

No application was identified that needs an update within seconds rather than an overnight rebuild, and this report claims none. Section 6.3 shows that a traffic classifier on ISP data needs model updates over months.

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

RapidWright 2026.1.1 loads the routed checkpoint and the bitstream and exposes frame read/write, CRC rewriting and `ConfigArray.updateUserStateBits(cell)`. Setting `INIT` on all 781 table LUTs and calling `updateUserStateBits` on each wrote a file **identical to RapidWright's own unmodified round trip (0 differing bytes)**, while Vivado's patch of the same LUTs changes 7,699 bytes (about 254 frames) on xcvu9p. So the call does not write LUT-as-logic contents; this is a gap in the API ([`template/results/rapidwright_test.log`](template/results/rapidwright_test.log)). The RapidWright round trip also re-encodes the file (910k differing bytes against Vivado's file).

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

`bitdiff.py` writes only the frames that differ from the template. The template's header and command skeleton are kept (same 10 DESYNC-delimited sections, IDCODE, COR0, MASK, CTL0, CTL1, RCRC, GRESTORE, LFRM, START, DESYNC); in every frame section the frame-write packets are removed and the changed frames are written as plain runs; per-frame ECC is the learnt one; the six configuration CRC check words are recomputed (a correct CRC is written, the check is not disabled); `SW_CRC` and the length field are recomputed. The type-2 padding blocks in register 30 take their lengths from Vivado's own difference bitstream of the same template (`maps/<tag>.pads.json`); why the padding exists and what fixes its length was not established.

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

Logs: [`e2_t3_A.log`](bitpatch/results/e2_t3_A.log), [`e2_t3_V2.log`](bitpatch/results/e2_t3_V2.log), [`e2_cbt1_A.log`](bitpatch/results/e2_cbt1_A.log), [`e2_cbt1_V2.log`](bitpatch/results/e2_cbt1_V2.log), [`L/e2_L_A.log`](bitpatch/results/L/e2_L_A.log), [`L/e2_L_V2.log`](bitpatch/results/L/e2_L_V2.log), [`L/e2_L_T.log`](bitpatch/results/L/e2_L_T.log). Check 1 does not test addresses (the decoder uses `farwalk.py`'s addresses); check 3 (`checkdiff.py`) does, against Vivado's own difference bitstream: in all six cases every frame written is also written by Vivado at the same address with the same content (0 frames only ours, 0 with different content); Vivado's file is a superset (about 4,900 more frames; those that could be addressed equal the template frame, the unaddressable ones in small sections were not verified). The pre-submission check on the t3 stream found the skeleton equal to Vivado's, the register-30 packets identical including padding lengths 37,690, 37,751, 52,258, 42,748, and 180 of 180 frames equal to Vivado's at the same address ([`precheck_diff_t3A.log`](bitpatch/results/precheck_diff_t3A.log)). Sizes: 0.76 MB (t3), 0.91 MB (cbt1), 2.08 MB (L) against full files of 30.5, 30.7, 33.0 MB.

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

Vivado writes the 3 patched frames of column 68 (minors 5 to 7, word 0 = `0000ffff`) as their own multi-frame group and leaves the template's group of 2 (column 164) alone; the inverted rule makes one group of 5; the frame contents are the same. So the rule changes the layout (grouping into multi-frame writes), not the configuration contents. **The reason for Vivado's behaviour was not found** (about 40 minutes spent; equal-content frames are often written as several groups in the template, so equal content alone is not the criterion; candidates are column or minor). A UG570 and prjuray search found no statement.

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

The whole-image mismatch is identical for the unedited template, so it is a property of byteman's reading and writing of this stream; its cause was not found (extra frames are not run pads or multi-frame-write buffers; not tested: column range against byteman's xcu50 column count, SLR switching). The edit's partial output is 709,657 bytes, 1,892 frames (rows 0 to 1, columns 18 to 46), uncompressed and without a configuration CRC check word; acceptance by `xclbinutil` or a card was not tested. Median of 5 on the workstation: byteman 0.065 s (partial) and 0.111 s (full device, 56.6 MB) for the tool alone with commands prepared elsewhere (glue `mkcmds.py` 1.169 s); `bitpatch.py` 0.738 s without and 1.264 s with the read-back check ([`h3_6_timing.log`](baselines/byteman/logs/h3_6_timing.log)).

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
| BRAM-based tables | not evaluated | not evaluated | not evaluated | not evaluated | not evaluated | not evaluated | not evaluated |

The speed ratios among the measured rows: 49.7 min / 8.7 min = 5.7 for the Vivado patch, 2,978 s / 3.165 s = 941 for `bitpatch.py` (arithmetic on the cited rows). The area figure applies to the model widths measured (sections 5 and 4.8). Link times are single runs on a shared, loaded node.

### 4.11 Build and map cost of a new template

| Item | Value | Evidence |
|---|---|---|
| L template link (R1 flags, 300 MHz) | 1 h 23 min 42 s, WNS +0.050 ns, WHS +0.009 ns, 0 failing endpoints over 448,222 endpoints, 45,632 cells pin-locked; no 200 MHz fallback needed | [`bitpatch/results/L/link_summary.txt`](bitpatch/results/L/link_summary.txt) |
| L map | 29 learning writes (2.73 h session) + 9 held-out writes (4,037 s) + trained L (451 s); 3,035,392 positions with code, 0 rejected | [`bitpatch/results/L/learn_sessions.txt`](bitpatch/results/L/learn_sessions.txt), [`learnT_run.txt`](bitpatch/results/L/learnT_run.txt) |
| t3 / cbt1 maps | 28 and 30 Vivado writes, 2.3 h and 3.1 h | section 4.4 |
| L architecture | `TableNet("poly", F=4, beta=3, hidden=[256,128,64], obits=4, deg=2, N=8, seed=11)`, 256/128/64/5 neurons pruned to 156/57/18/5; 12 address bits in every layer; 48 input bits, 20 output bits; 45,632 table LUT6 (the plan expected 70k to 90k); `src_sha256` `c090c97a...7bd4` | [`bitpatch/L/arch.json`](bitpatch/L/arch.json), `mkarch.py --check` |

The sha256 is taken over the concatenation, for l = 0..3 of the pruned network, of the ASCII header `layer %d %d %d %d\n` (l, n_l, k_l, nb_l) followed by the pruned source matrix as little-endian int32. The trained L of the faithful PolyLUT recipe has the same wiring hash ([`families/faithful/L/MANIFEST.txt`](families/faithful/L/MANIFEST.txt)); `mkT.py` asserts it again. The L template contents are `ir.random_like(seed 1101)`, not the seed-7 template of the R2 flow. An RTL simulation of L (first 2,048 outputs, since elaboration alone takes 25 minutes) gave 0 mismatches for Brand and for the trained contents ([`L/simL_Brand.log`](bitpatch/results/L/simL_Brand.log), [`L/simL_T.log`](bitpatch/results/L/simL_T.log)).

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

**Learned tables use all their address bits.** [`results/table_stats.csv`](families/simplified/results/table_stats.csv): 0% constant output bits; 100% full support for k >= 8, 92 to 99.8% for k = 6, mean support 5.8 to 6.0 of 6 bits (PolyLUT-, NeuraLUT- and DWN-style models only). There is no logic for synthesis to drop, unlike the smooth R0 tables. This explains why the R0 smooth-table curve (1.14 / 1.33 / 1.77 / 2.85 for k = 6 / 8 / 10 / 12) lies above these points at k >= 10.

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

## 6. RQ3: does frequent updating help on drifting data?

### 6.1 Pilot on Binance spot trades (26 Oct): inconclusive on this data

Source: HF `Goooddy/crypto-lob-stream`, Binance spot `trades`, BTCUSDT, ETHUSDT, SOLUSDT, June to August 2026 (code and results in [`drift/pilot_trades/`](drift/pilot_trades/)). A template-compatible net (frozen connectivity and quantisers, 6-bit tables, 48 hidden units of fan-in 6, 18.4k + 1.2k table values; a float logistic regression alongside) was trained on a 7-day initial window and evaluated strictly causally over 82 live days with 3 seeds. Policies: never update, fine-tune every 1 d, 6 h, 1 h, 15 min or 5 min on the trailing 24 h (2 epochs, AdamW lr 5e-4), or retrain daily on the trailing 7 d. 17 features and a 10 s forward-return label in 3 classes (threshold = 1/3 quantile of |r| on the initial window). CIs: bootstrap over the 82 live days (2,000 resamples, shared across policies so differences are paired).

**Verdict (wording kept as inconclusive).** The pilot found no gain from updating, but it could not have shown one: the frozen model showed no decay (per-day MCC trend CIs contain 0), the 15 min and 1 h policies made identical updates because the data arrives in hourly chunks, and only about 7% of trades were retained. The statement it supports is narrow: on this dataset, with this model and one fine-tune recipe, updating gave no gain. It does not show that frequent updates fail to help on drifting data.

**Table 6.1: pooled MCC over 82 live days** (mean of 3 seeds; Delta against `never` with paired 95% CI; [`drift/pilot_trades/results/metrics_all.csv`](drift/pilot_trades/results/metrics_all.csv))

| Policy | BTCUSDT | ETHUSDT | SOLUSDT |
|---|---|---|---|
| never | 0.232 [0.217, 0.247] | 0.196 [0.184, 0.208] | 0.169 [0.153, 0.183] |
| fine-tune 1 d | 0.202 (Delta -0.030 [-0.039, -0.022]) | 0.181 (-0.015 [-0.023, -0.009]) | 0.129 (-0.040 [-0.057, -0.025]) |
| fine-tune 6 h | 0.212 (-0.020 [-0.027, -0.014]) | 0.193 (-0.003 [-0.008, +0.002]) | 0.151 (-0.018 [-0.032, -0.006]) |
| fine-tune 1 h | 0.180 (-0.052 [-0.060, -0.044]) | 0.162 (-0.034 [-0.041, -0.027]) | 0.150 (-0.019 [-0.031, -0.008]) |
| fine-tune 15 min | 0.179 (-0.053 [-0.061, -0.046]) | 0.163 (-0.033 [-0.040, -0.026]) | 0.150 (-0.019 [-0.031, -0.008]) |
| fine-tune 5 min | 0.168 (-0.064 [-0.073, -0.056]) | 0.150 (-0.046 [-0.053, -0.038]) | 0.145 (-0.025 [-0.036, -0.014]) |
| retrain daily (7 d window) | 0.176 (-0.056 [-0.072, -0.042]) | 0.153 (-0.043 [-0.057, -0.032]) | 0.131 (-0.038 [-0.053, -0.025]) |
| logistic regression, never | 0.239 (+0.007 [-0.000, +0.013]) | 0.196 (+0.000 [-0.005, +0.005]) | 0.203 (+0.034 [+0.028, +0.040]) |
| logistic regression, retrain daily | 0.206 (-0.026) | 0.182 (-0.014) | 0.150 (-0.019) |

Of 18 comparisons (6 policies x 3 assets) against `never`, 17 are significantly lower in MCC, 1 indistinguishable (ETH, 6 h), none higher; macro-F1 is significantly lower in 15 of 18 and unchanged in 3. Accuracy is the one metric that moves up with updating (+0.3 to +4.2 points at 6 h, 1 d and daily retrain, all significant) but at 1 h to 5 min it is 3 to 5 points below `never` for BTC and ETH; the accuracy changes follow the share of "flat" predictions (true flat share 61 to 70% live against 33% in the initial window), not better direction calling. A gentler fine-tune (7 d window, lr 1e-4, 1 epoch, seed 0, [`sensitivity.csv`](drift/pilot_trades/results/sensitivity.csv)) shrinks the loss (-0.003 to -0.040 MCC) but never beats `never`.

**Drift evidence** ([`drift_daily.csv`](drift/pilot_trades/results/drift_daily.csv), [`drift.png`](drift/pilot_trades/results/drift.png)). The mean KS distance of the 17 features to the initial window rises from 0.21 to 0.22 in the first half to 0.27 to 0.28 in the second (BTC 0.208 to 0.266, ETH 0.219 to 0.269, SOL 0.216 to 0.279). The daily flat-label share ranges 0.22 to 0.97 (a fixed bps threshold makes "flat" the majority as volatility falls). The never-updated model's MCC does not decay measurably:

| Asset | MCC first half | MCC second half | Trend per day [95% CI] |
|---|---|---|---|
| BTC | 0.170 | 0.169 | [-6.9e-4, +5.4e-4] |
| ETH | 0.149 | 0.145 | [-7.0e-4, +4.1e-4] |
| SOL | 0.107 | 0.095 | [-7.7e-4, +1.6e-4] |

Inputs drifted without hurting the frozen model; there is little decay to repair and fine-tuning on about 4,000 to 20,000 samples adds noise.

**Reasons the pilot cannot answer RQ3.** (1) No power to show a benefit (no frozen-model decay). (2) The data cannot test sub-hourly updates: 15 min and 1 h make the same 1,437 updates (MCC 0.179 against 0.180 for BTC), 5 min makes 2,470 to 2,476, 6 h 326, 1 d 81. (3) Weaknesses unrelated to drift: trade-only features, a last-trade-price label that includes bid-ask bounce, about 4,000 samples per day, one untuned recipe per interval, 82 days of falling volatility; the loss at short intervals is partly over-fitting to the recent window (the 1 h policy runs 1,437 fine-tunes against 81 for 1 d; train against live loss was not logged).

**Data defect found** ([`drift/klines/results/b1_screen.csv`](drift/klines/results/b1_screen.csv)). The Binance files hold about 5 contiguous minutes per hour: `trade_id` is contiguous inside a chunk and jumps by 2.2e3 to 5.8e5 between chunks, with 2,135 jumps in 2,136 hours (SOL) and 93% of trade ids missing. The dataset README states 52 to 93% volume retained; the measured retention is 7.2 to 7.6%:

| | June | July | August |
|---|---|---|---|
| README "estimated volume retained" | about 93% | about 88% | about 52% |
| Measured share of trade ids present (BTC / ETH / SOL) | 7.32 / 7.18 / 7.17% | 7.57 / 7.34 / 7.27% | 7.35 / 7.42 / 7.38% |

Every hour of every file is exactly one chunk (July: 744 hours, 744 chunks), starting at minute 52.4 and ending at minute 57.4. The flush-overwrite bug affects nearly every hour, and the dataset's hour list flags only hours narrower than this window. Consequences: about 4,050 usable samples per day (4.8% of wall-clock time), order-book features dropped (the depth files share the bug), the "mid" is the last trade price in a 1 s bar. Excluded: samples whose window [s-60 s, s+10 s] is not inside one chunk, flagged hours, and the documented 2026-07-05 20:56 to 21:40 UTC gap. Later screening ([`b1_hf_listing.txt`](drift/klines/results/b1_hf_listing.txt)): the dataset repository holds no file for the seven other venues listed in its README (Binance futures, Coinbase, OKX spot and swap, Kraken, Bybit spot and linear); `main` has 27 Binance spot parquet files and the last commit is dated 2026-09-01, so there was nothing to screen and no order-book dataset was found.

**Leakage checks.** `bars.py --selftest` corrupts every trade after a cut time (random prices x0.5 to 2, quantity x7, flipped side) and verifies all features at seconds up to the cut are bit-identical (passed again for this repository). A training sample at update time tau satisfies s + 10 < tau and lies in [tau - window, tau); label threshold, quantile edges, standardisation and connectivity come from samples before day 7 only. Not done: no permutation or shifted-label placebo, no purge between the validation day and day 7 beyond the 10 s horizon.

**GPU cost per update.** Median 57 to 80 ms per fine-tune (2 epochs on the trailing 24 h, RTX 3070 Ti, batch 256; p95 about 90 ms) and 1.0 to 1.6 s per daily retrain (SOL p95 3.3 s). Training is not the bottleneck; the FPGA Vivado patch path (8.7 to 9.0 min) is longer than the 5 min interval and uses 60 to 100% of the 15 min and 1 h intervals, and a full rebuild (40 to 74 min) cannot follow any interval below about 1 h. With `bitpatch.py` (3.2 s) the update path no longer limits any interval studied here.

### 6.2 Complete data: Binance 1 s klines (R2)

Source: `data.binance.vision` daily klines, 2024-01-01 to 2025-12-31, BTCUSDT, ETHUSDT, SOLUSDT, 1 s bars (code and results in [`drift/klines/`](drift/klines/)).

| Question | Answer on this data |
|---|---|
| Is the data complete? | Yes: 731 days per symbol, every day has exactly 86,400 rows (63,158,400 rows), no gap ([`completeness.csv`](drift/klines/results/completeness.csv), [`gaps.csv`](drift/klines/results/gaps.csv) header only). Open times are in milliseconds for 2024 and microseconds from 2025 (366 and 365 days), detected per file. Zero-trade seconds: 5.9% BTC, 15.3% ETH, 19.6% SOL (kept as rows with the previous close). |
| Does a frozen model decay? | No practical decay. BTC 10 s weekly-MCC trend -3e-6 per week, 95% CI [-3.8e-4, +3.5e-4]; the same for SOL 10 s and BTC 60 s. ETH 10 s excludes 0 (-4.2e-4 [-8.5e-4, -2e-5]) while the last four weeks score higher than the first four. MCC depends on the volatility regime (BTC: 0.196 low, 0.161 mid, 0.072 high). |
| How much headroom is there? | Small. BTC 10 s: from-scratch weekly oracle +0.0053 [0.0042, 0.0063] MCC over `never`, fine-tuned weekly oracle +0.0074 [0.0061, 0.0084] (about 2.7% of 0.273). Some policies score higher than these oracles, so they are not upper bounds. |
| Does updating help? | Small gain on BTC and ETH: every update policy beats `never` by +0.002 to +0.010 MCC with CIs excluding 0 (BTC 10 s). SOL 10 s: no policy helps (-0.002 to -0.006). |
| Do more frequent updates help more? | No. BTC 10 s gain by interval: 5 min +0.0023, 15 min +0.0046, 1 h +0.0073, 6 h +0.0103, 1 d +0.0088. The sub-hourly intervals use 4 to 12 steps per update, so interval and steps per update are confounded. |
| Primary comparison (fixed on validation) | Fine-tune every 1 h: +0.0073 [0.0063, 0.0081] MCC over `never` (BTC 10 s, 3 seeds, paired week bootstrap). |

**Protocol.** 17 features ported from the pilot; label = sign of the close-to-close log change from s to s+H, 3 classes, H = 10 s (primary) and 60 s, flat when |r| is below the 1/3 quantile of |r| on the initial window (BTC 0.259 bps at 10 s); every 5th second sampled (12,631,656 samples per symbol). Same LUT network as the pilot. Initial model trained on 2024-01-01 to 2024-01-24, early-stopped on 2024-01-25 to 2024-01-31. Recipe-tuning validation 2024-02-01 to 2024-03-31; **test 2024-04-01 to 2025-12-31 (640 days, 92 weeks)**. A block [tau, tau + interval) is scored by the model produced by the update at tau, whose training pool contains only samples with s + H < tau. Fine-tune grid per interval (8 recipes): lr {3e-4, 1e-3}, trailing window {1 d, 7 d}, replay share {0, 0.5}; steps per update fixed by interval (960 at 1 d, 240 at 6 h, 40 at 1 h, 12 at 15 min, 4 at 5 min: 40 to 48 steps per hour); full-retrain grid (4 per interval) window {14 d, 28 d} x steps {1,500, 4,000}. Oracle: per test week, models trained on that week with hour-blocked 2-fold cross-fitting. Statistics: 3 seeds, paired bootstrap over weeks (2,000 resamples), the CI covers week-to-week variation only. Baselines: logistic regression (never; retrain daily on 14 d) and `HistGradientBoostingClassifier` (never; retrain weekly on 28 d), hyper-parameters fixed a priori.

**Validation results, BTC 10 s** ([`grid_BTCUSDT_10.csv`](drift/klines/results/grid_BTCUSDT_10.csv), [`chosen_BTCUSDT_10.json`](drift/klines/results/chosen_BTCUSDT_10.json)): never 0.2746; fine-tune 1 d 0.2840, 6 h 0.2850, 1 h 0.2851, 15 min 0.2837, 5 min 0.2814; retrain daily 0.2802, weekly 0.2781, monthly 0.2755; oracle 0.2816 and 0.2849 (fine-tuned). The differences between intervals are at most 0.004 MCC, so the choice per interval is weakly determined.

**Table 6.2: policy table, BTC 10 s** (test, 3 seeds, paired week-bootstrap 95% CI; [`policy_table_BTCUSDT_10.csv`](drift/klines/results/policy_table_BTCUSDT_10.csv))

| Policy | MCC [95% CI] | Delta MCC vs never [95% CI] | Delta macro-F1 [95% CI] | Delta accuracy [95% CI] |
|---|---|---|---|---|
| never | 0.2728 [0.2634, 0.2819] | 0 | 0 | 0 |
| fine-tune 1 d | 0.2816 [0.2724, 0.2902] | +0.0088 [+0.0079, +0.0097] | +0.0024 [+0.0008, +0.0036] | +0.0073 [+0.0063, +0.0082] |
| fine-tune 6 h | 0.2831 [0.2740, 0.2917] | +0.0103 [+0.0093, +0.0112] | +0.0031 [+0.0015, +0.0043] | +0.0082 [+0.0074, +0.0092] |
| fine-tune 1 h (primary) | 0.2801 [0.2708, 0.2886] | +0.0073 [+0.0063, +0.0081] | +0.0014 [-0.0005, +0.0028] | +0.0062 [+0.0053, +0.0072] |
| fine-tune 15 min | 0.2774 [0.2681, 0.2860] | +0.0046 [+0.0035, +0.0055] | -0.0006 [-0.0027, +0.0010] | +0.0045 [+0.0035, +0.0054] |
| fine-tune 5 min | 0.2751 [0.2659, 0.2838] | +0.0023 [+0.0013, +0.0033] | -0.0021 [-0.0037, -0.0009] | +0.0030 [+0.0020, +0.0039] |
| retrain daily | 0.2793 [0.2702, 0.2880] | +0.0065 [+0.0055, +0.0075] | +0.0007 [-0.0010, +0.0020] | +0.0058 [+0.0048, +0.0067] |
| retrain weekly | 0.2783 [0.2691, 0.2868] | +0.0055 [+0.0044, +0.0064] | +0.0002 [-0.0015, +0.0015] | +0.0050 [+0.0041, +0.0060] |
| retrain monthly | 0.2763 [0.2670, 0.2850] | +0.0035 [+0.0026, +0.0044] | -0.0010 [-0.0025, +0.0002] | +0.0037 [+0.0028, +0.0046] |
| logistic regression, never | 0.2480 | -0.0248 [-0.0263, -0.0232] | -0.0127 | -0.0196 |
| logistic regression, retrain daily | 0.2660 | -0.0068 [-0.0086, -0.0051] | -0.0122 | -0.0027 |
| gradient boosting, never | 0.2757 | +0.0029 [+0.0026, +0.0033] | +0.0018 | +0.0026 |
| gradient boosting, retrain weekly | 0.2697 | -0.0031 [-0.0042, -0.0021] | -0.0046 | -0.0007 |

Reading: every LUT-network update policy has a significantly positive MCC difference on BTC 10 s (+1% to +4% relative). The best interval fixed on validation is 1 h; the largest test gain (6 h, +0.0103) is a post-hoc maximum over 11 policies and carries selection bias (validation put 6 h and 1 h within 0.0001 MCC). The gain shrinks monotonically from 6 h to 5 min; no interval shorter than 6 h beats 6 h. The never-updated gradient-boosting model (0.2757) is within 0.0029 of the LUT network; logistic regression is worse by 0.025. Per-seed spread of the paired difference: 1 h +0.0081, +0.0073, +0.0065; 6 h +0.0113, +0.0099, +0.0096; 5 min +0.0052, 0.0000, +0.0018. Figure: [`metric_vs_interval.png`](drift/klines/results/metric_vs_interval.png). Recomputing one CI from the CSV alone (`analyze.py --recompute BTCUSDT 10 ft_1h mcc`) prints MCC 0.28008, CI [0.27081, 0.28864], delta +0.00727 [+0.00626, +0.00812] (re-run for this repository).

**Decay check and regimes** ([`decay_*.csv`](drift/klines/results/), [`regime_BTCUSDT_10.csv`](drift/klines/results/regime_BTCUSDT_10.csv)):

| Asset, horizon | Weekly-MCC trend per week [95% CI] | First 4 weeks | Last 4 weeks | MCC test (pooled) |
|---|---|---|---|---|
| BTC 10 s | -3e-6 [-3.8e-4, +3.5e-4] | 0.222 | 0.284 | 0.2728 |
| ETH 10 s | -4.2e-4 [-8.5e-4, -2e-5] | 0.169 | 0.229 | 0.1743 |
| SOL 10 s | +7e-5 [-1.1e-4, +2.5e-4] | 0.136 | 0.180 | 0.1655 |
| BTC 60 s | +1.4e-4 [-1.8e-4, +4.5e-4] | 0.097 | 0.178 | 0.1634 |

Frozen BTC 10 s MCC by volatility tertile: low 0.196 [0.191, 0.201] (41% of samples), mid 0.161 (31%), high 0.072 [0.068, 0.075] (28%); ETH 0.132 / 0.116 / 0.051; SOL 0.049 / 0.047 / 0.021. Skill is lowest in high volatility on every asset, but the regime mix is roughly stable on BTC, so this does not become a decline.

**Replication on other assets and the 60 s horizon** (recipes not tuned: the BTC 10 s configurations were reused; Delta MCC vs `never` [95% CI]):

| Policy | ETH 10 s | SOL 10 s | BTC 60 s |
|---|---|---|---|
| never (MCC) | 0.1743 | 0.1655 | 0.1634 |
| fine-tune 1 d | +0.0079 [+0.0062, +0.0097] | -0.0015 [-0.0040, +0.0008] | +0.0056 [+0.0038, +0.0071] |
| fine-tune 1 h | +0.0063 [+0.0043, +0.0082] | -0.0022 [-0.0051, +0.0004] | +0.0034 [+0.0017, +0.0048] |
| fine-tune 15 min | +0.0044 [+0.0024, +0.0062] | -0.0035 [-0.0066, -0.0008] | not run |
| retrain weekly | +0.0047 [+0.0026, +0.0067] | -0.0060 [-0.0088, -0.0035] | not run |
| oracle (fine-tuned) | +0.0084 [+0.0065, +0.0100] | -0.0041 [-0.0073, -0.0014] | +0.0072 [+0.0049, +0.0091] |
| placebo (accumulating) | -0.0921 [-0.0988, -0.0857] | -0.0758 [-0.0893, -0.0653] | -0.0532 [-0.0605, -0.0472] |

On SOL the oracle is itself below `never`: with these recipes there is no headroom and the sign of the update gain is zero or negative. ETH 60 s and SOL 60 s ran only `never` and the baselines.

**Placebo.** Labels shuffled within each update's training window, updates accumulating (1 h policy, validation-best): BTC 10 s **-0.1359 [-0.1472, -0.1263]**, ETH -0.0921, SOL -0.0758, BTC 60 s -0.0532. The plan expected a gain "about 0"; fine-tuning on random labels for 15,360 updates degrades the model by 0.14 MCC, so the placebo shows the absence of a positive spurious gain (no leakage-like improvement) and gives no zero-gain reference. A placebo whose every update restarts from the initial tables gives **+0.0028 [0.0022, 0.0033]**, about 40% of the 1 h gain; a likely cause is class-prior recalibration (shuffled labels still carry the recent label marginal, flat share 37.7% in the test period against 33% initially), not isolated by a bias-only update. The placebo cannot detect a look-ahead in the training-pool bound (shuffling destroys label information in the pool as well); that is checked by the invariance selftest.

**Overfitting log** ([`overfit_BTCUSDT_10.csv`](drift/klines/results/overfit_BTCUSDT_10.csv)): train loss on the update's last 4 steps against the live loss of the next block, BTC 10 s: 1 d gap +0.0051 (640 updates), 6 h +0.0003 (2,560), 1 h +0.0095 (15,360), 15 min +0.0078 (61,440), 5 min -0.0007 (184,320), daily retrain +0.0025. The gaps are small; the live loss of every update policy is below that of `never` (0.9614 on test).

**Leakage checks.** `feat.py --selftest`: corrupting every input after a cut leaves all features at or before the cut bit-identical and changes later ones; a label depends on bars s..s+H only; threshold, quantiser edges and standardisation computed from the initial window do not change when later data is corrupted. `walk.py --selftest` (CPU, synthetic market, about 30 s): a full walk-forward (fine-tune, full retrain, placebo) is run twice, once on clean data and once with all prices after time T replaced; the predictions of all 94,401 samples scored by a block starting at or before T are identical and later ones differ (the test has power); a deliberately injected 2-day look-ahead makes the check fail; oracle folds are hour-disjoint and purged; the CUDA-graph step equals the eager step (max table difference 0). Both selftests were re-run for this repository and pass. `walk.py` asserts for every update that the last training sample satisfies s + H < tau. No choice used test data: recipes and the primary policy were fixed on 2024-02 to 2024-03; the only test-period runs before the choice were `never` and the baselines. Two additions were made during the work (`oracle_ft`, chosen on validation, and the `placeboreset` diagnostic, designed after seeing a test result); neither changes a policy configuration. Not covered: deployment latency (a model is assumed available at tau) and seed dependence of the CIs beyond the week bootstrap.

**Deviations.** Samples every 5th second (keeps a 184,320-block 5 min run feasible); initial window train days 1 to 24, validation 25 to 31; steps per update fixed by interval (confounds interval and steps per update, not tested against a larger budget); ETH 10 s, SOL 10 s and BTC 60 s use the BTC 10 s recipes without own validation grids and only a subset of policies; the placebo shuffles over the whole training window; wall times in `testrun_*.csv` are not benchmarks (up to 6 processes shared one GPU). Raw data (about 7 GB) and features (about 3 GB) stay outside the repository in `~/data/binance_1s/`.

The R1 RQ3 claims stay worded as **inconclusive on this data**; R2 gives a small positive result on two of three assets and no case for sub-hourly updating, and says nothing about whether the application that motivates updates exists.

### 6.3 Network traffic: CESNET-QUIC22 and CESNET-TLS-Year22

Code and results are in [`drift/cesnet/`](drift/cesnet/): [`results_quic22/`](drift/cesnet/results_quic22/) and [`logs_quic22/`](drift/cesnet/logs_quic22/) for CESNET-QUIC22, [`results_tls/`](drift/cesnet/results_tls/) and [`logs_tls/`](drift/cesnet/logs_tls/) for CESNET-TLS-Year22. The check asks three questions of a traffic classifier: is a LUT network accurate enough to be useful, does a frozen model lose accuracy over time, and does a model trained on recent data recover it.

| Question | CESNET-QUIC22 (three weeks) | CESNET-TLS-Year22 (twelve months) |
|---|---|---|
| Is a LUT network useful? | Yes: balanced accuracy 0.706 (`poly_s`) against 0.787 for a float MLP; 0.750 (`poly_L`) against 0.779 | Yes: 0.815 against 0.904; 0.933 against 0.949 |
| Does a frozen model decay? | No update need: one step between 1 and 8 November, flat afterwards | Yes: the January `poly_s` model loses 0.251 [0.244, 0.258] by December, `poly_L` 0.104 [0.097, 0.110] |
| Does retraining recover? | No consistent effect (-0.007 and +0.011) | Yes: the November model beats the January model on December by 0.241 [0.238, 0.245] (`poly_s`) and 0.111 [0.108, 0.115] (`poly_L`) |

**Data.** Two public datasets of flow records with packet sequences from ISP backbone lines of CESNET, labelled with the web service (CC BY 4.0). CESNET-QUIC22 (Luxemburk et al., Data in Brief 2023; `luxemburk2023` in [`related/refs.bib`](related/refs.bib)) comes from the CESNET2 network; Zenodo record 7963302 (version 2 of DOI 10.5281/zenodo.7409923) was read for the four Tuesdays 1, 8, 15 and 22 November 2022. CESNET-TLS-Year22 (Hynek et al., Scientific Data 2024; `hynek2024`) comes from the CESNET3 network (as stated in its paper); Zenodo record 10608607 was read for the second Tuesday of each month of 2022, except December, where 13 December is empty in the archive and 6 December was used (12 days). [`fetch.py`](drift/cesnet/fetch.py) ran as a Slurm job on a cluster node and streamed one day's flow file out of the remote zip by HTTP range requests (the 21 GB and 30 GB archives were not downloaded). Each row was kept with probability 400,000 over the day's saved flows, with a generator seeded by the day, which left 398,828 to 401,032 flows per day ([`logs_quic22/prep.log`](drift/cesnet/logs_quic22/prep.log), [`logs_tls/prep.log`](drift/cesnet/logs_tls/prep.log)). The rows seen equalled the total in the dataset's statistics file on every day (per-day `meta.json` files, kept with the raw data outside the repository). IP addresses, ports, ASN, SNI, user agent and JA3 fields were dropped while reading and never stored.

**Features and classes** ([`prep.py`](drift/cesnet/prep.py)). Variant `early10`: signed payload size and log1p inter-packet time of the first 10 packets (20 features), classes the 10 most frequent services of the first day. Variant `Lcompat`: the same two values for the first 8 packets (16 features) and the 5 most frequent services, which is the interface of the large template L (16 inputs of 3 bits, 5 outputs). The task is closed world: flows of other services and the background label are dropped. Features are standardised with the mean and standard deviation of the first day's training split on every day; each day is split 80/10/10 (train, validation, test) before the closed-world drop. Flows shorter than the window are zero padded: 1.3 to 2.2% of the `early10` flows of CESNET-QUIC22 and 27 to 35% of those of CESNET-TLS-Year22 ([`class_shares.csv`](drift/cesnet/results_tls/class_shares.csv), column `frac_padded`). Classes of CESNET-TLS-Year22: google-ads, appnexus, google-www, facebook-graph, snapchat (both variants), plus office365, microsoft-update, rubiconproject, teams and outlook (`early10` only). Classes of CESNET-QUIC22: instagram, facebook-media, facebook-graph, facebook-web, google-services (both), plus youtube, google-www, google-play, discord and google-gstatic.

**Models** ([`train.py`](drift/cesnet/train.py)). `poly_s` uses the PolyLUT JSC-M Lite recipe of section 5.4 (hidden 64/32, 3-bit activations, fan-in 4, degree 6) on `early10`: 14,592 table LUT6 after pruning to 45/21/10 neurons ([`luts.csv`](drift/cesnet/results_tls/luts.csv)). `poly_L` is `polylut_L` (hidden 256/128/64, wiring seed 11) on `Lcompat`: 45,632 table LUT6, pruned to 156/57/18/5 neurons. `train.py` asserts that the wiring hash of every `poly_L` model equals that of [`bitpatch/L/arch.json`](bitpatch/L/arch.json), and the check passed for all 16 `poly_L` models (4 + 12), so their tables fit the routed L template and could be written by `bitpatch.py` without a new build. No traffic model was written into a bitstream or run on the card. A float ReLU MLP (256/128) on both variants serves as an accuracy reference. Recipe: AdamW (lr 1e-3, betas 0.5/0.999), cosine warm restarts with T0 = 10 epochs, batch 1024, 100 epochs (the official recipe runs 1,000), seed 1697, checkpoint at the best validation accuracy. One model per variant, model type and day: 16 trainings for CESNET-QUIC22 and 48 for CESNET-TLS-Year22. LUT models are scored through the integer golden model; float and integer predictions agree on 100% of the validation flows in all 32 LUT-model runs.

**Metric and decision rule** ([`evaluate.py`](drift/cesnet/evaluate.py); the rule was fixed before any full result was seen). The score is balanced accuracy (mean per-class recall). Both datasets store a per-service sample of the traffic (the CESNET-QUIC22 statistics list seen and saved flows per service; the CESNET-TLS-Year22 paper describes per-service sampling ratios), so class shares differ between days by construction, and plain accuracy would mix that sampling into the drift; in CESNET-TLS-Year22 `early10`, google-ads makes up 12 to 24% of a day. Plain accuracy is in [`acc_matrix.csv`](drift/cesnet/results_tls/acc_matrix.csv) alongside. A model trained on day i is scored on its own 10% test split (j = i) and on the whole of every later day j. Confidence intervals come from 1,000 bootstrap resamples within each class (paired when two models are scored on the same flows, unpaired otherwise). Criteria: **useful** if the LUT model's same-day score is at least the float MLP's minus 0.10 and at least chance plus 0.20; **drifts** if the first-day model loses at least 0.02 between its test split and the last day with a CI excluding 0; **recovers** if, on the last day, the model of the previous sampled day beats the first-day model by at least 0.01 with a CI excluding 0.

**Table 6.3: decision, balanced accuracy** ([`logs_quic22/evaluate.log`](drift/cesnet/logs_quic22/evaluate.log), [`logs_tls/evaluate.log`](drift/cesnet/logs_tls/evaluate.log), [`results_tls/bootstrap.csv`](drift/cesnet/results_tls/bootstrap.csv))

| Dataset, variant, LUT model | LUT, first day | Float MLP, first day | Loss of the first-day model by the last day [95% CI] | Previous-day model minus first-day model on the last day [95% CI] | Criteria met |
|---|---|---|---|---|---|
| QUIC22, `early10`, `poly_s` | 0.706 | 0.787 | 0.022 [0.015, 0.029] | -0.007 [-0.009, -0.005] | useful, drifts; does not recover |
| QUIC22, `Lcompat`, `poly_L` | 0.750 | 0.779 | 0.010 [0.003, 0.018] | +0.011 [+0.008, +0.013] | useful; no drift |
| TLS-Year22, `early10`, `poly_s` | 0.815 | 0.904 | 0.251 [0.244, 0.258] | +0.241 [+0.238, +0.245] | all three |
| TLS-Year22, `Lcompat`, `poly_L` | 0.933 | 0.949 | 0.104 [0.097, 0.110] | +0.111 [+0.108, +0.115] | all three |

First, previous and last days: 1, 15 and 22 November 2022 (QUIC22); 11 January, 8 November and 6 December 2022 (TLS-Year22). Chance is 0.10 (`early10`) and 0.20 (`Lcompat`).

**CESNET-QUIC22.** The `poly_s` drift criterion is met narrowly (0.022 against the 0.02 threshold), but the loss is one step: the 1 November model scores 0.706 on its own test split and 0.684 on each of the three later days, and models trained on the later days score 0.676 to 0.690 on their own day, so the later days are harder for every model rather than moving away from the first. Retraining differences have both signs (-0.013 to +0.011 over the four comparisons in [`results_quic22/bootstrap.csv`](drift/cesnet/results_quic22/bootstrap.csv)). Three weeks of this data give no update need.

**CESNET-TLS-Year22: drift matrix.** Table 6.4 shows selected cells; the full matrix (all train and test months, both variants, both model types, plain and balanced accuracy) is in [`results_tls/acc_matrix.csv`](drift/cesnet/results_tls/acc_matrix.csv).

**Table 6.4: balanced accuracy by training month (rows) and test month (columns), CESNET-TLS-Year22** (own month = the model's held-out test split; "-" = test month not after the training month)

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

- **A step between March and April.** Every model trained in January to March falls by 0.20 to 0.30 from March to April (`poly_s`). The float MLP falls in the same way (January model 0.897 on March, 0.642 on April), so the change lies in the data and affects LUT and float models alike. The step is concentrated in three Microsoft services: the January `poly_s` model's recall on teams, office365 and outlook goes from 0.62, 0.67 and 0.65 on its own test split to 0.04, 0.16 and 0.40 in April, and stays low for the rest of the year ([`results_tls/per_class.csv`](drift/cesnet/results_tls/per_class.csv)). `Lcompat` has none of these classes, which is consistent with its smaller April step (`poly_L` January model 0.905 to 0.821). The cause of the April change was not established; the data show which classes change, not why.
- **A smaller step between September and October** (for example the April model 0.735 to 0.706, the September model 0.865 to 0.801).
- **Gradual decay.** Models trained from April to November lose 0.065 to 0.189 between their own test split and December (`poly_s`; float MLP 0.057 to 0.152).
- **Retraining recovers.** Models trained in later months score 0.810 to 0.870 on their own month (`poly_s`, February to December). From May on, the model of the previous sampled month beats the January model on the next month by 0.166 to 0.242 (`poly_s`); in April the March model scores 0.036 below the January model, as both predate the step. For `poly_L` the previous-month model beats the January model by 0.006 to 0.111 in every month except September, where the August model scores 0.044 lower.
- **Class shares move** between months (google-ads 12 to 24% of the `early10` flows; [`results_tls/class_shares.csv`](drift/cesnet/results_tls/class_shares.csv)), which balanced accuracy removes from the scores.

**Caveats.** One seed per training, and the bootstrap intervals cover flow sampling only, not training variation. 100 of the official 1,000 epochs; the best validation epoch is in the last five epochs for 46 of the 64 models (range 35 to 99), so the models may be under-trained. One day per month, about 400,000 flows per day before the closed-world drop. Closed world with the classes of the first day; labels are the datasets' own. The decision thresholds are arbitrary, though fixed in advance. The cause of the April step is unknown.

**What this shows.** A traffic classifier deployed on this data needs new models over a year, and LUT networks reach 0.016 (`poly_L`) to 0.089 (`poly_s`) below a float MLP on it. The drift is visible at monthly sampling; the data do not show that an update must reach the device within seconds rather than through an overnight rebuild, and no application requirement for update time follows from it.

## 7. Related work

All entries were looked up by fetching the page named in [`related/refs_checked.csv`](related/refs_checked.csv) (arXiv abstract page, Crossref record of the DOI, publisher or AMD documentation page, or the official repository) on 2026-11-01; [`related/refs.bib`](related/refs.bib) holds the same entries. The two CESNET dataset papers of section 6.3 were added on 2026-11-13 after checking title, authors, venue, year and DOI on their PubMed Central pages. Of the 32 entries checked on 2026-11-01, 30 have a fetched primary or record page and 2 (`xapp290`, `goren2013`) only a record (title, authors, venue). Statements about other works rest on the fetched abstract, README or text.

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
| Update-time requirement | No application was identified that needs an update within seconds. RQ3 gives a small gain on cryptocurrency data, none at sub-hourly intervals (sections 6.1, 6.2), and drift over months on ISP traffic (section 6.3); neither sets a required update time. |

**Further open technical points:** the cause of the FFFF rule (section 4.6); whether the difference-bitstream padding is needed and whether shorter padding loads; the `swap_diff_viv` and `L_random_A` card runs; D4 for `L` with the cross-neuron RAM64M8, and any RAM64M8 or CFGLUT5 kernel on the card (only the inferred-LUTRAM `poly_w10` kernel ran); loading a Vivado-written difference stream; bitman execution; the byteman whole-image mismatch cause and acceptance of its streams; the cause of the higher KANELE CERNBox ratio (1.33) and of FF growth at k = 12; sparse (non-dense) templates; maps for other devices (a map takes about 30 Vivado runs per template); HGQ-LUT and TreeLUT; larger kernels (the largest here is L, 45,632 table LUT6, against multi-hour published flows); the cause of the April 2022 change in the CESNET-TLS-Year22 Microsoft classes (section 6.3).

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
- The traffic study (section 6.3) uses one seed per training, 100 of the official 1,000 epochs, one sampled day per month and a closed world of the first day's top services; its intervals cover flow sampling only. No traffic model was written into a bitstream or run on the card.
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

**A.4 Frame ECC.** Words 45 and 46[15:0] of every frame hold four interleaved 12-bit check fields: bit 4j+L of word 45 (j = 0..7) and of word 46 (j = 0..3) for lane L = 0..3. Lane L protects the data bits whose index in the frame is congruent to L modulo 4. The change of the check bits caused by a change of data bits is linear (XOR over GF(2)); the 12-bit column of every LUT data position was solved from the training streams with 0 inconsistent equations (15,840 and 60,000 lane fields checked; [`learn_t3.log`](bitpatch/results/learn_t3.log), [`learn_cbt1.log`](bitpatch/results/learn_cbt1.log)). Flipping 32 aligned bits of one word leaves the ECC unchanged, which is why the first code run changed no ECC bit.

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
| MCC | multi-class Matthews correlation coefficient |
| balanced accuracy | mean of the per-class recalls; equal to accuracy when all classes are equally frequent (section 6.3) |
| `early10`, `Lcompat` | traffic feature variants of section 6.3: first 10 packets, 20 features, 10 services; first 8 packets, 16 features, 5 services (the input and output interface of L) |
| `poly_s`, `poly_L` | LUT models of section 6.3: the PolyLUT JSC-M Lite recipe (14,592 table LUT6) and `polylut_L` (the architecture of L, 45,632 table LUT6) |
| t3, cbt1, L | the OpenML, CERNBox and large routed U50 templates |
| A, Brand, Bpert, Brand2, H20, HA to HC, V1 to V4, T | content sets (trained model; template random contents; perturbed; second random; held-out generated sets; trained L) |
| R0 to R3 | project phases that produced the evidence (feasibility, hardware and pilot, Vivado-free updates and families, faithful ports and baselines). They survive only in cluster directory names (`~/lutnn_r0` to `~/lutnn_r3`) and in a few log contents. |

## Appendix C: background carried over from the proposal and literature survey

The following facts come from the original project proposal (in [`reports/`](reports/)) and the literature survey made before the experiments. They are background, not results of this repository, and the sources are not stored here (the arXiv identifiers and venues are in [`related/refs.bib`](related/refs.bib) where they were verified).

**Proposal.** Title: Fast-Updatable LUT Neural Networks for Low-Latency Inference on Drifting Data. Approach: (1) a fixed template with content-independent LUT decomposition; (2) a fast update flow (fine-tune on a GPU, regenerate truth tables, write them into the routed design, regenerate the bitstream); (3) template-aware training (RQ2); (4) an HLS streaming feature engine for limit-order-book features feeding the LUT network. Listed baselines: full Vivado re-implementation, LUTRAM tables, an hls4ml MLP, a frozen model, DeepLOB in software. Listed risks: large template overhead, LUT rewriting may not work smoothly on the device, frequent retraining may not help, data limitations. This repository covers (1), (2) with three update mechanisms, the LUTRAM/CFGLUT5 baselines and RQ0, RQ1, RQ3; (3), (4) and the hls4ml/DeepLOB baselines were not done.

**Update-latency spectrum used to frame RQ1.** Tier 0 full re-synthesis (hours); tier 1 Vivado `set_property INIT` on the routed checkpoint (minutes; measured 8.7 to 9.0 min, section 4.1); tier 2 direct bitstream patching (seconds; measured 2 to 8 s, section 4.4); tier 3 partial reconfiguration of the affected frames through ICAP (estimated 0.1 to 1 ms for about 5k LUTs; not measured, the board is reachable only through XRT xclbin loads of 2.4 to 4.0 s); tier 4 runtime-writable LUTs (LUTRAM, CFGLUT5; measured 0.85 us to 1.4 ms in cycle counts and 0.341 ms on the card, section 4.8).

**The "2.5 hours" figure.** From Lou, Wu, Leong (IEEE TCAD 2026, arXiv 2601.09773), Table IX: one PolyLUT (D = 2) MNIST model, Vivado 2020.1, xcvu9p-flgb2104-2-i, out-of-context: connectivity search 2.6 h, LUT-DNN training 3.9 h, RTL generation 1.4 h, synthesis plus place and route 2.5 h. It is a single example on a large model and does not generalise; the measured baselines of this repository are 49.7 min (OpenML) and 89.1 min (L).

**Datasets considered.** Binance L2 and trades from HF `Goooddy/crypto-lob-stream` (monthly files; v1 pipeline flush bug in June to August 2026, measured retention 7.2 to 7.6%, section 6.1; a 43-minute capture gap on 2026-07-05; no order IDs, so no L3 dynamics) and the Binance public archive klines (used for the final RQ3 work); the LOBSTER sample (one trading day, 2012-06-21, message level, not usable for multi-day drift); FI-2010 (pre-processed features, not raw events); UNSW-NB15 and jet substructure tagging (hls4ml LHC jet dataset, CERNBox and OpenML versions; the OpenML version was used for the cost study).

**Order-book background.** LOBCAST (15 deep LOB models, all with a significant drop on new data), Briola et al. (high forecasting accuracy does not necessarily mean actionable signals) and Sirignano and Cont (a universal and stationary price-formation mechanism, remarkably stable out-of-sample accuracy) give a two-sided prior on drift; RQ3 was framed as a question whose answer, either way, is reportable. For a crypto venue reached over the internet, network round trips are milliseconds, so nanosecond inference is not economically decisive there; the venue was used as a drift testbed only.

**Corrections of the proposal found during the survey.** Reference 7 is Lou, Wu, Leong (TCAD 2026); KANELE's future-work sentence on hot-swapping edge tables is the stated gap; CFGLUT5 and TreeLUT were added as baselines; the HGQ-LUT best-paper claim rests on secondary sources only; T-KAN is a single-author student-journal paper and was cited lightly; for RQ2, constraining training to a smaller template largely means narrow tables, which several published families already use for other reasons, so a distinct angle is needed; every paper uses xcvu9p or xcvu13p out-of-context while the board available here is the U50.
