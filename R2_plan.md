# R2 + R3 plan (31 Oct 2026): finishing the project, CFGLUT5/LUTRAM and RQ2 out of scope

Scope: everything in `progress.md` §5 except runtime-writable LUTs (CFGLUT5/LUTRAM) and RQ2 (template-aware training), which become future work.

- **R2** (this PR) runs three independent tracks in parallel.
- **R3** (next PR) needs R2's outputs: the end-to-end demo, the partial-bitstream load attempt, and the paper.

## Ground rules (all tracks)

- **Cluster (`ssh fpga`):**
  - Slurm only: `-A cs2401 -p debug -x node04,node05`. Never build on the login node. Run `source ~/lutnn_r0/smoke/env.sh` first.
  - At most 2 concurrent jobs per track.
  - Quota is 20 GB, with 11.8 GB used on 31 Oct. Track A may use up to 4 GB under `~/lutnn_r2/bitmap/`, Track C up to 3 GB under `~/lutnn_r2/rq1/`.
  - Delete `.Xil/`, run directories and scratch bitstreams once they have been measured.
  - Never touch `~/gemm_*`, `~/MiniProject_FPGA`, `~/rw`, `~/lutnn_r0` or `~/lutnn_r1`. Read and copy from them only.
- **Off-limits:**
  - never use the course GEMM grader or `~/token.txt`;
  - card runs go only through `fpga-submit` (Track A rules below);
  - never probe the gate.
- **Local Python:** `/usr/bin/python3.12` only (torch+CUDA on an RTX 3070 Ti, pandas, sklearn, pyarrow). Install no packages.
- **Git:** no `git add`, `commit` or `push` by subagents. The main session reviews and commits each track.
- **Shared files:** each track writes only inside its own directory (`r2/bitmap/`, `r2/drift/`, `r2/rq1/`). Two exceptions:
  - Track B rewords the R1 RQ3 claims;
  - no track edits `CProj_research.md`. §18 is written by the main session after review.
- **Honesty:**
  - report every number from a log or file in the repo;
  - state failures and skipped steps plainly;
  - choose no hyperparameters on test data.
  - Each track's `RESULTS.md` ends with a **Claims ledger**: a table of claim → exact file and line (or command) that proves it. The reviewer spot-checks from this ledger.
- **Writing:** `RESULTS.md` files use an impersonal voice (no I/we/you), no em dashes, and tables for numbers.

---

## Track A: seconds-scale updates without Vivado (the main systems result)

**Goal:** given a routed template and new table contents, write the patched ULP partial bitstream directly in Python, byte-identical to Vivado's output, in seconds.

**Key fact:** the template's LUT sites never change. A map is needed only for the cells the template uses, learnt once per template, the same way the template build itself is a one-off cost.

Inputs:
- OpenML template t3 and CERNBox template cbt1 (routed DCPs, `.bit` files and xclbins in `~/lutnn_r1/hw/`);
- patch files `r0/lutnn/gen_openml/patch_*.txt` and `gen_cernbox/patch_*.txt`;
- the R0 tools `bitdiff.py`, `rwcmp.py` and `patch_bit.tcl`, and the R1 `patch_hw.tcl`.

**A1. prjuray coverage (≤1 h).** Check whether prjuray / prjuray-db (GitHub) covers xcu50 or VU35P/VU37P. Record the answer with the URLs as evidence. If it does not, the plan below stands; it needs no external database.

**A2. Bitstream anatomy.** For the t3 template `.bit` and the Vivado-patched `.bit`, record:
- the header;
- the sync word;
- the command sequence (FAR, FDRI, multi-frame writes);
- compression on or off;
- the per-frame ECC words;
- the CRC commands;
- the frame length in words.

Decode the existing 7,699-byte diff (template vs patched-to-A) into frame and word positions, and classify each changed bit as data, ECC or CRC. Write all this to `r2/bitmap/ANATOMY.md`, with the parser in `r2/bitmap/bitparse.py`.

**A3. Learn the map on the real template.**
- Do this in one persistent Vivado session (Slurm batch job): open the DCP once, then set INIT on chosen cells and run `write_bitstream -cell level0_i/ulp` per run.
- Use group testing, binary-coded across runs and with complement runs, to recover, for every (cell, logical INIT bit), the set of bitstream data bits it controls.
  - LUTs with fewer than 6 inputs replicate bits, so the mapping is one-to-many.
  - LUT5/LUT6_2 pairs share one physical LUT.
- ECC and CRC: both are affine over GF(2) in the frame data. Either solve them from the runs, or implement the documented or open-source algorithm (UG570, or reading prjxray/prjuray source; read only, install nothing).
  - If the CRC cannot be reproduced, fall back to writing both the template and the golden bitstreams with `BITSTREAM.GENERAL.CRC Disable`, and state that.
- Save the map compactly in `r2/bitmap/maps/<template>.npz`. Small maps go in the repo; maps over 20 MB stay on the cluster with a checksum in the repo.

**A4. Writer.** `r2/bitmap/bitpatch.py <template.bit> <map.npz> <patch.txt> -o out.bit` patches the data bits, fixes the affected frames' ECC and the CRC, and keeps the header. Then run `xclbinutil --replace-section BITSTREAM:RAW:out.bit`.

Add a `--selftest` that fails if:
- an empty patch does not reproduce the template;
- a single-bit patch does not flip exactly the mapped bits.

**A5. Verification (pass/fail, all required):**

1. **Held-out content sets** (not used in A3): t3 → model A, t3 → Brand, t3 → Bpert or Brand2, cbt1 → A, cbt1 → Brand.
   - `bitpatch.py` output must be byte-identical to a fresh Vivado `write_bitstream` of the same contents, from the sync word to the end of the file.
   - Header differences (date and time strings) are listed and must be the only differences.
2. **Map coverage:** every LUT cell named in the patch files has a complete entry; report counts.
3. **Timing:** wall time for patch plus xclbinutil, median of 5, separately for t3 and cbt1. Compare with the R1 Vivado patch path (8.7 and 9.0 min).
4. **Card runs** (only if the gate looks healthy):
   - Run `sinfo -n node08` first. If node08 is drained or down, skip all card runs and say so.
   - Otherwise run `fpga-submit --check`, then make ONE submission: the pending CERNBox job (template cbt1, command in `r1/hw/RESULTS.md`).
   - If that fails with the sandbox error, stop all card work.
   - If it succeeds, make at most 2 more submissions: the bitpatch-built xclbins for t3 → A and cbt1 → A. Compare against `expected_*.bin` (0 mismatches expected).

**A6. Secondary speed baselines** (same Vivado session, cheap):
- Persistent session: per-update time for 3 consecutive updates (INIT then write_bitstream) without reopening the DCP.
- Whether `write_bitstream -cell ... -reference_bitfile` (difference bitstream) works for a ULP cell bitstream; if so, its time and size.

**Deliverables:** `r2/bitmap/{bitparse.py,bitpatch.py,learn.tcl,learn.py,...,ANATOMY.md,RESULTS.md}` with a claims ledger.

---

## Track B: RQ3 on clean, complete data

**Goal:** a fair test of whether more frequent table updates help. The first requirement is data on which a frozen model degrades.

**B0. Reword R1.** In `r1/drift/RESULTS.md` (Verdict) and the RQ3 lines of `progress.md`, change "frequent updating did not help" to "inconclusive on this data". The reasons are:
- the frozen model showed no decay (per-day MCC trend CIs contain 0);
- the 15 min and 1 h policies made identical updates because the data comes in hourly chunks;
- about 7% of trades were retained.

Keep every number. Write the §17 rewording as a suggested diff in `r2/drift/cproj_s17.diff`; the main session applies it.

**B1. Screen the same HF dataset's other exchanges** (`Goooddy/crypto-lob-stream`, `trades/<exchange>/...`).
- Take one month per exchange-asset, or fewer if the files are large.
- Measure trade-id continuity per hour (retained fraction, chunks per hour), the same check that found the Binance bug.
- Output: a table in `r2/drift/RESULTS.md`. Delete the downloads after screening.

**B2. Primary data:** Binance public 1-second klines, spot, from `https://data.binance.vision/data/spot/daily/klines/<SYM>/1s/<SYM>-1s-YYYY-MM-DD.zip`.
- Symbols BTCUSDT, ETHUSDT, SOLUSDT; dates 2024-01-01 to 2025-12-31 (2.3 MB/day zipped).
- Store under `~/data/binance_1s/` (outside the repo). Convert to one parquet per symbol-month, then delete the zips.
- Check completeness: rows per day against 86,400, list gaps, and note the timestamp unit (µs or ms changed in 2025).
- If B1 finds a clean exchange that has an order book, report it, but B2 stays the primary dataset unless the order book clearly adds value. Justify any switch in writing.

**B3. Features and label.** Port the R1 features (`r1/drift/bars.py`) to klines:
- returns;
- taker-buy imbalance;
- signed notional;
- trade counts;
- VWAP (quote volume over volume) minus close;
- realised volatility.

Label: 3-class sign of the close-to-close change over 10 s (as R1) and over 60 s (second task). Set the flat threshold as the 1/3 quantile of |r| on the initial window only. Keep every feature causal and add a selftest that asserts it, for example that shifting future rows leaves past features unchanged.

**B4. Model.** Keep the R1 LUT-network architecture: per-edge 64-entry tables, frozen connectivity and quantisers, updates change table contents only. It must still map to the KANELÉ-style template for R3. Logistic regression and sklearn `HistGradientBoostingClassifier` are reference baselines. Sample-weight or subsample if a full-resolution 2-year run is too slow, and document it.

**B5. Protocol (fixed before looking at test results):**
- **Periods:**
  - initial training: 2024-01 (first 3 weeks train, last week early-stop validation);
  - recipe-tuning validation: 2024-02 to 2024-03;
  - test: 2024-04 to 2025-12, never used for any choice.
- **Decay check first:** a frozen model's weekly MCC over the test period; a trend slope with a bootstrap CI; MCC by volatility regime (tertiles of realised volatility from the initial window).
- **Oracle:** for each test week, a model trained on that week with hour-blocked 2-fold cross-fitting. This bounds the gain any update can give.
- **Policies:**
  - never;
  - periodic full retrain (monthly, weekly, daily) on a trailing window;
  - fine-tune at 1 d, 6 h, 1 h, 15 min and 5 min.
  - Fine-tune recipe per interval (lr, epochs, window length, replay share of older data) chosen on the validation period from a small grid of 8 or fewer per interval. Log the grid and the choice.
- **Scoring:** a block is scored by the model produced before the block starts. A sample whose label horizon crosses the update time is never in that update's training set.
- **Placebo:** labels shuffled across days within the training window of each update, under the best policy. Its gain over `never` must be about 0, or leakage exists.
- **Overfitting:** log training loss vs next-block live loss for every update.
- **Seeds and statistics:** 3 seeds; paired week-bootstrap 95% CIs against `never` (2,000 resamples).
- **Metrics:** MCC (primary), macro-F1, accuracy.

**B6. Report.** In `r2/drift/RESULTS.md`, include:
- the data screen;
- the decay check;
- the headroom (oracle minus never);
- the policy table;
- the best interval with its CI, or the honest statement that no interval helps on this data;
- the placebo result;
- `metric_vs_interval.png`.

Code goes in `r2/drift/`, results (small CSVs and figures) in `r2/drift/results/`.

---

## Track C: RQ1 across LUT-network families, plus clean build timings

**Goal:** what updatability costs (area, timing) for each family, measured as a content-independent template against a netlist synthesised for one trained model, and how that cost depends on table width.

**C1. Families,** implemented minimally in torch (no new packages). One shared dataset: the OpenML jet-tagging set used in R0 (check how `r0/lutnn/gen_openml` got it).

| Family | Neuron/table | Width in input bits |
|---|---|---|
| KANELÉ | per-edge univariate tables | 6–8 (reuse R0 generator) |
| PolyLUT | degree-2 polynomial over F inputs of β bits, enumerated to a table | F·β = 6, 8, 10, 12 |
| NeuraLUT | small MLP over F inputs of β bits, enumerated | F·β = 6, 8, 10, 12 |
| DWN | LUT6 nodes on thermometer-coded inputs | 6 |

- Two model sizes per family where it makes sense.
- Report each model's accuracy next to the published numbers for that family on JSC, as a sanity check. A model that is far below them must be flagged, not hidden.
- HGQ-LUT: out of scope unless it maps exactly onto one of the rows (say which and why).

**C2. Hardware, two netlists per model on xcu50 (out-of-context, same clock target as the CP1 kernel):**
1. **Trained:** contents as constants, normal synthesis (Vivado may optimise them away).
2. **Template:** the R0 template style (explicit LUT6/MUXF7/F8, DONT_TOUCH, LOCK_PINS), built with dense random contents, then patched to the trained contents.

Record LUTs, FFs, MUXFx, CARRY, WNS and the place/route times.

**C3. RQ0 across families:** after patching, the template's post-route netlist simulation must match the Python golden model on at least 10k random input vectors (exhaustive where the input space is small), 0 mismatches. Report per model.

**C4. Cost curve.** Plot template/trained LUT ratio and ΔWNS against table input width (all families on one plot). Compare with the R0 smooth-table curve (1.14/1.33/1.77/2.85× for k = 6/8/10/12).

**C5. Clean build timings** (last, after C2 frees the nodes):
- OpenML: template link ×2 and traditional link ×2, run sequentially on one node that is `idle` in `sinfo` at submission. No `--exclusive` unless the user approves it.
- Log `uptime` at start and every 5 min. Take per-phase times (synth, opt, place, route, bitgen) from the Vivado logs.
- Report against the R1 numbers (40.7–73.8 min).

**Deliverables:** `r2/rq1/` (generators, Tcl, sbatch scripts, `results/*.csv`, `cost_vs_width.png`, `RESULTS.md` with a claims ledger).

---

## R3 (next PR, after R2 review)

1. **End-to-end demo:**
   - build a template for the Track B model (one link);
   - replay the test period: detect drift → update tables on the GPU → `bitpatch.py` → xclbin;
   - verify on the card for a few versions, bit-exact against software, when the gate works;
   - report the timeline: train time + patch time + load time.
2. **Partial or difference bitstream load on the U50:** one attempt if the gate works and A6 found a usable difference bitstream; otherwise documented as blocked.
3. **Paper:** LaTeX in `reports/paper/`, covering RQ0, RQ1 and RQ3 plus update speed. Out of scope: CFGLUT5/LUTRAM and RQ2.

## Review (main session)

For each track:
1. Read `RESULTS.md` and its claims ledger.
2. Spot-check the claims against their files and logs.
3. Re-run the selftests and one independent check:
   - A: byte-compare one held-out bitstream;
   - B: the leakage selftest, plus recomputing one CI from the CSVs;
   - C: one simulation log, plus one utilisation report.
4. Review the code for correctness and leakage.
5. Commit per track. Merge when all three pass.
