# R3 plan (1 Nov 2026): baselines, scale, faithful models, related work

Scope: the full-paper items agreed on 1 Nov, except the end-to-end demo and the run-to-run variation study (both deferred until the motivation is fixed). RQ2 stays out of scope.

| Track | Paper item | Directory | Compute |
|---|---|---|---|
| D | runtime-writable baselines: LUTRAM and CFGLUT5 (item 1) | `r3/rtw/` | Slurm OOC builds, one `v++` link |
| E | Vivado-free difference bitstream, downtime, frame census, FFFF rule, large third template (items 2, 4, 7, 8) | `r3/bitmap/` | Slurm links + map learning |
| F | faithful PolyLUT / NeuraLUT / DWN models, large trained model (items 4, 6) | `r3/fam/` | local GPU, Slurm OOC builds |
| G | related work, comparison table, one-build-N-models amortisation (items 9, 10) | `r3/related/` | none |

The four tracks run in parallel. Two couplings, both through files:
- **Large architecture `L`** is fixed in this plan (below). E builds its template from it with random contents (a template is content-independent). D builds its runtime-writable versions of it from it. F trains it. E patches F's trained `L` tables into its template once they exist.
- G fills its tables from R2 numbers first and adds D/E/F numbers at the end, from their `RESULTS.md` files only.

## Ground rules (all tracks)

The R2 ground rules (`R2_plan.md`, "Ground rules") apply unchanged, with these additions:

- **Cluster:** Slurm only, `-A cs2401 -p debug -x node04,node05`, `source ~/lutnn_r0/smoke/env.sh`. At most 2 concurrent jobs per track. Quota: 7.3 GB free on 1 Nov. Budgets: E 3 GB under `~/lutnn_r3/bitmap/`, D 1.5 GB under `~/lutnn_r3/rtw/`, F 1.5 GB under `~/lutnn_r3/fam/`. Delete `.Xil/`, `_x/`, run directories and xclbins once measured, except the xclbins listed for card runs.
- **Read-only:** `~/lutnn_r0`, `~/lutnn_r1`, `~/lutnn_r2` on the cluster, and `r0/`, `r1/`, `r2/` in the repo. Import or copy from them; never edit them. A fix needed in R2 code is made in a copy under `r3/` and reported.
- **No card access for subagents.** No `fpga-submit` in any form (not even `--check` or `--help`). Every card run is prepared as a folder `~/lutnn_r3/<track>/card/<name>/` holding the xclbin, host binary, inputs, a `submit.sh` with the exact command, and `expect.txt` (what PASS looks like). The main session submits.
- **Host rules for card folders:** the host loads `design.xclbin` (the first argument) before anything else. Inputs are passed by bare name; the gate puts them in `inputs/` and the host prefixes `inputs/` itself, as in `r1/hw/host.cpp`. Total upload under 256 MiB.
- **No package installs.** Official repositories may be cloned (read-only reference) outside the repo under the scratch directory given in the prompt. Code is ported, not imported, and every ported block names its source file and line.
- **Honesty and writing:** as in R2. Every number from a file; failures stated; no hyperparameter or architecture chosen on test data; `RESULTS.md` in impersonal voice, no em dashes, tables for numbers, ending with a **Claims ledger**.
- **Git:** subagents never `git add`, `commit` or `push`.

### Large architecture `L` (shared by D, E, F)

PolyLUT-style network from `r2/rq1/train_fams.py` (`TableNet("poly", ...)`): `F=4 beta=3 hidden=256,128,64 obits=4 seed=11`, 16 inputs, 5 outputs. The wiring is the one `TableNet.__init__` draws from `seed=11`; dead neurons are pruned by `r2/rq1/ir.py prune` (connectivity only). Expected size: roughly 70k to 90k template LUT6 (poly_w12b3 has about 210 per kept neuron). Track E writes `r3/bitmap/L/arch.json` (layer sizes, per-neuron source lists after pruning, sha256 of the source lists) within its first hours; D and F must check their wiring against that sha256 and stop if it differs. If `L` does not meet timing at 300 MHz in the link, E relinks at 200 MHz and reports both.

---

## Track D: runtime-writable baselines (LUTRAM, CFGLUT5)

**Goal:** the comparison every reviewer will ask for. Tables that the running circuit can rewrite itself need no reconfiguration. What do they cost in area, timing and capacity, and how fast is an update?

**D1. Two generators** (`r3/rtw/gen_lutram.py`, `r3/rtw/gen_cfglut.py`), from the same IR as `r2/rq1/ir.py`. The neuron wiring, pipeline registers and output format must equal the R2 trained and template netlists, so that only the table implementation differs.
- **LUTRAM:** each table is distributed RAM with an asynchronous read at the neuron's input bits and a synchronous write port, inferred from behavioural Verilog with `(* ram_style = "distributed" *)`. One shared write bus: `wr_en`, `wr_table` (table id), `wr_addr` (entry), `wr_data` (one entry). Check in the utilisation report that Vivado maps every table to LUTRAM primitives (RAM64M8, RAM64X1D, RAM32M16 or similar) and not to registers or BRAM. Report which primitives it chose.
- **CFGLUT5:** one 64-entry, 1-bit slice = 2 `CFGLUT5` (O6) + `MUXF7`, then the template's MUXF7/MUXF8 and LUT mux tree above 64 entries. Reload through `CDI`/`CDO` daisy chains with `CE`. One chain per neuron is the default. The shift order and the meaning of the 32 bits come from the UltraScale Libraries Guide (UG974) and the CLB user guide (UG574). Cite the page in a comment. Report the cycles per full reload (32 × chain length).
- Both: `DONT_TOUCH` only where needed to stop Vivado folding the tables (none should be needed for LUTRAM). State any constraint used.

**D2. Models:** `poly_w6`, `poly_w8`, `poly_w10`, `poly_w12`, `poly_w12b3`, `dwn_md1`, `kan_openml` from R2 (their IRs and trained tables in `r2/rq1`), plus `L` (random contents, since these netlists are content-independent too). The KANELÉ wrapper uses its existing tables through the same IR; if that is not possible, state why and drop it.

**D3. OOC builds** with the R2 flow (`r2/rq1/build.tcl` copied, 3.333 ns, same synth/opt/place/route/phys_opt). Record:
- LUT total, split into LUT as logic and LUT as memory;
- FF, F7/F8, CARRY8, SLICEL/SLICEM used;
- WNS and the place/route times.

Compare in one table with the R2 trained and template numbers for the same model (`r2/rq1/results_pr/summary.csv`).

**D4. Functional check** (post-route funcsim netlist, xsim, as in R2):
1. Load model A's tables through the write port (LUTRAM) or chains (CFGLUT5) in the testbench.
2. Run ≥10k vectors against the golden: 0 mismatches.
3. Rewrite to a second content set B (random-like, `ir.random_like`) and run again against B's golden: 0 mismatches.
4. Negative control: the A-loaded netlist against the B golden must mismatch.

For `L`, run steps 1 to 4 with two random content sets.

**D5. Capacity and update time:**
- **Capacity:** from `report_utilization` on xcu50, the available SLICEM LUTs (LUT-as-memory capacity) against all LUTs. Give the largest model of each kind the device holds: template, LUTRAM, CFGLUT5.
- **Update time in cycles** for each model: LUTRAM = entries written / write ports; CFGLUT5 = 32 × longest chain. Convert at the achieved clock.
- **Bytes per update:** what the host must send.

**D6. One card kernel (prepared, main session submits):** the LUTRAM version of `kan_openml` (or of `poly_w10` if KANELÉ was dropped in D2) as an RTL kernel in a `v++` link with the R1 `mm2s`/`s2mm` movers. Add a table-write stream (a third mover or an AXI-lite register file; choose the simpler and say why). Host `r3/rtw/host_rtw.cpp`:
1. load `design.xclbin`;
2. write tables A and time the write (host wall clock, plus a kernel cycle counter if cheap);
3. run the inference input and compare with `expected_A.bin`;
4. write tables B, run, compare with `expected_B.bin`.

Exit 0 only if both compare with 0 mismatches. Use the R1 link flow (`r1/hw/link.sh` flags); one link only.

**Deliverables:** `r3/rtw/` (generators, Tcl, sbatch, `results/summary.csv`, `RESULTS.md` with claims ledger), card folder `~/lutnn_r3/rtw/card/lutram_<model>/`.

---

## Track E: bitstream track (difference bitstream, downtime, frame census, FFFF rule, large template)

**Goal:** turn the 2 to 3 s patch into a short load, show the method on a third, much larger template of a different family, and close the open points of R2 Track A.

Reuse `r2/bitmap/*` by import (add `r2/bitmap` to `sys.path`) or copy into `r3/bitmap/`; never edit `r2/bitmap/`.

**E1. Frame census (item 8, offline).** For t3, cbt1 and later `L`, from the maps:
- the frames that hold any table INIT bit;
- the frames that change for the real patches (A vs Brand, Bpert vs Brand);
- the size of a minimal update in frames and bytes, against the full ULP partial bitstream size.

Table in `RESULTS.md`.

**E2. Vivado-free difference bitstream (item 2).** `r3/bitmap/bitdiff.py <template.bit> <map.npz> <patch.txt> -o diff.bit` writes a partial bitstream with the same header and command structure as the template's, but writing only the frames that differ from the template. It has its own FAR/FDRI packets, per-frame ECC from `r2/bitmap`, and a correct CRC (or no CRC check, if the template's structure allows it; say which).

Validation, all required:
1. **Frame-image simulator:** start from the template's decoded frame image (`r2/bitmap/framedec.py`, the decoder that does not use the layout model), apply every frame write in `diff.bit`, and check that the result equals the decoded frame image of the full patched bitstream (`bitpatch.py` output, already byte-equal to Vivado).
2. The CRC check word in `diff.bit` equals the value the device computes. Use the CRC model reproduced in R2 over the words written.
3. Compare the frame set with Vivado's `-reference_bitfile` difference bitstream for the same patch (R2 A6 made one for t3; regenerate for cbt1 if cheap). The frame sets should match or be a documented subset or superset.
4. A negative test: a corrupted `diff.bit` (one data word flipped) fails check 1.

Package `diff.bit` into an xclbin with the same sections as the patched full xclbin, BITSTREAM replaced. Check that the xclbin UUID differs from the template's. If XRT would skip the load for an unchanged UUID, record how the UUID is set.

**E3. Downtime on the card (item 2, prepared, main session submits).** Host `r3/bitmap/swap_host.cpp`:
1. Load `design.xclbin` (the t3 template, Brand), run, and compare with `expected_Brand.bin`.
2. Load `next.xclbin` (an input; the full patched t3 → A from `bitpatch.py`), timing the load, run, and compare with `expected_A.bin`.
3. Report the time from the last Brand output to the first A output, the load time and the buffer re-setup time, separately.

Second folder, same host: `next.xclbin` = the E2 difference xclbin for t3 → A. The card currently holds the template from step 1, so the difference applies to a known state.

The difference-bitstream submission carries more risk to the shared card than a normal one. The main session asks the user before submitting it. The folder's `expect.txt` must say what a failed load is expected to look like.

**E4. FFFF rule (item 7).** The rule decides only how frames are grouped into multi-frame writes (layout), not their contents.
1. For t3 V2 (the one held-out set that exercises the rule), write the bitstream with the rule inverted.
2. Show with the independent decoder that its frame image equals the Vivado bitstream's.
3. Prepare a card folder for it (main session decides whether to submit).
4. Spend at most 2 h on finding why Vivado does this (for example compression or MFWR behaviour in UG570, or reading the prjxray/prjuray writer). Report what was found, or that nothing was found.

**E5. Large third template `L` (items 4 and 7).**
1. `arch.json` first (see "Large architecture" above).
2. Template RTL with the R2 generator (pruned, dense random contents, seed recorded), wrapped as an RTL kernel like `r1/hw/kan_axis.v`. The input is the quantised codes, 16 × 3 bits; the output is 5 × 4 bits. The `lock.tcl` pre-hook covers all table LUTs.
3. One `v++` link at 300 MHz (200 MHz fallback).
4. Learn the map with the R2 procedure (`r2/bitmap/learn.tcl`/`learn.py` copied). Report runs and wall time against R2 (about 30 runs, 2.3 to 3.1 h).
5. Held-out check: ≥5 content sets not used for learning (random sets, plus F's trained `L` once available), `bitpatch.py` byte-identical to fresh Vivado `write_bitstream -cell level0_i/ulp` apart from the header date and time.
6. Timing (median of 5, with and without read-back check): `bitpatch.py` + `xclbinutil` on `L`, against t3/cbt1. Also report the E1 census for `L` and the E2 difference bitstream size.
7. Golden expected outputs for the card from the R2 `ir.py` golden: Brand, one random set, and trained `L` when F delivers it.
8. Card folders: template `L` (Brand) and `bitpatch.py` → trained `L` (or random A if F is late).
9. **Build-time pair:** once F's trained `L` exists, one traditional link of trained `L` (trained-netlist RTL from the R2 generator, same wrapper, same flags) and one more template link. Run them sequentially on one node, logging `uptime` as in R2 C5. Report wall time and per-phase times, against the 7% found in R2 for the 781-LUT kernel.

**Deliverables:** `r3/bitmap/` (`bitdiff.py`, `swap_host.cpp`, census and validation scripts, `L/arch.json`, map for `L` with checksum if over 20 MB, `RESULTS.md` with claims ledger); card folders under `~/lutnn_r3/bitmap/card/`.

---

## Track F: faithful family models and the trained large model

**Goal:** remove the "not the real models" objection. Port the published architectures and recipes, reach their accuracy (or explain the gap), then rerun the R2 cost measurement on them.

**F1. Ports** (`r3/fam/`):
- Clone (read-only, scratch directory) the official PolyLUT (github.com/MartaAndronic/PolyLUT), NeuraLUT (github.com/MartaAndronic/NeuraLUT) and DWN (github.com/alanbacellar/DWN) repositories.
- Port the JSC model definitions to pure torch. Brevitas quantisers become straight-through quantisers with the same bit widths, scaling and rounding. DWN's learnable mapping and EFD come from the official code; a CUDA extension is ported to pure torch.
- List every difference from the official code in `RESULTS.md`.
- **Configurations** (from the repositories' config files, quoted with file and line):
  - PolyLUT JSC-M Lite and the largest JSC model whose table width is ≤ 12;
  - NeuraLUT JSC-2L (and JSC-5L if its width is ≤ 12);
  - DWN JSC sm and md.

  A configuration above width 12 is skipped, with the reason.
- **Data:** the R2 split (`r2/rq1/jsc.py`, the KANELÉ copy of OpenML 42468) unless the official code uses a different split; if it does, use the official one and say so.
- **Recipe:** epochs, learning rate, schedule and batch size from the official configs. Pick the checkpoint on validation; read test once.
- **GPU budget:** 16 h in total (RTX 3070 Ti, 8 GB). If a published recipe does not fit, shorten it and report the accuracy cost.

**F2. Accuracy table:** test accuracy against published numbers (paper, table and row). The target is within 1 point. A larger gap is reported with what was tried and the likely cause.

**F3. IR and cost:** convert each faithful model into the `r2/rq1/ir.py` format.
- The integer golden must equal the float model on 100% of validation predictions; any disagreement is a bug to fix, not to report around.
- Then the R2 flow: trained vs template, pruned, OOC 3.333 ns, post-route sim, 0 mismatches on ≥10k vectors, negative control.
- Add the results to a copy of the R2 summary table and cost-vs-width plot (`r3/fam/cost_vs_width.png`, R2 points greyed).

**F4. Trained `L`:**
1. Train architecture `L` (wiring from `arch.json`; check the sha256) with the faithful PolyLUT recipe from F1, at the same F, beta and degree as JSC-M Lite. If the faithful port is not ready, use the R2 `train_fams.py` recipe and say so.
2. Report the accuracy.
3. Write the trained tables in `ir.py` format to `r3/fam/L/`, where E picks them up.
4. Run the trained-vs-template OOC build for `L` (gives the large-model ratio).

**Deliverables:** `r3/fam/` (ports, configs, training logs, `results/summary.csv`, plot, `RESULTS.md` with claims ledger), `r3/fam/L/` tables.

---

## Track G: related work, comparison table, amortisation

**G1. Related work notes** (`r3/related/related.md`, `r3/related/refs.bib`). Every entry has title, authors, venue, year and an arXiv ID or DOI, **checked by fetching the arXiv or publisher page**; the URL and the date checked go in `refs_checked.csv`. Nothing is cited from memory alone. Coverage:
- **LUT-NNs:** LogicNets, PolyLUT, PolyLUT-Add, NeuraLUT, DWN, KANELÉ, TreeLUT, HGQ-LUT, AmigoLUT if they exist, LUTNet.
- **Bitstream manipulation:** JBits, bitman, byteman, BIL, RapidWright, prjxray, prjuray, project Icestorm / Trellis.
- **Partial reconfiguration:** DFX, difference-based PR, and partial reconfiguration latency studies.
- **Runtime-writable LUTs:** CFGLUT5 and LUTRAM used for reconfigurable logic, crypto and NNs.
- **Updating models in deployment:** online learning and continual learning on FPGAs, and Level-1 trigger firmware practice (only claims with a source).

For each, two to three lines: what it does, and how this project differs.

**G2. Comparison table** (`r3/related/compare.md`). Rows: trained netlist (full rebuild), DFX partial reconfiguration of a rebuilt module, Vivado INIT patch (R1), `bitpatch.py` (R2), difference bitstream (E2), LUTRAM (D), CFGLUT5 (D), BRAM-based tables. Columns:
- what changes per update;
- update time (measured here, or cited, marked as such);
- whether a toolchain is needed at deployment;
- timing closure per update;
- area cost;
- service interruption;
- device support.

Cells come from R1/R2 files now; D and E cells are filled at the end from their `RESULTS.md` files, or left as "pending D" or "pending E".

**G3. One build, N models** (`r3/related/amortise.py`, stdlib only, with an assert-based self-check). Total time to deploy N models as:
- N traditional links;
- one template link plus map plus N `bitpatch.py` runs;
- one link plus N LUTRAM writes (when D delivers).

Use R2 C5 link times, R2 map times and R2 patch/load times, with the source file of each number. Make a table for N = 1, 10, 100, 1000, plus a plot.

**Deliverables:** `r3/related/` with the files above.

---

## Card runs (main session only)

| # | Folder | What | Gate |
|---|---|---|---|
| 1 | `bitmap/card/swap_full` | template → full patched load, downtime | approved |
| 2 | `bitmap/card/swap_diff` | template → difference bitstream load | **ask user first** |
| 3 | `bitmap/card/ffff_inv` | inverted-rule t3 V2 bitstream | approved, optional |
| 4 | `bitmap/card/L_brand` | large template, Brand | approved |
| 5 | `bitmap/card/L_trained` | large template patched by `bitpatch.py` | approved |
| 6 | `rtw/card/lutram_*` | LUTRAM kernel, write A, run, write B, run | approved |

Each starts with `fpga-submit --check`.

## Review (main session)

For each track:
1. Read `RESULTS.md` and its claims ledger, and spot-check claims against files and logs.
2. Re-run the selftests and one independent check per track:
   - D: one funcsim log and one utilisation report, plus the A→B rewrite on one model;
   - E: rerun the frame-image simulator on `diff.bit`, plus byte-compare one held-out `L` bitstream;
   - F: recompute one test accuracy from the golden, plus the float–integer agreement;
   - G: fetch 5 random references and check every field.
3. Review the code for correctness: write-port semantics, CFGLUT5 shift order, CRC, wiring hash, leakage in training.
4. Run the card folders.
5. Commit per track; merge when all four pass. Then the main session writes `CProj_research.md` §19 and updates `progress.md`.

---

## Track H (added 1 Nov): byteman / bitman against `bitpatch.py`

**Goal:** a direct, measured answer to "existing open-source bitstream tools already support UltraScale+. What does `bitpatch.py` add?"

**H1. Get the tools** (read-only clones in the scratch directory given in the prompt). Build byteman from source with the local `g++`/`make`/`cmake`: no `sudo`, no system install, nothing in the repo. Find bitman's source (github or the authors' page). If no source or binary is public, record that with URLs and stop bitman there.

**H2. Capability table, tested on the real files.** Use the R2 t3 template bitstream and `bitpatch.py`'s t3 → A output. Copy them from `~/lutnn_r2/bitmap/work/` and `~/lutnn_r2/bitmap/bp/`, or regenerate with `bitpatch.py` locally. Test each item and report yes, no or partial, with the command and output:
1. recognises the xcu50 / VU35P device;
2. parses the ULP partial bitstream, which is compressed and uses multi-frame writes;
3. can read and write single frames or bits;
4. knows the logical-to-physical LUT INIT mapping for this device, or needs an external map such as ours;
5. recomputes ECC and CRC;
6. writes a partial or difference bitstream.

**H3. Equivalent update with each tool, if possible.** Produce t3 → A with the tool, using `r2/bitmap` maps for the bit positions if the tool has no LUT map. Decode the result with the independent `r2/bitmap/framedec.py`, compare its frame image with Vivado's or `bitpatch.py`'s, and time it (median of 5). Byte-identity is not required; an equal frame image is. Do not attempt card runs and do not prepare card folders.

**H4. Write-up** in `r3/bytetools/RESULTS.md` (impersonal voice, claims ledger): the capability table, the timing, and one paragraph on what `bitpatch.py` adds and what it does not. Rules as in the ground rules: no `fpga-submit`, no git, no package installs; Slurm only if Vivado is needed, which it should not be.
