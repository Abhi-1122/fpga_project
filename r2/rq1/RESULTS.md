# Track C: cost of updatability across LUT-network families (RQ1), Alveo U50 part, Vivado 2025.1

Date: 1 Nov 2026. Part `xcu50-fsvh2104-2-e`, out-of-context, clock target 3.333 ns (300 MHz, the CP1 kernel clock). Everything ran through Slurm (`-A cs2401 -p debug -x node04,node05`). No card, no grader, no gate was used. Cluster work directory `~/lutnn_r2/rq1`; scripts, reports and logs are in this directory.

## 1. Summary

- 16 models (KANELE x2, PolyLUT-style x6, NeuraLUT-style x6, DWN x2) were built twice (trained constants, and content-independent template patched to the trained contents), placed and routed, and simulated post-route.
- **RQ0 across families holds:** 0 mismatches against the Python integer golden model for every model, on 10,000 (CERNBox) or 15,000 (all others) input vectors, for the trained netlist, the dense-random template, and the patched template. The patch changed no net route and no cell location or BEL in any model (`check_patch.txt`).
- **Area cost (template LUTs / trained LUTs, dead neurons removed from both):** 1.00 to 1.02 at k = 6, 1.03 to 1.06 at k = 6/7 and 8, 1.12 to 1.13 at k = 10, 1.16 to 1.22 at k = 12 (2-bit inputs), 1.26 to 1.30 at k = 12 (3-bit inputs), 1.33 for the k = 8 CERNBox KANELE model. This lies below the R0 smooth-table curve (1.14 / 1.33 / 1.77 / 2.85 for k = 6 / 8 / 10 / 12) at k >= 10.
- **Timing cost:** at the 3.333 ns target all designs meet timing with 0.29 to 2.7 ns slack and the template-minus-trained WNS ranges from -0.75 to +0.78 ns with no consistent sign (placement noise). At a 1.0 ns target (4 models) the difference is -0.07 to +0.05 ns, i.e. the template costs no measurable Fmax.
- Without removing neurons that cannot reach an output, the template is much larger (2.4 to 3.6x at k = 6, 1.7x at k = 8, 1.4 to 2.2x at k = 10 to 12 for PolyLUT/NeuraLUT), because synthesis deletes dead logic in the trained netlist while `DONT_TOUCH` cells keep it in the template. Connectivity is fixed at template time, so the dead set is known then and the generator can omit those cells; this is what the primary table does.
- Accuracy: KANELE OpenML 75.95% (published 76.0%) and 3-bit-input PolyLUT/NeuraLUT-style models 72.6 to 72.9% (published 72% class) are in range. The 2-bit-input models (64.5 to 66.9%) and the DWN models (71.8 and 72.3%, published 74.0 to 75.6% at similar size) are **below published numbers** (section 3).
- C5 (clean build timings): section 9.

## 2. What was built

### 2.1 Data and models

- **Dataset:** OpenML `hls4ml_lhc_jets_hlf` (id 42468, 830,000 jets, 16 features, 5 classes), the same data as R0's KANELE OpenML model. The R0 generator output (`r0/lutnn/gen_openml`) does not store the dataset; the standardised community split (664,000 train / 166,000 test) was taken from the KANELE repository (`benchmarks/JSC_OpenML/data/*.npy`, github.com/duchstf/KANELE) by `get_data.sh` (`sklearn.fetch_openml` was started first but stalled). A validation split (last 10% of a fixed permutation of train, 66,400 jets) was cut by `jsc.py`. **All choices (epochs, tau, architecture picks) used the validation split only; the test split was evaluated once per model at the end, through the integer golden model.**
- **KANELE** (`kan_openml`, `kan_cernbox`): the pretrained models shipped in the KANELE repository, run through `r0/lutnn/gen_kanele.py` exactly as in R0 (`kan_openml`: regenerated from the repository firmware; `patch_A.txt` is byte-identical to `r0/lutnn/gen_openml/patch_A.txt`; `kan_cernbox`: the R0 `gen_cernbox` output copied). Trained netlist = original KANELE RTL with xpm distributed-ROM tables from `memA`; template = R0 template RTL with dense random (`Brand`) contents, patched to model A. No retraining.
- **PolyLUT-style** (`train_fams.py poly`): each neuron has F random inputs of beta bits (fixed random connectivity), a degree-2 polynomial over the F input values (all monomials up to degree 2), batch norm, then a 4-bit (hidden layers: beta-bit) quantiser with a straight-through estimator. Enumerated over all 2^(F*beta) input codes into a table. Layers 64-32-5 neurons. This is a minimal re-implementation, not the PolyLUT code (degree 2, not the degree 6 of the published JSC-M Lite).
- **NeuraLUT-style** (`train_fams.py neura`): same wiring and quantisers, but each neuron is a small MLP over its F input values (F -> 8 -> 8 -> 1, ReLU, plus a linear skip from the inputs), enumerated into a table. This is a simplified NeuraLUT (published: sub-network depth L = 4, skip S = 2, width N = 8 or 16).
- **DWN-style** (`train_fams.py dwn`): thermometer-encoded inputs (T thresholds per feature at training-split quantiles), layers of LUT6 nodes with fixed random connectivity, tables trained with the extended-finite-difference gradient (Bacellar et al. 2024) and a per-class popcount (inside the circuit) as the score. No learnable mapping, which the published DWN has.
- Table width k = F x beta: 6 (F=3, beta=2; F=2, beta=3), 8, 10, 12 (F=6, beta=2; F=4, beta=3). Two sizes per family where sensible: two beta settings at k = 6 and 12 for PolyLUT/NeuraLUT, two sizes for DWN (`dwn_sm`: T=4, 128-50 nodes; `dwn_md1`: T=8, 400-100 nodes, tau 4).
- **HGQ-LUT:** out of scope. It maps onto none of the rows exactly (its tables are produced from heterogeneous per-weight quantised arithmetic, not one table per fixed-fan-in neuron).
- 30 epochs (40 for `dwn_md1`), one seed, Adam with one-cycle schedule; training logs in `logs/train/`.

### 2.2 Golden model equals hardware

`ir.py` holds one integer representation: per neuron a source list (which previous output bits form the address) and a table of integer words. The same arrays are (a) executed by `golden_bits`, (b) emitted as the trained-netlist ROM `case` statements, (c) expanded into `LUT6 INIT` values for the template patch file. Nothing is recomputed from floats after enumeration. `selftest.py` checks that the vectorised golden equals a naive per-sample loop and that the patch-file INIT strings re-expand to the table arrays. For KANELE the golden is `kanele.py` (integer sums of the `mem` tables with the same saturation as `KAN.vhd`); the same mem files feed the hardware. The float network and the integer golden agree on 100% of validation predictions for all PolyLUT/NeuraLUT/DWN models (`float_int_agreement_val` in `results/train/*.json`).

Interface: the circuit takes already-quantised input codes (quantiser or thermometer encoder on the host, as in all four published flows) and outputs the last layer's integer words (PolyLUT/NeuraLUT: 5 x 4 bits; KANELE: 5 x 6 bits; DWN: 5 popcounts). The class decision (argmax, ties to lowest index) is taken outside the circuit; the reported accuracy uses that rule on the golden outputs.

## 3. Accuracy against published JSC numbers

Test split, integer golden model. Published numbers are quoted from the papers (arXiv 2309.02334 Table IV, 2403.00849 Table III, 2410.11112 Table 2, 2512.12850 Table 3).

| model | test acc % | published (family, model) | gap | verdict |
|---|---|---|---|---|
| kan_openml | 75.95 | KANELE OpenML 76.0 (checkpoint file name: 0.7596) | -0.05 | matches. The port of the input quantiser (brevitas absent) yields 126,075 correct of 166,000, 20 fewer than the checkpoint's recorded value. The KANELE script evaluates on the test split, so this is not a clean held-out number. |
| kan_cernbox | not measured | KANELE CERNBox 75.1 | n/a | different dataset (CERNBox JSC); not obtained, so only random vectors were simulated |
| poly_w12b3 | 72.64 | PolyLUT JSC-M Lite 72 (64-32-5, beta 3, F 4, degree 6) | +0.6 | in range (same layer sizes, F and beta; degree 2 here) |
| neura_w12b3 | 72.90 | NeuraLUT JSC-2L 72 (beta 4, F 3) | +0.9 | in range, but the architecture differs (see 2.1) |
| poly_w6b3, neura_w6b3 | 66.84, 67.74 | none (k = 6 is far smaller than any published PolyLUT/NeuraLUT JSC model) | n/a | not comparable |
| poly_w6 .. poly_w12, neura_w6 .. neura_w12 (beta 2) | 64.52 to 66.93 | PolyLUT/NeuraLUT 72 to 75 | **-5 to -8** | **far below published**. These are width points, built with 2-bit inputs and a 4-bit output, not accuracy-tuned. They exist to measure the cost curve; they are not claimed as competitive models. |
| dwn_sm | 71.81 | DWN sm 71.1 (20 LUT) and 74.0 (110 LUT) | | similar to the smaller published model, 2 points below the larger one |
| dwn_md1 | 72.27 | DWN md 75.6 (720 LUT), sm 74.0 | **-2 to -3** | **below published**. Likely causes (not tested): no learnable mapping, 40 epochs, one seed, thermometer thresholds at quantiles rather than the published distributive encoding. |

Model selection on validation only: `dwn_md1` was chosen over `dwn_md2` (T=6, 300-100, val 72.19%) and `dwn_sm` (val 72.20%) by validation accuracy (72.44%); earlier exploratory runs (`dwn_a/b/c`, `p_f3b2`, `p_h3`, `p_f6`, `p_f4b3`) and their validation accuracies are in `logs/train/`. Test accuracy was not looked at during these choices (test accuracy is printed at the end of each run and was read only after all architectures were fixed).

## 4. Hardware flow, identical for trained and template

Both netlists of one model come from the same IR, the same top-level wrapper and the same Vivado script (`build.tcl`):

- `create_project -in_memory -part xcu50-fsvh2104-2-e`, `synth_design -top top -mode out_of_context -directive PerformanceOptimized`, `create_clock -period 3.333 [get_ports clk]`, `opt_design`, `place_design`, `route_design`, `phys_opt_design`, then `write_checkpoint`, `report_utilization`, `report_timing_summary`, `write_verilog -mode funcsim`.
- The clock is created after `synth_design`, so synthesis ran without a timing constraint in both modes; implementation (opt, place, route, phys_opt) is timing-driven. The flow is identical for trained and template builds apart from the two template additions above, so the comparison is symmetric. `-no_lc` can only add LUTs to the template, which makes the reported ratios conservative.
- **I/O registering (same in both):** `top` = input register bank `v0`, then per neuron an output register (`always @(posedge clk) q <= t`), so one register stage per layer; DWN adds one popcount register; the outputs are not registered further. For KANELE `top` is a wrapper (input register) around the KANELE core, identical for trained and template, whose internal pipeline is the original one (latency 8 including the wrapper register). Latency equals 1 + layers (+1 for popcount) for the other families.
- **Trained:** PolyLUT/NeuraLUT/DWN tables are Verilog `case` ROMs (`(* rom_style = "distributed" *)`) with the trained constants; Vivado may optimise freely (default LUT combining on). KANELE trained = original RTL with xpm ROMs.
- **Template:** one explicit `LUT6` per table bit and 64-entry slice (`DONT_TOUCH`), `MUXF7`/`MUXF8` for k > 6 (256-entry blocks) and a fixed LUT mux tree above k = 8 (same generator style as R0 `tmpl.py`), `synth_design -no_lc` (LUT combining off), `LOCK_PINS I0:A1 ... I5:A6` on every table LUT, **dense random contents** (seeded; the same seed gives the same template for PolyLUT and NeuraLUT models of equal F, beta), then `patch.tcl` sets `INIT` on the routed checkpoint (781 to 19,712 LUT6 depending on the model), re-reports route status and timing, reads every `INIT` back, and writes the post-patch netlist.
- **Differences that remain between the two builds:** the template build needs `-no_lc`, `LOCK_PINS` and `DONT_TOUCH`; the trained build has none of them. These are the cost being measured. R0 used `-retiming` for both; it was omitted here for both.
- **Dead neurons:** `ir.prune` removes neurons that cannot reach an output (the fixed random connectivity leaves some first-layer and second-layer neurons unused), from **both** netlists, and `mk_model.py` asserts that the pruned golden equals the unpruned golden on all vectors. The unpruned flow is reported as a supplement (section 7). For KANELE the original RTL has no unused tables.
- **Slack at 3.333 ns is not Fmax.** Placement stops optimising once timing is met, so WNS differences at this relaxed target measure noise plus some slack. A 1.0 ns supplement (section 6) covers four models.

## 5. Per-model results (primary: dead neurons pruned in both netlists, clock 3.333 ns)

`results_pr/summary.csv` (all columns). WNS values are Vivado `report_timing_summary` of the routed trained checkpoint and of the **patched** template checkpoint. Simulation mismatches are the patched template netlist against the golden of the trained contents (post-route functional netlist, `xsim`).

| model | family | k | architecture | test acc % | trained LUT | template LUT | ratio | WNS trained ns | WNS template patched ns | dWNS ns | sim mismatches |
|---|---|---|---|---|---|---|---|---|---|---|---|
| kan_openml | kanele | 6 / 7 | 16-8-5, 6/7/6-bit, 83 tables (pretrained) | 75.95 | 1205 | 1282 | 1.064 | 1.79 | 1.042 | -0.748 | 0/15000 |
| kan_cernbox | kanele | 8 | 16-12-5, 8/8/6-bit, 184 tables (pretrained) | n/a | 4960 | 6597 | 1.330 | 0.906 | 1.686 | +0.780 | 0/10000 |
| poly_w6 | poly | 6 | F=3, beta=2, hidden [64, 32], 5 outputs, 4-bit layer outputs, degree 2 | 64.52 | 90 | 90 | 1.000 | 2.537 | 2.512 | -0.025 | 0/15000 |
| poly_w6b3 | poly | 6 | F=2, beta=3, hidden [64, 32], 5 outputs, 4-bit layer outputs, degree 2 | 66.84 | 85 | 86 | 1.012 | 2.649 | 2.47 | -0.179 | 0/15000 |
| poly_w8 | poly | 8 | F=4, beta=2, hidden [64, 32], 5 outputs, 4-bit layer outputs, degree 2 | 65.86 | 499 | 512 | 1.026 | 1.882 | 2.078 | +0.196 | 0/15000 |
| poly_w10 | poly | 10 | F=5, beta=2, hidden [64, 32], 5 outputs, 4-bit layer outputs, degree 2 | 66.60 | 2457 | 2754 | 1.121 | 1.177 | 1.449 | +0.272 | 0/15000 |
| poly_w12 | poly | 12 | F=6, beta=2, hidden [64, 32], 5 outputs, 4-bit layer outputs, degree 2 | 66.72 | 10297 | 11968 | 1.162 | 0.626 | 0.291 | -0.335 | 0/15000 |
| poly_w12b3 | poly | 12 | F=4, beta=3, hidden [64, 32], 5 outputs, 4-bit layer outputs, degree 2 | 72.64 | 9802 | 12376 | 1.263 | 0.79 | 0.593 | -0.197 | 0/15000 |
| neura_w6 | neura | 6 | F=3, beta=2, hidden [64, 32], 5 outputs, 4-bit layer outputs, N=8 sub-MLP | 65.57 | 89 | 90 | 1.011 | 2.607 | 2.512 | -0.095 | 0/15000 |
| neura_w6b3 | neura | 6 | F=2, beta=3, hidden [64, 32], 5 outputs, 4-bit layer outputs, N=8 sub-MLP | 67.74 | 85 | 86 | 1.012 | 2.674 | 2.47 | -0.204 | 0/15000 |
| neura_w8 | neura | 8 | F=4, beta=2, hidden [64, 32], 5 outputs, 4-bit layer outputs, N=8 sub-MLP | 66.28 | 488 | 512 | 1.049 | 1.856 | 2.079 | +0.223 | 0/15000 |
| neura_w10 | neura | 10 | F=5, beta=2, hidden [64, 32], 5 outputs, 4-bit layer outputs, N=8 sub-MLP | 66.85 | 2435 | 2754 | 1.131 | 1.324 | 1.449 | +0.125 | 0/15000 |
| neura_w12 | neura | 12 | F=6, beta=2, hidden [64, 32], 5 outputs, 4-bit layer outputs, N=8 sub-MLP | 66.93 | 9795 | 11968 | 1.222 | 0.769 | 0.291 | -0.478 | 0/15000 |
| neura_w12b3 | neura | 12 | F=4, beta=3, hidden [64, 32], 5 outputs, 4-bit layer outputs, N=8 sub-MLP | 72.90 | 9503 | 12376 | 1.302 | 0.501 | 0.593 | +0.092 | 0/15000 |
| dwn_sm | dwn | 6 | T=4 thermometer bits, LUT6 layers [128, 50], popcount/class | 71.81 | 218 | 222 | 1.018 | 1.989 | 2.019 | +0.030 | 0/15000 |
| dwn_md1 | dwn | 6 | T=8 thermometer bits, LUT6 layers [400, 100], popcount/class | 72.27 | 585 | 592 | 1.012 | 1.63 | 1.35 | -0.280 | 0/15000 |

Resources and build times (same runs; `s` = seconds of the Vivado step, trained / template; F7/F8/CARRY8 from `report_utilization`; no BRAM or DSP in any design):

| model | trained F7/F8/CARRY8 | template F7/F8/CARRY8 | BRAM/DSP (trained, template) | synth s (tr/tp) | place s (tr/tp) | route s (tr/tp) | sim: trained vs golden | sim: random template vs random golden | negative control (patched vs random golden) |
|---|---|---|---|---|---|---|---|---|---|
| kan_openml | 174/0/53 | 240/0/53 | 0/0, 0/0 | 52/32 | 102/103 | 19/21 | 0/15000 | 0/15000 | 14999/15000 |
| kan_cernbox | 1150/572/117 | 2708/1354/117 | 0/0, 0/0 | 151/56 | 101/108 | 25/28 | 0/10000 | 0/10000 | 9999/10000 |
| dwn_md1 | 0/0/0 | 0/0/0 | 0/0, 0/0 | 33/26 | 93/91 | 19/20 | 0/15000 | 0/15000 | 15000/15000 |
| dwn_sm | 0/0/0 | 0/0/0 | 0/0, 0/0 | 27/25 | 91/91 | 17/18 | 0/15000 | 0/15000 | 14998/15000 |
| neura_w10 | 843/355/0 | 1296/648/0 | 0/0, 0/0 | 70/28 | 96/94 | 20/21 | 0/15000 | 0/15000 | 15000/15000 |
| neura_w12 | 3020/1254/0 | 5984/2992/0 | 0/0, 0/0 | 285/48 | 107/109 | 30/32 | 0/15000 | 0/15000 | 15000/15000 |
| neura_w12b3 | 2904/1150/0 | 6188/3094/0 | 0/0, 0/0 | 358/48 | 120/122 | 30/39 | 0/15000 | 0/15000 | 15000/15000 |
| neura_w6 | 0/0/0 | 0/0/0 | 0/0, 0/0 | 24/24 | 90/91 | 17/17 | 0/15000 | 0/15000 | 15000/15000 |
| neura_w6b3 | 0/0/0 | 0/0/0 | 0/0, 0/0 | 24/23 | 89/89 | 17/17 | 0/15000 | 0/15000 | 15000/15000 |
| neura_w8 | 154/77/0 | 256/128/0 | 0/0, 0/0 | 33/24 | 89/91 | 17/17 | 0/15000 | 0/15000 | 15000/15000 |
| poly_w10 | 910/368/0 | 1296/648/0 | 0/0, 0/0 | 67/28 | 95/94 | 20/21 | 0/15000 | 0/15000 | 15000/15000 |
| poly_w12 | 3199/1338/0 | 5984/2992/0 | 0/0, 0/0 | 278/46 | 107/108 | 31/33 | 0/15000 | 0/15000 | 15000/15000 |
| poly_w12b3 | 2896/1183/0 | 6188/3094/0 | 0/0, 0/0 | 332/48 | 110/112 | 31/39 | 0/15000 | 0/15000 | 15000/15000 |
| poly_w6 | 0/0/0 | 0/0/0 | 0/0, 0/0 | 24/23 | 89/89 | 17/17 | 0/15000 | 0/15000 | 15000/15000 |
| poly_w6b3 | 0/0/0 | 0/0/0 | 0/0, 0/0 | 23/23 | 90/91 | 17/17 | 0/15000 | 0/15000 | 15000/15000 |
| poly_w8 | 160/80/0 | 256/128/0 | 0/0, 0/0 | 33/24 | 90/91 | 17/17 | 0/15000 | 0/15000 | 15000/15000 |

Observations on the tables above:

- **Template cost vs width** (primary table, ratio column): see the headline in section 1 and `cost_vs_width.png`. At k = 6 the template is the trained design (one LUT6 per output bit either way). Above k = 6 the trained netlists fit a 2^k-entry random-like table into about the same LUT6, F7 and F8 structure as the template; the template additionally holds explicit F7/F8 muxes (for example `poly_w12`: 5,984 F7 and 2,992 F8 against 3,199 and 1,338 in the trained netlist) and a fixed LUT mux tree above k = 8.
- Every learned table here depends on all of its address bits (`results/table_stats.csv`: 0% constant output bits; 100% full support for k >= 8, 92 to 99.8% for k = 6 (tables of PolyLUT-style, NeuraLUT-style and DWN models only, not KANELE); mean support 5.8 to 6.0 of 6 bits). There is therefore no logic for synthesis to drop, unlike the smooth R0 tables, which explains why the R0 curve lies above these points at k >= 10.
- The FF counts differ at k = 12 (for example `poly_w12`: 696 trained, 1,228 template). The cause was not analysed.
- **Timing is content invariant, as in R0:** the template's WNS before the patch equals the WNS after the patch in all 16 models (largest change 0.001 ns, `neura_w8`; `*_timing.rpt`). This is expected because dense contents keep every pin's timing arc live.
- `poly_*` and `neura_*` models with the same F and beta share an identical template netlist (same wiring seed, same random contents seed), so their template columns are equal by construction; only the trained side differs.
- **Build times at this size are dominated by place (about 90 to 120 s for all designs).** Trained synthesis grows steeply with k (k = 12: 278 to 358 s against 46 to 48 s for the template), because behavioural 4,096-entry ROMs are slow to synthesise; the template synthesis does not grow, since its cells are explicit. Route takes 17 to 39 s. These are out-of-context kernel-only builds, not `v++` links (section 9).

## 6. Tighter clock supplement (1.0 ns, 4 models)

Same models, same flow, `CLK=1.0` (`results_clk1/`). KANELE models were not rerun at this clock (R0 did, on xcvu9p: -0.012 ns OpenML, -0.069 ns CERNBox for the template).

| model | k | trained LUT | template LUT | ratio | WNS trained ns | WNS template, before patch ns | WNS template, patched ns | dWNS ns | sim mismatches |
|---|---|---|---|---|---|---|---|---|---|
| dwn_md1 | 6 | 630 | 634 | 1.006 | 0.028 | 0.008 | 0.008 | -0.020 | 0/15000 |
| neura_w10 | 10 | 2454 | 2754 | 1.122 | -0.255 | -0.207 | -0.207 | +0.048 | 0/15000 |
| poly_w12 | 12 | 10499 | 11968 | 1.14 | -0.589 | -0.551 | -0.551 | +0.038 | 0/15000 |
| poly_w6 | 6 | 90 | 90 | 1.0 | 0.343 | 0.276 | 0.276 | -0.067 | 0/15000 |

At a target no model fully meets, the trained and template WNS differ by -0.07 to +0.05 ns. The two failing pairs show the template as fast as the trained design (`poly_w12`: -0.589 trained, -0.551 template; `neura_w10`: -0.255 and -0.207). With the single 3.333 ns point per model (section 5), this gives no evidence of a timing penalty from the template, at the resolution of one placement per design (the run-to-run spread of identical designs was not measured here, so differences below about 0.1 to 0.3 ns should not be read as real).

## 7. Supplement: dead neurons left in the netlists (`results/`, flow before pruning)

Same flow, same models, but neurons that cannot reach an output were left in both netlists. Synthesis removes them from the trained design; the template keeps their `DONT_TOUCH` LUT6 cells.

| model | trained LUT | template LUT | ratio (pruned, primary) | trained LUT (unpruned) | template LUT (unpruned) | ratio (unpruned) | neurons kept / total |
|---|---|---|---|---|---|---|---|
| poly_w6 | 90 | 90 | 1.000 | 90 | 212 | 2.356 | 40 / 101 |
| poly_w6b3 | 85 | 86 | 1.012 | 85 | 308 | 3.624 | 27 / 101 |
| poly_w8 | 499 | 512 | 1.026 | 500 | 848 | 1.696 | 59 / 101 |
| poly_w10 | 2457 | 2754 | 1.121 | 2457 | 3568 | 1.452 | 76 / 101 |
| poly_w12 | 10297 | 11968 | 1.162 | 10298 | 14312 | 1.390 | 83 / 101 |
| poly_w12b3 | 9802 | 12376 | 1.263 | 9803 | 20592 | 2.101 | 59 / 101 |
| neura_w6 | 89 | 90 | 1.011 | 89 | 212 | 2.382 | 40 / 101 |
| neura_w6b3 | 85 | 86 | 1.012 | 85 | 308 | 3.624 | 27 / 101 |
| neura_w8 | 488 | 512 | 1.049 | 488 | 848 | 1.738 | 59 / 101 |
| neura_w10 | 2435 | 2754 | 1.131 | 2435 | 3568 | 1.465 | 76 / 101 |
| neura_w12 | 9795 | 11968 | 1.222 | 9797 | 14312 | 1.461 | 83 / 101 |
| neura_w12b3 | 9503 | 12376 | 1.302 | 9501 | 20592 | 2.167 | 59 / 101 |
| dwn_sm | 218 | 222 | 1.018 | 218 | 222 | 1.018 | 178 / 178 |
| dwn_md1 | 585 | 592 | 1.012 | 585 | 592 | 1.012 | 500 / 500 |

The template must therefore be generated from the wiring, omitting unreachable neurons (their contents can never matter). Other trained-design savings that depend on contents are not available to a template; the 1.00 to 1.30 ratios in the primary table are what remains once reachability is handled.

## 8. Cost curve (C4)

`cost_vs_width.png`: left, template/trained LUT ratio against table input width k for all families (primary flow, `results_pr`); dashed, the R0 smooth-table curve (1.14 / 1.33 / 1.77 / 2.85 for k = 6 / 8 / 10 / 12, synthesis only, xcvu9p); right, WNS(template, patched) minus WNS(trained) at 3.333 ns. `cost_vs_width_unpruned.png` is the same plot for the section 7 flow.

Headline: for models with learned tables the area cost of updatability is 0 to 2% at k = 6, 3 to 5% at k = 8, 12 to 13% at k = 10, 16 to 22% at k = 12 (2-bit inputs) and 26 to 30% at k = 12 (3-bit inputs); KANELE costs 6% (OpenML, k = 6/7) and 33% (CERNBox, k = 8). The cost grows with k but far more slowly than the R0 smooth-table curve at k >= 10 (2.85x at k = 12), and DWN (k = 6, 500 LUT6 and no table structure) costs 1 to 2%. No timing penalty is measurable (sections 5 and 6). The KANELE CERNBox model sits above the other k = 8 points (1.33 against 1.03 to 1.05) and equals R0's smooth-table value at k = 8 (1.33). Its wrapper and 128-bit I/O and two 8-bit layers differ from the other models; the reason for the higher ratio was not isolated.

## 9. C5: clean build timings, OpenML template versus traditional link (U50, `v++ -l`)

**Setup.** `c5/c5_run.sh`, Slurm job 114043 on node01, one job, four sequential links, interleaved t1 o1 t2 o2. The flow is `r1/hw/link.sh` unchanged in flags (`v++ -l -t hw --platform xilinx_u50_gen3x16_xdma_5_202210_1 --config link.cfg -j 8`, `lock.tcl` as `OPT_DESIGN` pre-hook, `--save-temps`), with the R1 kernels: template = `kan_axis.xo` (the R1 `t3` OpenML template, Brand contents, 781 pin-locked LUT6), traditional = `orig_A.xo` (original KANELE RTL with model A ROMs); both with the R1 `mm2s.xo` and `s2mm.xo` movers. Times are the whole `v++ -l` wall time (`/usr/bin/time`), excluding HLS and `pack`, as in R1. Each link started from the same copy of the R1 `.ipcache` with the three cached kernel IP-synthesis entries removed, so every link synthesised its kernel IP from scratch (verified: 0 "cached IP synthesis ... ulp_kan_axis" lines in the four logs, 102 cached shell IPs in each). No `--exclusive`. `uptime` was logged at the start and end of each link and every 5 minutes (`c5/res/uptime_114043.log`, 42 samples).

**The node was not idle.** At submission `sinfo` showed no idle node outside the excluded GPU nodes (node01, node03, node06 all `mixed`; node05 `idle` but excluded). node01 was chosen as the least loaded `mixed` node, and other users' jobs shared it during the run (1-minute load average mean 13.9, maximum 28.1, minimum 2.4; this includes the 8-thread link itself on a 64-core node). The comparison is therefore between links run under the same, uncontrolled, shared load; absolute times are not clean-room numbers.

| link | design | node | start | load at start | load at end | v++ wall time | exit |
|---|---|---|---|---|---|---|---|
| t1 | template (Brand, 781 locked LUT6) | node01.local | Sun Nov 1 03:15:31 IST 2026 | 2.37 | 20.85 | 0:53:35 (53.6 min) | 0 |
| o1 | traditional (model A, original RTL) | node01.local | Sun Nov 1 04:09:09 IST 2026 | 20.85 | 11.46 | 0:49:41 (49.7 min) | 0 |
| t2 | template (Brand, 781 locked LUT6) | node01.local | Sun Nov 1 04:58:53 IST 2026 | 11.46 | 11.42 | 0:53:03 (53.0 min) | 0 |
| o2 | traditional (model A, original RTL) | node01.local | Sun Nov 1 05:51:59 IST 2026 | 11.42 | 9.05 | 0:49:35 (49.6 min) | 0 |

| link | link_design s | opt_design s | place_design s | phys_opt_design s | route_design s | write_bitstream s |
|---|---|---|---|---|---|---|
| t1 | 307 | 89 | 1214 | 37 | 552 | 392 |
| o1 | 309 | 88 | 1069 | 37 | 459 | 387 |
| t2 | 307 | 88 | 1137 | 37 | 596 | 387 |
| o2 | 310 | 90 | 1061 | 36 | 460 | 385 |

uptime samples (every 5 min): n=42, 1-min load mean 13.87, max 28.11, min 2.37

Routed timing of every link: WNS +0.054 ns at 300 MHz, 0 failing endpoints (`c5/res/impl_runme_*.log`, last `Route 35-57` line; R1: +0.055 ns). Output xclbins: 30,562,028 bytes (template), 30,481,850 bytes (traditional); all four were deleted after the logs were taken (quota 143 MB in use at the end).

| quantity | template (t1, t2) | traditional (o1, o2) | R1 (same flow, contended node) |
|---|---|---|---|
| wall time, min | 53.6, 53.0 (mean 53.3) | 49.7, 49.6 (mean 49.7) | template 40.7, 61.6, 73.8; traditional 69.4, 69.9 |
| repeat spread on one node | 0.6 min | 0.1 min | 33 min (template, different sessions) |
| place_design, s | 1214, 1137 | 1069, 1061 | n/a |
| route_design, s | 552, 596 | 459, 460 | n/a |
| link_design, opt_design, phys_opt, write_bitstream, s | 307, 88, 37, 390 (mean) | 310, 89, 37, 386 (mean) | n/a |

Findings:

- **The template link is about 3.6 min (7%) slower than the traditional link, reproducibly** (two pairs, difference 3.9 and 3.4 min, repeat spread under 1 min). The difference sits in `place_design` (+110 s on average) and `route_design` (+115 s); every other phase is equal within 4 s. A plausible cause is the 781 `DONT_TOUCH` + `LOCK_PINS` LUT6 cells constraining placement and routing; this was not tested separately. R1 could not see a template-versus-traditional difference because its spread (40.7 to 73.8 min) exceeded it; with a repeat spread below 1 min on one node, the difference is resolved here.
- **Spread between conditions is far larger than the template cost.** A discarded first attempt (job 114028 on node06, 02:11, load 1.2 at start, kernel IP-synthesis cache warm) took 40.9 min for the template link (`c5/warm_run1/`): place 896 s and route 433 s against 1214 and 552 s on node01. Node, load and cache state were changed together there, so the cause of the 12.7-min gap to t1 cannot be assigned; it is the same order as the R1 spread (40.7 to 73.8 min) and explains why R1 saw no template effect. That attempt was stopped after its first link because its cache seed still held the kernel's synthesis result, which would have favoured the repeat links, and was restarted with the entries removed.
- **Against the patch path:** the R1 patch path was 8.7 min (7.5 min in CP1). On this node the speed-up of the patch path over a link is 53.3 / 8.7 = 6.1x (template) and 49.7 / 8.7 = 5.7x (traditional); R1's 5.4x to 8.4x range contains both. The patch time itself was not remeasured here.
- All numbers are single runs per cell (two per design); the kernel is a small part of the link (781 LUT6 in a shell-dominated design), so these results say nothing about larger kernels.

## 10. Deviations, failures and limits

| # | Item | Reason / effect |
|---|---|---|
| 1 | Primary results prune unreachable neurons from both netlists; the first full run (unpruned) is kept as a supplement | The unpruned template carried dead `DONT_TOUCH` LUT6 that synthesis removed from the trained netlist, inflating the ratio (2.4 to 3.6x at k = 6). Found after the first run from the table statistics (all bits full support yet trained LUT count below the table-bit count). The whole IR set was rebuilt and rerun (16 models). |
| 2 | Clock 3.333 ns for the full set; 1.0 ns only for 4 models | Spec says the CP1 kernel clock. 1.0 ns gives informative WNS but was run only as a supplement for time. KANELE at 1.0 ns not rerun (R0 values quoted). |
| 3 | `-retiming` not used | R0's `build_kan.tcl` used it for both builds; omitted so that register movement does not mix with the content effect. Both netlists use `-directive PerformanceOptimized`. |
| 4 | Three of four published-family models are simplified re-implementations | PolyLUT degree 2 (published 4 to 6), NeuraLUT sub-network L = 2 (published 4), DWN with fixed random mapping and no learnable mapping. Accuracy gaps in section 3. The cost curve depends on table width and content statistics, not on reaching published accuracy; 2-bit-input models are far below published accuracy and are flagged. |
| 5 | KANELE CERNBox: no accuracy | The CERNBox JSC variant is a different dataset and was not obtained; only 10,000 random vectors were simulated. |
| 6 | KANELE OpenML test accuracy is not a clean held-out number | The checkpoint was selected by its authors on the test split; the numpy port of the input quantiser (brevitas absent) differs from the recorded accuracy by 20 test jets. |
| 7 | Dataset from the KANELE repository, not `fetch_openml` | `fetch_openml` stalled (>30 min). R0 did not store the dataset (it used the shipped models only). The repository split is the standardised 664,000 / 166,000 split used by the LUT-NN literature. md5: `X_train` 1386e1af..., `X_test` 768d20b4..., `y_train` 51e35284..., `y_test` 78f71aac.... |
| 8 | Single seed, single placement per design | WNS differences below about 0.1 to 0.3 ns are not significant (not measured). No confidence intervals. |
| 9 | Template vs trained comparison uses `case` ROMs for the trained PolyLUT/NeuraLUT/DWN tables | KANELE uses the original xpm distributed ROMs. A different trained-netlist coding style (for example constants in a `localparam`) was not compared and might change the trained LUT count. |
| 10 | C5: no idle node was available; one aborted first attempt | See section 9. |
| 11 | Exploratory runs printed test accuracy | `train_fams.py` prints the integer test accuracy at the end of each run. Choices (epochs, tau, sizes, which DWN is `md`) were made from validation accuracy only; exploratory logs are in `logs/train/`. |
| 12 | The cause of the higher KANELE CERNBox ratio (1.33) and of the FF growth at k = 12 were not isolated | |
| 13 | Dead-neuron pruning, one wiring seed | Reachability depends on the random connectivity; a different seed changes the pruned size, not the method. |

## 11. Files (all under `r2/rq1/`)

| path | content |
|---|---|
| `jsc.py`, `get_data.sh` | data split and the host-side quantile quantiser; data download |
| `train_fams.py` | PolyLUT-, NeuraLUT-, DWN-style training and table enumeration to the IR |
| `ir.py` | IR, integer golden model, pruning, Verilog emitters (trained ROM, template LUT6/MUXF), patch lines, testbench |
| `kanele.py`, `mk_kanele.py` | KANELE integer golden, input quantiser, model directories (trained, template, patch, vectors) |
| `mk_model.py`, `deploy.sh` | model directory builder for IR models; copy to cluster and submit |
| `selftest.py`, `stats.py` | golden self-check; table statistics (`results/table_stats.csv`) |
| `build.tcl`, `patch.tcl`, `common.tcl`, `xsim.sh`, `job.sh` | Vivado flows, simulation, Slurm job (copied from `r0/lutnn` where noted in the files) |
| `collect.py`, `tables.py` | results to CSV, plot, markdown tables |
| `results_pr/` | **primary** per-model reports (utilisation, timing, simulation, Vivado step summaries, gzipped logs) and `summary.csv` |
| `results/` | supplement: first run without pruning; `results/train/*.json` training results; `table_stats.csv` |
| `results_clk1/` | supplement: 1.0 ns clock, 4 models |
| `cost_vs_width.png`, `cost_vs_width_unpruned.png` | C4 plots |
| `c5/` | C5 scripts (`c5_run.sh`, `c5_parse.py`, `lock.tcl`, `link.cfg`, copies of R1 `link.sh`, `pack.sh`, `pack.tcl`), `res/` logs and timings, `warm_run1/` aborted first attempt |
| `logs/train/` | training logs, including exploratory runs |

Not in the repository (cluster `~/lutnn_r2/rq1/models*`, local `~/rq1_work`): generated RTL, vectors and IR `.npz` files (regenerable with `train_fams.py`, `mk_model.py`; trained IR files are about 1 to 6 MB each).

## 12. Re-check commands

```
# one simulation (post-route netlist of the patched template vs the golden), on a compute node, in a scratch dir:
ssh fpga; source ~/lutnn_r0/smoke/env.sh
cd /tmp && srun -A cs2401 -p debug -x node04,node05 --pty bash        # never on the login node
cp -r ~/lutnn_r2/rq1/{build.tcl,patch.tcl,common.tcl,xsim.sh} . ; M=~/lutnn_r2/rq1/models_pr/poly_w6
MODE=tmpl DIR=$M PREFIX=tp PART=xcu50-fsvh2104-2-e CLK=3.333 vivado -mode batch -nolog -nojournal -source build.tcl > tp.log
IN=tp_routed.dcp PATCH=$M/patch.txt PREFIX=pa vivado -mode batch -nolog -nojournal -source patch.tcl > pa.log
./xsim.sh pa_funcsim.v $M/tb.v $M/in.hex $M/exp.hex $M/exp_tmpl.hex        # expect mismatches=0, then 15000 (negative control)
# the recorded result without rerunning:
cat results_pr/poly_w12/pa_sim.log results_pr/poly_w12/tr_sim.log
# one utilisation report:
grep -E "CLB LUTs|F7 Muxes|F8 Muxes" results_pr/poly_w12/tr_util.rpt results_pr/poly_w12/pa_util.rpt
# golden self-check and the per-model table:
python3.12 selftest.py poly_w6 dwn_sm neura_w12b3 ; python3.12 tables.py results_pr
```

## 13. Claims ledger

| claim | evidence (file:line or command) |
|---|---|
| 16 models built and routed in both forms; all `tr_*`, `tp_*`, `pa_*` stages present | `ls results_pr/*/pa_sim.log \| wc -l` gives 16; `results_pr/summary.csv` has 16 rows |
| 0 mismatches, patched template vs golden, all models (10,000 vectors for `kan_cernbox`, 15,000 for the rest) | `grep -H "exp.hex: RESULT" results_pr/*/pa_sim.log` (line 1 of each file); `results_pr/poly_w12/pa_sim.log:1` |
| The same 0 mismatches for the trained netlists and for the dense random template against its own golden | `results_pr/*/tr_sim.log:1`, `results_pr/*/tp_sim.log:1` |
| The check can fail (negative control: patched netlist vs the random-contents golden mismatches on nearly every vector) | `results_pr/poly_w12/pa_sim.log:2` (15000 of 15000); column `sim_negctl` of `results_pr/summary.csv` |
| Patch changed no route and no placement | `results_pr/poly_w12/check_patch.txt:1-2`; all 16 files via `grep -L "NET ROUTES: IDENTICAL" results_pr/*/check_patch.txt` (empty) |
| Every table LUT INIT read back correctly after the patch, `LOCK_PINS` still set | `results_pr/poly_w12/pa_summary.txt:9-10` (11,264 of 11,264); `grep -h READBACK results_pr/*/pa_summary.txt` |
| Golden (Python integer model) equals the table contents used by the hardware | `python3.12 selftest.py poly_w6 dwn_sm neura_w12b3` (golden equals naive loop; INIT lines re-expand to the tables); simulation claims above |
| Float network and integer golden give identical predictions on validation | `results/train/*.json` key `float_int_agreement_val` = 1.0 (all 12 PolyLUT/NeuraLUT models and both DWN) |
| Pruning does not change the function | `mk_model.py` assertion `pruning changed the function` (run for all 14 IR models); neuron counts printed by `python3.12 mk_model.py ~/rq1_work/ir/poly_w6.npz /tmp/x` ("101->40") |
| `poly_w12`: trained 10,297 LUT, template 11,968 LUT (ratio 1.162) | `results_pr/poly_w12/tr_util.rpt:40`, `results_pr/poly_w12/pa_util.rpt:40` |
| `kan_cernbox`: trained 4,960, template 6,597 LUT (ratio 1.33), 5,416 table LUT6 | `results_pr/kan_cernbox/tr_util.rpt:40`, `pa_util.rpt:40` |
| `kan_openml`: 1,205 vs 1,282 LUT (1.064), WNS 1.790 vs 1.042 ns | `results_pr/kan_openml/tr_util.rpt:40`, `pa_util.rpt:40`, `tr_summary.txt`, `pa_summary.txt` |
| WNS trained 0.626, template 0.291 ns for `poly_w12` at 3.333 ns | `results_pr/poly_w12/tr_summary.txt:9`, `results_pr/poly_w12/pa_summary.txt:7` |
| Template WNS identical before and after patch (content invariance) | `results_pr/*/pa_summary.txt` lines `WNS_BEFORE_PATCH` and `WNS` (poly_w12: lines 2 and 7); columns `wns_template_prepatch` and `wns_template_patched` of `results_pr/summary.csv` |
| No BRAM or DSP in any design | columns `trained_bram`, `trained_dsp`, `template_bram`, `template_dsp` of `results_pr/summary.csv` (all 0) |
| Ratio cost curve and plot | `results_pr/summary.csv` column `lut_ratio`; `cost_vs_width.png`; `python3.12 collect.py results_pr` |
| Unpruned first run gives larger ratios (2.36 for `poly_w6`, 3.62 for `poly_w6b3`, 2.10 for `poly_w12b3`) | `results/summary.csv` column `lut_ratio` |
| All learned tables have full support (no content-based shrinking available) | `results/table_stats.csv` (`const_frac` 0, `full_support_frac` 0.92 to 1.0) |
| 1.0 ns supplement: dWNS -0.067 to +0.048 | `results_clk1/summary.csv` column `dwns`; `results_clk1/poly_w12/tr_summary.txt`, `pa_summary.txt` |
| KANELE OpenML accuracy 75.95% (126,075 of 166,000) | `python3.12 kanele.py ~/rq1_work/kan_openml/orig/memA`; `results/train/kan_openml.json` |
| PolyLUT/NeuraLUT/DWN test accuracies in section 3 | `results/train/<model>.json` key `test_acc_int`; training logs in `logs/train/<model>.log` (last line) |
| Published numbers quoted | arXiv 2309.02334 Table IV (PolyLUT JSC-M Lite 72%), 2403.00849 Table III (NeuraLUT JSC-2L 72%, JSC-5L 75%), 2410.11112 Table 2 (DWN 71.1 / 74.0 / 75.6 / 76.3%), 2512.12850 Table 2 (KANELE OpenML 76.0%, CERNBox 75.1%) |
| Build step times (synth/place/route) | `results_pr/summary.csv` columns `t_*`; `results_pr/poly_w12b3/tr_summary.txt:1,4,5` and `tp_summary.txt:1,4,5` |
| C5 wall times 53.6, 49.7, 53.0, 49.6 min | `c5/res/time_t1.txt` (START/END lines), `time_o1.txt`, `time_t2.txt`, `time_o2.txt`; `grep Elapsed c5/res/time_v_*.txt`; `python3.12 c5/c5_parse.py c5/res` |
| C5 phase times | `c5/res/phases_*.txt` (elapsed of `place_design`, `route_design`, `write_bitstream`) |
| C5 load: uptime logged at start, end and every 5 min | `c5/res/time_*.txt` (`UPTIME_START`, `UPTIME_END`); `c5/res/uptime_114043.log` (42 lines) |
| C5 kernel IP synthesised from scratch in all four links | `grep -c "cached IP synthesis design for IP ulp_kan_axis" c5/res/vpl_vivado_*.log` gives 0 for all four |
| C5 routed WNS +0.054 ns for all four links | `grep "Route 35-57" c5/res/impl_runme_*.log` |
| Aborted first attempt (node06, 40.9 min) | `c5/warm_run1/time_t1.txt`, `c5/warm_run1/phases_t1.txt` |
| C5 quota handling: xclbins and `_x_*` temp directories deleted after each link | `c5/res/time_*.txt` lines `QUOTA after ...`; `ssh fpga du -sh ~/lutnn_r2/rq1` (143 MB at the end) |
| No grader, token, `fpga-submit`, card or gate access | no such command appears in `build.tcl`, `job.sh`, `deploy.sh`, `c5/c5_run.sh` |
