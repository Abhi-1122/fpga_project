# Track F: faithful PolyLUT / NeuraLUT / DWN models, cost of updatability, trained large model L

Date: 1 Nov 2026. Part `xcu50-fsvh2104-2-e`, out-of-context, 3.333 ns, Vivado flow of `r2/rq1` unchanged (`build.tcl`, `patch.tcl`, `xsim.sh`, `job.sh` are copies; `ir.py` and `mk_model.py` are byte-identical copies). Training ran locally (RTX 3070 Ti, `/usr/bin/python3.12`, no package installed); builds ran through Slurm (`-A cs2401 -p debug -x node04,node05`). No card, grader, token or `fpga-submit` was used. Cluster directory `~/lutnn_r3/fam` (2.7 MB after clean-up; generated RTL deleted).

## 1. Summary

- **Trained L delivered** to `r3/fam/L/` (`L_trained.npz`, IR in `r2/rq1` format, unpruned; `MANIFEST.txt`). Recipe: **faithful PolyLUT port** (degree 6, fan-in 4, 3/3/4-bit, official optimiser and schedule, 1000 epochs). Wiring checked: sha256 of the pruned source lists equals `r3/bitmap/L/arch.json` (`c090c97a...7bd4`). Validation 74.61 %, test 74.22 % (R2 split). Float model and integer golden agree on 100 % of validation predictions.
- **L cost (OOC, 3.333 ns):** trained 37,488 LUT, template 48,484 LUT (ratio 1.293), 45,632 table LUT6 (equals `arch.json` `table_lut6`). WNS 0.496 ns trained, 0.188 ns template (patched; the same before the patch). Patched-template post-route simulation: 0 mismatches on 15,000 vectors; negative control 15,000 of 15,000 mismatches.
- **Accuracy:** with the official data split (CERNBox file) the faithful PolyLUT JSC-M Lite reaches 72.08 % (published 72 %) and NeuraLUT JSC-2L 71.90 % (published 72 %). DWN sm and md reach 71.39 / 74.01 / 75.68 % against published 71.1 / 74.0 / 75.6 % (R2 split, see 5).
- **Cost on faithful models:** template/trained LUT ratio 1.30 (PolyLUT JSC-M Lite), 1.42 (NeuraLUT JSC-2L), 0.98 to 1.04 (DWN, k = 6). Same flow, all 8 builds bit-exact in simulation (0 mismatches, patch changed no route and no cell location).
- Skipped by the width rule: PolyLUT JSC-XL, NeuraLUT JSC-5L (first layer 14 input bits); see 3.

## 2. What was ported (files in `r3/fam/`, sources read-only in the scratch directory)

Official repositories read: PolyLUT `22fdfb8` (github.com/MartaAndronic/PolyLUT), NeuraLUT tag `v1.0.0` `610c8a2` (the commit with the JSC-2L/5L configs and the original sub-network; `main` is NeuraLUT-Assemble, a different method), DWN `9f887a0` (github.com/alanbacellar/DWN), and brevitas `67be9b5` (the commit both READMEs pin; read only). Nothing was imported or executed from the clones.

| block | file in `r3/fam` | official source (file:line) |
|---|---|---|
| quantiser (QuantHardTanh / QuantReLU, INT, PARAMETER scale, `scale = 2**learned_value`, round STE, clamp) | `qnn.py` `Quant` | brevitas `core/quant.py:425-541, 655-690`; `core/scaling.py:67-108, 254-276`; `nn/quant_activation.py:234-257`; `function/ops.py:118-170`; PL `quant.py:57-178` |
| input stage BN + bias -0.25 + 3 or 4-bit QuantHardTanh (max 1.0); hidden BN + QuantReLU (max 1.61); output BN + QuantHardTanh (max 1.33) + bias 0.33 scale | `qnn.py` `LUTNet` | PL `models.py:46-143`, NL v1.0.0 `models.py:46-148` |
| PolyLUT neuron: monomials up to degree D, `SparseLinear` init, feature mask (sorted `randperm`) | `qnn.py` `PolyCore`, `poly_terms`, `poly_mask`, wiring in `LUTNet` | PL `nn.py:125-143, 349-350, 451-476` |
| NeuraLUT neuron: F to N to N to N to 1 with two skip linears | `qnn.py` `NeuraCore` | NL v1.0.0 `nn.py:141-175, 348-374` |
| truth tables enumerated through the literal forward on the input lattice | `qnn.py` `Layer.truth` | PL `nn.py:367-448` |
| training loop (AdamW betas 0.5/0.999, weight decay not on bn/bias/learned_value, `CosineAnnealingWarmRestarts(T_0=100 epochs)`, batch 1024, cross-entropy) and configs | `train.py` | PL `datasets/jet_substructure/train.py:37-70, 105-201`; NL v1.0.0 `train.py:37-60, 101-203` |
| data: h5 file, `drop_duplicates`, `train_test_split(0.2, random_state=42)`, `StandardScaler` | `data.py` `official` | PL `dataset.py:37-91`; label/feature names `config/yaml_IP_OP_config.yml:16-39` |
| DistributiveThermometer | `dwn.py` `thermo_fit`, `thermo` | DWN `binarization.py:23-52` |
| LearnableMapping | `dwn.py` `LMFn` | DWN `mapping.py:12-36` |
| EFD forward/backward (CUDA kernel to batched torch) | `dwn.py` `EFD`, `efd_coeff` | DWN `custom_operators/cuda/efd_cuda_kernel.cu:8-29, 61-98`; `lut_layer.py:46-53, 68-89` |
| STE, GroupSum | `dwn.py` | DWN `utils.py:8-27` |

Configurations (quoted):

| model | configuration | source |
|---|---|---|
| PolyLUT JSC-M Lite | hidden 64,32; bits 3/3/3; fan-in 4/4/4; degree 6; 1000 epochs; lr 1e-3; batch 1024; seed 1697 | PL `train.py:38-53` |
| NeuraLUT JSC-2L | hidden 32; bits 4/4/4; fan-in 3; N = 8; 1000 epochs; lr 1e-3; batch 1024; seed 8766 | NL v1.0.0 `train.py:38-52` |
| DWN sm (1x10, tau 1/0.7), sm (1x50, tau 1/0.3), md (1x360, tau 1/0.1) | z = 200 thermometer bits; LUT6; learnable mapping; batch 100; Adam lr 1e-2 (14 epochs), 1e-3 (14), 1e-4 (4) | arXiv 2410.11112 Table 14, JSC rows |
| L | PolyLUT recipe above with hidden 256,128,64; bits 3/3/3/4 (output 4 bits as in R2 L); wiring of `TableNet(seed=11)` | `R3_plan.md`, `r3/bitmap/L/arch.json` |

Skipped (width above 12): PolyLUT JSC-XL (first layer 2 inputs x 7 bits = 14, hidden 3 x 5 = 15; `train.py:54-69`), NeuraLUT JSC-5L (first layer F0 = 2, beta0 = 7 gives 14 bits; hidden 3 x 4 = 12; `train.py:53-70`), DWN lg (1x2400; the table width is 6, so this is not skipped for width; it was not run for lack of an equivalent published row to compare with in the plan, which asks for sm and md). The official PolyLUT repository has no configuration other than JSC-M Lite with width up to 12 (the paper's JSC-M, 64-32-32-32, is not in the repository config).

### Differences from the official code (all)

1. **No brevitas, no pyverilator, no wandb, no Verilog flow.** Quantisers are re-implemented from the brevitas source (table above). They were not compared numerically against brevitas (not installable here); the semantics were ported from the source lines cited. Risk: a deviation in rounding or clamp conventions would show as a train/serve mismatch; none exists internally (golden equals float model, 100 %), but a mismatch against official brevitas checkpoints was not tested.
2. **Checkpoint selection:** best epoch on a held-out validation split (10 % of the training part, fixed permutation). The official script keeps the best **test** accuracy epoch (`train.py:199-201`) and uses the training set as validation (`train.py:414`).
3. **Fast PolyLUT forward/backward:** inputs lie on a lattice, so the polynomial is evaluated on all 2^(F*beta) lattice points and gathered, with the analytic derivative at the lattice point for the backward pass. `selftest.py` shows the fast path equals the literal port (forward exactly, parameter and input gradients to 1e-14 relative, double precision, train and eval mode). Training used the fast path in float32; the exported tables and the float-agreement check use the literal path in float64.
4. **Mixed precision:** none. Float32 training on one GPU; `torch.backends.cudnn.deterministic` not set.
5. **DWN:** the repository has no JSC script, only the MNIST example (`examples/mnist.py:28-36`). The model is the paper's JSC row (Table 14): one learnable-mapping LUT layer, GroupSum. The CUDA kernel is a batched torch port (`selftest.py` part 3 compares it with a brute-force implementation of the kernel semantics). Epochs 32 (14+14+4, the lr schedule of Table 14; the table caption says 100 epochs for Tables 1 and 2 configurations, the JSC rows list 32 epochs of schedule; the 32-epoch schedule was used). Thermometer fitted on the 90 % training part. Initialisation as in the repository (`lut_layer.py:65-66`, `mapping.py:30`).
6. **Weight decay 0** for all (as the configs).
7. **Seeds:** the official seeds fix the python/numpy/torch RNG streams; because the random number sequence of this port differs from the official code (different draw order), the wiring differs from the official checkpoints even with the same seed.
8. **Input quantiser at export:** the circuit takes integer input codes (host-side quantiser), as in R2; the codes are produced by the ported input quantiser (`Quant.forward`, `ints=True`).

## 3. Data

| split | rows (train / validation / test) | source |
|---|---|---|
| `cernbox` (official PolyLUT/NeuraLUT file) | 710,500 / 78,944 / 197,362 | `processed-pythia82-lhc13-all-pt1-50k-r1_h022_e0175_t220_nonu_truth.z` from `cernbox.cern.ch/s/jvFd5MoWhGs1l5v` (the URL of `datasets/jet_substructure/README.md`), 197,121,108 bytes, md5 `3b91f16a1949cb6cf855442867cc26a1`; 986,806 rows, 59 columns; official loader ported (`data.py`) |
| `r2` (KANELE copy of OpenML 42468, as `r2/rq1/jsc.py`) | 597,600 / 66,400 / 166,000 | `~/jsc_data` |

The official split differs from R2's. PolyLUT and NeuraLUT were therefore trained and evaluated on the **official split (primary)** and, as a supplement, on the R2 split. DWN has no official JSC data script; its paper cites Duarte et al. 2018 without a file, so the R2 split was used and the choice is not backed by an official loader. L uses the R2 split (R2-comparable, and the split on which Track E will compare). The first two CERNBox download attempts were truncated by the server (172 MB and 105 MB of 197 MB); the file was completed with HTTP range requests on the WebDAV endpoint, and the h5 file opens and parses (986,806 rows).

## 4. Accuracy against published numbers

Test accuracy of the **integer golden model** (`results/train/*.json`, key `test_acc_int`); the test split was read once per model at the end of training (after the checkpoint, set by validation, was fixed). Published numbers: PolyLUT arXiv 2309.02334 Table IV (JSC-M Lite 72 %), NeuraLUT arXiv 2403.00849 Table III (JSC-2L 72 %), DWN arXiv 2410.11112 Table 2 (DWN n=6 sm 71.1 % with 20 LUT and 74.0 % with 110 LUT, md 75.6 % with 720 LUT).

| model | data | best epoch | val acc % | test acc % | published % | gap | float vs golden (val) |
|---|---|---|---|---|---|---|---|
| polylut_mlite_cernbox | official | 304 | 72.36 | **72.08** | 72 | +0.08 | 100 % |
| neuralut_2l_cernbox | official | 527 | 72.26 | **71.90** | 72 | -0.10 | 100 % |
| polylut_mlite_r2 | R2 | 620 | 74.21 | 73.59 | 72 | +1.59 | 100 % |
| neuralut_2l_r2 | R2 | 738 | 73.73 | 73.53 | 72 | +1.53 | 100 % |
| dwn_sm10_r2 (1x10) | R2 | 21 | 71.69 | 71.39 | 71.1 | +0.29 | 100 % |
| dwn_sm50_r2 (1x50) | R2 | 10 | 74.38 | 74.01 | 74.0 | +0.01 | 100 % |
| dwn_md360_r2 (1x360) | R2 | 31 | 75.99 | 75.68 | 75.6 | +0.08 | 100 % |
| polylut_L (large, no published row) | R2 | 776 | 74.61 | 74.22 | n/a | n/a | 100 % |

Reading: every model on the official split or with a published DWN row is within 0.3 points of the published number. The R2 split gives 1.5 to 1.6 points more for PolyLUT and NeuraLUT than the official split; the cause (different data, different class balance or standardisation) was not isolated. For comparison, R2's minimal ports on the R2 split gave 72.64 % (poly_w12b3) and 72.90 % (neura_w12b3); the faithful ports on the same split give 73.59 and 73.53 %. The best DWN md epoch is the last one (31), so the model may not have converged; no longer schedule was tried. Float-to-integer agreement on validation is 100 % in all models (literal float64 forward against the IR golden, `float_int_agreement_val`).

Compute: sum of per-process training time 31,740 s (8.8 h; processes overlapped on the GPU, so GPU wall time is lower) against the 16 h budget; the official 1000-epoch recipes were run in full.

## 5. Cost of updatability on the faithful models (F3)

Same flow as R2 section 4 (dead neurons pruned from both netlists, trained = `case` ROMs, template = explicit LUT6/MUX, `-no_lc`, `LOCK_PINS`, dense random contents patched to the trained contents). `results/summary.csv`.

| model | k | pruned neurons | trained LUT | template LUT | ratio | WNS trained ns | WNS template patched ns | dWNS ns | sim mismatches (patched vs golden) | negative control |
|---|---|---|---|---|---|---|---|---|---|---|
| polylut_mlite_cernbox | 12 | 66 of 101 | 10,334 | 13,464 | 1.303 | 0.604 | 0.634 | +0.030 | 0/15000 | 14999/15000 |
| neuralut_2l_cernbox | 12 | 19 of 37 | 3,650 | 5,168 | 1.416 | 1.196 | 0.653 | -0.543 | 0/15000 | 15000/15000 |
| polylut_mlite_r2 | 12 | 66 of 101 | 10,533 | 13,464 | 1.278 | 0.657 | 0.634 | -0.023 | 0/15000 | 14999/15000 |
| neuralut_2l_r2 | 12 | 19 of 37 | 3,693 | 5,168 | 1.399 | 1.189 | 0.653 | -0.536 | 0/15000 | 15000/15000 |
| dwn_sm10_r2 | 6 | 10 of 10 | 19 | 19 | 1.000 | 2.774 | 2.775 | +0.001 | 0/15000 | 14895/15000 |
| dwn_sm50_r2 | 6 | 50 of 50 | 90 | 94 | 1.044 | 2.187 | 2.283 | +0.096 | 0/15000 | 14998/15000 |
| dwn_md360_r2 | 6 | 360 of 360 | 870 | 852 | 0.979 | 1.025 | 1.022 | -0.003 | 0/15000 | 15000/15000 |
| **polylut_L** | 12 | 236 of 453 | 37,488 | 48,484 | 1.293 | 0.496 | 0.188 | -0.308 | 0/15000 | 15000/15000 |

Resources and times (`results/summary.csv`):

| model | trained F7/F8 | template F7/F8 | trained FF | template FF | synth s (tr/tp) | place s (tr/tp) | route s (tr/tp) |
|---|---|---|---|---|---|---|---|
| polylut_mlite_cernbox | 3100/1258 | 6732/3366 | 637 | 1399 | 289/40 | 90/91 | 25/27 |
| neuralut_2l_cernbox | 1099/450 | 2584/1292 | 246 | 554 | 130/27 | 78/78 | 17/19 |
| polylut_L | 11958/4993 | 24242/12121 | 2283 | 4511 | 399/134 | 125/144 | 57/77 |

Checks per model: `check_patch.txt` reports identical routes and identical cell location/BEL before and after the patch; the INIT read-back after the patch has 0 mismatches (for L: 45,632 of 45,632 cells, `LOCK_PINS` still set on all); template WNS before and after the patch are equal. No BRAM or DSP in any design.

Observations:

- The faithful PolyLUT ratio at k = 12 (1.28 to 1.30) matches R2's poly_w12b3 (1.263), and L (1.293) shows that the ratio does not grow with a 4x larger network of the same table width. R2's 3-bit k = 12 range was 1.26 to 1.30.
- NeuraLUT JSC-2L has the highest ratio (1.40 to 1.42, against R2's neura_w12b3 1.302). Its trained tables are smaller than those of PolyLUT (3,650 trained LUT for 19 neurons against 10,334 for 66, i.e. about 192 against 157 trained LUT per neuron), which synthesis shrinks more; this was not examined further. Its dWNS of -0.54 ns is the largest negative difference; with the other models the sign varies (+0.03 to -0.54), and the run-to-run spread of one design was not measured, so the difference is not claimed to be a timing penalty.
- DWN at k = 6 costs between -2 % and +4 % in LUTs, as in R2. dwn_md360 uses 870 trained LUT against 720 LUT quoted by the DWN paper (Table 2); this flow differs (input register bank of 3,200 bits, popcount adders, different tool settings), the gap was not analysed.
- The R2-split models and the official-split models of the same architecture have an identical template (same wiring); only the trained side differs (10,334 against 10,533 LUT; 3,650 against 3,693).
- The `cost_vs_width.png` plot (`r3/fam/cost_vs_width.png`) adds these points (coloured) to R2's 16 (grey) and the R0 smooth-table curve; the plot comes from `collect.py`.

## 6. F4: trained L

1. Architecture: `TableNet("poly", F=4, beta=3, hidden=[256,128,64], obits=4, seed=11)` wiring drawn by `train.tablenet_wiring` (shown equal to `train_fams.TableNet` source lists on all 4 layers), pruned by `ir.prune`: 156/57/18/5 neurons (from 256/128/64/5). The sha256 of the pruned source lists computed by `train.arch_sha` equals `src_sha256` of `r3/bitmap/L/arch.json` (checked at start and at the end of training, `logs/train/polylut_L.log`, and again on the delivered file).
2. Recipe: faithful PolyLUT port (section 2) with JSC-M Lite's F, beta and degree 6 (hidden/output bit widths 3, last layer 4 bits as in the R2 L). The R2 `train_fams.py` recipe was not used for L.
3. Accuracy: validation 74.61 %, test 74.22 % (R2 split, 1000 epochs, best epoch 776, 7,059 s of training).
4. Delivery: `r3/fam/L/L_trained.npz` (IR; load with `mk_model.load_ir`; unpruned, apply `ir.prune`), `L_trained.json` (accuracies, sha, recipe), `polylut_L.best.pt` (checkpoint), `train.log`, `MANIFEST.txt`. Delivered after one training run; no earlier delivery from the R2 recipe was needed.
5. Trained-vs-template OOC build: section 5, last row (ratio 1.293, 0 mismatches).

## 7. Deviations, failures and limits

| # | item | effect |
|---|---|---|
| 1 | Brevitas not available; quantisers ported from source, not compared numerically with brevitas | see 2, item 1 |
| 2 | Checkpoint chosen on validation, official code uses best test accuracy and train as validation | no test-based choice, lower reported accuracy than a test-selected checkpoint would show |
| 3 | DWN trained on the R2 split; no official JSC loader exists | the match with published DWN numbers is therefore not a same-data comparison |
| 4 | PolyLUT and NeuraLUT on the R2 split are 1.5 to 1.6 points above published | attributed to the data split, not tested |
| 5 | PolyLUT JSC-XL, NeuraLUT JSC-5L skipped (width 14) | rule of the plan; JSC-M (64-32-32-32) is in the paper (Table III) but not in the repository config, so it was not run |
| 6 | Single seed, single placement per model | no confidence intervals; WNS differences below about 0.3 ns are not significant |
| 7 | DWN md best epoch is the last (31), schedule not extended | possible under-training |
| 8 | DWN sm10 on the CERNBox split was started and killed after minutes when the decision to keep the R2 split for DWN was taken; no result was produced or read | none |
| 9 | CERNBox download was truncated twice, completed by range requests | file size and parse verified |
| 10 | `recheck.py` recomputed the test accuracy of `polylut_mlite_cernbox` once (72.0772 %, equal to the training result) | reproduction only, no choice depended on it |
| 11 | Cost builds use a single placement and the OOC flow, not `v++` links | as R2 |
| 12 | The dead-neuron pruning leaves 19 of 37 neurons for NeuraLUT JSC-2L and 66 of 101 for JSC-M Lite | the cost ratios apply to the pruned netlists, as in R2 |

## 8. Files

| path | content |
|---|---|
| `data.py` | official loader port and R2 loader, validation split |
| `qnn.py` | PolyLUT/NeuraLUT models (quantiser, neurons, IR export) |
| `train.py` | PolyLUT/NeuraLUT training, configs, L wiring and sha check |
| `dwn.py`, `run_dwn.sh` | DWN port, training, DWN runs |
| `selftest.py`, `recheck.py` | fast-vs-literal path, float-vs-golden, EFD vs brute force; accuracy recomputation |
| `ir.py`, `mk_model.py`, `build.tcl`, `patch.tcl`, `common.tcl`, `xsim.sh`, `job.sh` | R2 flow (copies; `deploy.sh`, `collect.py`, `tables.py` adapted: `fam` paths, plot with R2 points greyed) |
| `results/<model>/`, `results/summary.csv`, `results/train/*.json` | build reports, simulation logs, summary, training results |
| `cost_vs_width.png` | cost curve, R2 points grey |
| `logs/train/*.log` | training logs |
| `L/` | trained L for Track E |

Not in the repository: IR files for the non-L models (`~/fam_work/ir/*.npz`, regenerable with `train.py`/`dwn.py`; the L IR is in `L/`), generated RTL, cluster scratch.

## 9. Re-check commands

```
cd r3/fam && python3.12 -P selftest.py                                   # fast == literal, golden == float, EFD == brute force
python3.12 -P recheck.py polylut_mlite polylut_mlite_cernbox data=cernbox  # needs ~/fam_work/ir/*.best.pt (local)
python3.12 -P tables.py results ; python3.12 -P collect.py results       # tables and plot from the build reports
python3.12 -c "import json;print(json.load(open('L/L_trained.json'))['src_sha256'])"   # equals r3/bitmap/L/arch.json src_sha256
grep -H "exp.hex: RESULT" results/*/pa_sim.log                           # 0 mismatches, 8 models
```

## 10. Claims ledger

| claim | evidence |
|---|---|
| Test accuracies in section 4 | `results/train/<model>.json` key `test_acc_int`; last line of `logs/train/<model>.log` |
| Validation selection, best epochs | same files, keys `best_epoch`, `val_acc_int` |
| Float model equals integer golden on 100 % of validation | `results/train/*.json` key `float_int_agreement_val` = 1.0 (8 models) |
| Fast PolyLUT path equals the literal port; EFD port equals brute force | `python3.12 -P selftest.py` |
| L wiring equals Track E `arch.json` | `logs/train/polylut_L.log` lines 1 and 1002 ("arch sha256 ... == r3/bitmap/L/arch.json"); `L/L_trained.json` key `src_sha256` |
| L accuracy 74.61 val / 74.22 test | `L/L_trained.json` |
| L cost: 37,488 / 48,484 LUT, 45,632 table LUT6, WNS 0.496 / 0.188 | `results/polylut_L/tr_util.rpt:40`, `pa_util.rpt:40`; `results/polylut_L/pa_summary.txt` (`READBACK cells=45632 mismatches=0`); `results/summary.csv` |
| 0 mismatches patched template vs golden, all 8 models; negative control | `grep -H "exp.hex: RESULT" results/*/pa_sim.log` (line 1); line 2 of the same files |
| Patch changed no route or cell location | `results/*/check_patch.txt` |
| Ratios in section 5 | `results/summary.csv` column `lut_ratio` |
| Official data split sizes and file md5 | `data.py`; `md5sum ~/jsc_cernbox/jsc.z` (local); row counts printed by `data.load("cernbox")` |
| Published numbers | arXiv 2309.02334 Table IV (JSC-M Lite 72 %), arXiv 2403.00849 Table III (JSC-2L 72 %), arXiv 2410.11112 Table 2 (71.1 / 74.0 / 75.6 %) and Table 14 (JSC DWN configurations) |
| Official configurations quoted | PolyLUT `datasets/jet_substructure/train.py:38-69`; NeuraLUT v1.0.0 `datasets/jet_substructure/train.py:38-60`; DWN `examples/mnist.py:28-36` |
| No grader, token, `fpga-submit`, card or gate access, no git, no install | no such command in `job.sh`, `deploy.sh`, `run_dwn.sh` |
