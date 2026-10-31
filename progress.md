# Progress: Fast-Updatable LUT Neural Networks (status 27 Oct 2026)

Detailed records: `CProj_research.md` (§15 R0, §16 Checkpoint 1, §17 R1), `feasibility_study.md`, `r0/hw/hw_checkpoint1.md`, `r1/hw/RESULTS.md`, `r1/drift/RESULTS.md`.

## 1. Project in brief

A LUT neural network (here KANELÉ) compiles a trained model into FPGA lookup tables. Any change to the model normally requires synthesis, placement and routing again, about an hour per build. The project builds a **template** once: every table input is wired, and every table LUT can hold arbitrary contents. A model update then rewrites the LUT contents (LUT6 INIT values) in the routed design and skips recompilation.

Research questions:
- **RQ0:** Can the LUT contents of a routed design be rewritten and still give a bit-exact network?
- **RQ1:** What does updatability cost in area, Fmax and latency, across LUT-network families and update methods?
- **RQ2:** Can training shape a network to fit a cheaper template, and at what accuracy cost?
- **RQ3:** On drifting data, do frequent fine-tunes beat a frozen model, and is fine-tune plus deployment time shorter than the drift timescale?

## 2. Work completed

### 2.1 R0: feasibility in Vivado (13 Oct, xcvu9p, no hardware)
- Templates were built from KANELÉ's pretrained OpenML model (781 table LUT6) and CERNBox model (5,416 table LUT6).
- **Bit-exact:**
  - every INIT read back correctly;
  - placement, routing and utilisation stayed unchanged;
  - the post-route netlist matched the original KANELÉ RTL on 20,040 inputs;
  - the patched bitstream was byte-identical to a fresh compile.
- **Update time (full chip, with bitstream):** the patch path took 79–192 s against 224–1,639 s for a full recompile. The speed-up grows with design size:

  | Design size (table LUT6) | 2k | OpenML (781) | 25k | 98k |
  |---|---|---|---|---|
  | Patch path vs full recompile | 2.9× | 3.1× | 7.5× | 8.5× |

- **Area cost of the template** (template LUTs ÷ normal-build LUTs):

  | Table contents | Ratio |
  |---|---|
  | Real KANELÉ tables | 1.06–1.33× |
  | Smooth tables, 6-input | 1.14× |
  | Smooth tables, 8-input | 1.33× |
  | Smooth tables, 10-input | 1.77× |
  | Smooth tables, 12-input | 2.85× |
  | Random contents | about 1× |
- **Dense template contents are required.** A template built from the trained (sparse) tables lost timing after patching: slack went from +0.012 ns to −0.299 ns. A template built with dense random contents keeps the same slack whatever the patched contents.
- **Difference-based partial bitstream:** Vivado wrote a 103 KB file (0.13% of the full bitstream) for the OpenML update in 41.9 s. Loading it was not tested.
- **RapidWright 2026.1.1** does not write LUT contents through `updateUserStateBits` (details in §4.4).

### 2.2 Checkpoint 1: first run on a real Alveo U50 (23 Oct)
- The OpenML template ran at 300 MHz behind an AXI-stream wrapper with HLS data movers. The `v++` link took 61.6 min (first build) and 40.7 min (second build).
- **Card runs** (65,536 inputs each):

  | Run | Design on the card | Outputs differing from its own model | Outputs differing from the other model |
  |---|---|---|---|
  | 1 | Template as built | **0** | 65,533 (vs model A) |
  | 2 | Same routed design, contents patched to model A, no recompilation | **0** | 65,533 (vs template contents) |

- **Patch path:** 453 s (7.5 min), against 40.7–61.6 min for a link, a 5.4–8.1× speed-up.

  | Step | Time |
  |---|---|
  | Open routed checkpoint | 136 s |
  | Set INIT (the content change) | 0.5 s |
  | Write partial bitstream | 316 s |
  | `xclbinutil` swap | 0.4 s |
- **Routed-design checks:** INIT readback 781/781, 0 unrouted nets, WNS +0.055 ns.
- **Card metrics:** xclbin load 3.47 s, kernel time 0.27–0.33 ms for 65,536 samples.

### 2.3 R1: hardware baselines, CERNBox scaling, RQ3 pilot (26 Oct, PR #1, merged)

**Hardware baselines and scaling**

| Model | Full build (`v++` link) | Patch path | Speed-up |
|---|---|---|---|
| OpenML, template (781 LUT6) | 40.7, 61.6, 73.8 min | 7.5 min (CP1), 8.7 min (R1) | 5.4–8.4× |
| OpenML, normal build of model A (original KANELÉ ROM RTL) | 69.4, 69.9 min | (not applicable) | 7.9–8.0× against the 8.7 min patch |
| CERNBox, template (5,416 LUT6) | 59.4 min | 9.0 min | 6.6× |

- **Template and normal builds take the same time.** The spread between identical template builds is larger than any template-vs-normal difference.
- **The patch path barely grows with model size:** +3% time for 6.9× more table LUTs.
- **Changing the LUT contents takes 0.7 s (OpenML) and 4.9 s (CERNBox).** Opening the checkpoint (about 150 s) and writing the bitstream (about 375 s) take the rest.
- **CERNBox checks before the card:**
  - kernel latency of 7 cycles confirmed by two-seed simulation;
  - template RTL matches the reference (0 of 65,536 outputs differ);
  - model A differs from the template contents in 65,531 outputs;
  - after patching: INIT readback 5,416/5,416, 0 unrouted nets, WNS +0.055 ns.
- **The CERNBox card runs did not happen** (§4.1).

**RQ3 pilot (Binance spot trades, BTC/ETH/SOL, June–August 2026)**
- **Model:** a template-compatible net with frozen connectivity and quantisers, 6-bit tables, 48 hidden units and fan-in 6. A logistic-regression baseline was run alongside.
- **Evaluation:**
  - a 7-day initial window, then 82 live days, 3 seeds;
  - strictly causal walk-forward evaluation;
  - update policies: fine-tune every 5 min, 15 min, 1 h, 6 h or 1 d on a trailing 24 h window, or retrain daily on 7 d.
- **Leakage checks:**
  - a feature self-test corrupts all later trades and confirms earlier features stay bit-identical;
  - label threshold, quantiser, standardisation and connectivity are fitted on the initial window only;
  - training samples have labels complete before each update.
- **Outcome:** inconclusive on this data. No update policy beat the frozen model (17 of 18 update comparisons scored lower), but the frozen model showed no decay (per-day MCC trend CIs contain 0), the 15 min and 1 h policies made identical updates because the data comes in hourly chunks, and only about 7% of trades were retained. Section 4.3 explains why this does not answer RQ3.

  | Policy (pooled MCC, 3 seeds) | BTC | ETH | SOL |
  |---|---|---|---|
  | Never update | **0.232** | **0.196** | **0.169** |
  | Fine-tune every 1 d | 0.202 | 0.181 | 0.129 |
  | Fine-tune every 6 h | 0.212 | 0.193 | 0.151 |
  | Fine-tune every 1 h | 0.180 | 0.162 | 0.150 |
  | Fine-tune every 15 min | 0.179 | 0.163 | 0.150 |
  | Fine-tune every 5 min | 0.168 | 0.150 | 0.145 |
  | Retrain daily | 0.176 | 0.153 | 0.131 |
  | Logistic regression, never updated | 0.239 | 0.196 | 0.203 |
- **GPU cost per update:** 57–80 ms per fine-tune and 1–1.6 s per retrain. The 9 min hardware patch, not training, limits the update rate.

## 3. Findings to date

1. **RQ0 holds on real hardware.** LUT contents of a routed LUT-NN can be swapped without recompilation, and the U50 output matches the target model bit for bit.
2. **The current update path gives a 5–8× speed-up** (minutes, not seconds). Vivado overhead accounts for over 99% of the patch time; the content change itself takes under 5 s.
3. **Updatability costs little for narrow-table networks** such as KANELÉ (1.06–1.33× LUTs). The cost rises with table width.
4. **RQ3 remains open.** The pilot built and validated the evaluation pipeline but cannot answer the question on this dataset (§4.3).

## 4. Open issues, with evidence

| # | Issue | Impact | Cause (from evidence) | Needs |
|---|---|---|---|---|
| 4.1 | Gate rejects all submissions | CERNBox card runs not done | Gate host's Linux namespace limit is exhausted (`bwrap` ENOSPC) | Staff reset |
| 4.2 | Binance data retains about 7% of trades | RQ3 pilot crippled | Dataset pipeline's flush-overwrite bug hits every hour | A different dataset |
| 4.3 | RQ3 pilot inconclusive | RQ3 unanswered | Frozen model shows no decay; sub-hourly intervals untestable | Rerun on better data |
| 4.4 | Update takes minutes | Weak systems contribution | Vivado overhead (>99% of time); no tool writes LUT bits into the bitstream | Custom bit map; partial-bitstream load path |
| 4.5 | Build times noisy (40.7–73.8 min) | Template vs normal build unresolved | Contended shared nodes | Exclusive node |
| 4.6 | Kernel time varies (0.27–0.33 ms) | Minor | Not measured | Investigation |

### 4.1 The card-submission gate rejects all jobs
- **Symptom:** all 6 CERNBox submissions on 26 Oct (21:14–22:31 IST) were rejected before any user code ran.
- **Evidence:** gate logs in `r1/hw/results/gate_rejected/*/meta/`.

  | | 23 Oct (worked) | 26 Oct (6 attempts) |
  |---|---|---|
  | Bundle accepted, memory reserved | yes | yes |
  | `fpga-submit --check` | passed | passed |
  | `unpack` stage | `exit_code=0`, `status=ok`, peak RSS 17 MB | `exit_code=1`, `status=error:sandbox-setup`, peak RSS 0 |
  | Error | none | `bwrap: Creating new namespace failed: nesting depth or /proc/sys/user/max_*_namespaces exceeded (ENOSPC)` |

- **Cause:** the sandbox (`bwrap`) on the gate host could not create a Linux namespace because the host had reached its namespace limit. User code never started (peak RSS 0). The same kind of bundle passed this stage on 23 Oct.
- **Status:**
  - the CERNBox template (`kan_cbt1.xclbin`) and patched (`kan_cbA.xclbin`) designs wait in `~/lutnn_r1/hw/cb` on the cluster;
  - the retry command is in `r1/hw/RESULTS.md`;
  - two of the six attempts were retries one minute apart, and they spent gate quota without new information.

### 4.2 The Binance dataset retains about 7% of trades, against the 52–93% its README states
- **Symptom:** each hour holds one contiguous run of trade ids about 5 minutes long.
- **Evidence:** computed from `trade_id` continuity in the parquet files.

  | | June | July | August |
  |---|---|---|---|
  | README "estimated volume retained" | ~93% | ~88% | ~52% |
  | Measured share of trade ids present (BTC / ETH / SOL) | 7.3 / 7.2 / 7.2% | 7.6 / (not checked) / 7.3% | 7.4 / 7.4 / 7.4% |

  - July has 744 hours and exactly 744 contiguous chunks for BTC, and the same for SOL.
  - Each chunk starts at minute 52.4 of the hour (5–95% range 50.2–54.7) and ends at minute 57.4.
- **Cause:** the dataset README documents a bug in its v1 collection pipeline. Later flushes within the same clock hour overwrite earlier ones. One surviving window per hour, at the same position each hour, matches that bug affecting all hours rather than the 8–52% the dataset's audit reports. The hour list in `limitations_section.md` flags only hours narrower than this window.
- **Order-book files:** the depth files were not checked locally. The dataset's own table flags depth hours at 6.5–7.5% coverage, each starting at minute 54.
- **Consequences:**
  - about 4,000 usable samples per day;
  - update intervals of 1 h or shorter cannot be distinguished;
  - order-book features were dropped.

### 4.3 RQ3: the pilot is inconclusive and does not answer the question
The pilot supports one narrow statement: on this dataset, with this model and one fine-tune recipe, updating gave no gain. It does not show that frequent updates fail to help on drifting data, for three reasons.

1. **The test had no power to show a benefit.** Updating can only help when a frozen model degrades. The frozen model's per-day MCC showed no trend; each 95% confidence interval contains zero.

   | Asset | MCC, first half | MCC, second half | Trend per day [95% CI] |
   |---|---|---|---|
   | BTC | 0.170 | 0.169 | [−6.9e-4, +5.4e-4] |
   | ETH | 0.149 | 0.145 | [−7.0e-4, +4.1e-4] |
   | SOL | 0.107 | 0.095 | [−7.7e-4, +1.6e-4] |

   The inputs did drift without hurting the frozen model:
   - the mean per-day KS distance of the features to the initial window rose from 0.21 to 0.27;
   - the "flat" label share went from 33% in the initial window to 61–70% live.
2. **The data cannot test sub-hourly updates.** With one chunk per hour, the 15 min and 1 h policies fire on the same chunks:

   | Asset | MCC, 15 min | MCC, 1 h | Updates (both policies) |
   |---|---|---|---|
   | BTC | 0.179 | 0.180 | 1,437 |
   | ETH | 0.163 | 0.162 | 1,437 |
   | SOL | 0.150 | 0.150 | 1,437 |

   The short intervals, the core of RQ3, went untested.
3. **The setup had weaknesses unrelated to drift:**
   - trade-only features, with no order book;
   - a last-trade-price label that includes trades bouncing between the bid and ask prices;
   - about 4,000 samples per day;
   - one fine-tune recipe, untuned per interval;
   - 82 days of falling volatility.

**Not measured:** how much of the loss at short intervals comes from over-fitting to the trailing day. The 1 h policy runs 1,437 fine-tunes against 81 for the 1 d policy. Answering this needs training vs live loss logged per update.

**Reusable output:**
- the walk-forward harness and leakage self-test;
- the GPU update-cost measurement;
- the dataset-defect finding.

`r1/drift/RESULTS.md` now says "inconclusive on this data" (R2 Track B, B0). §17 of `CProj_research.md` still states "frequent updating did not help"; the suggested rewording is in `r2/drift/cproj_s17.diff`.

### 4.4 The update takes minutes, not seconds

**Approaches tried:**

| Attempt | When | Result |
|---|---|---|
| Vivado patch path (open routed design, set INIT, write bitstream) | R0, CP1, R1 | Works, bit-exact on the card; 7.5–9.0 min on the U50 flow |
| RapidWright `updateUserStateBits`, to patch the bitstream directly | R0 | Fails for LUT contents. After patching all 781 LUTs, the output differed from RapidWright's own unmodified round trip in 0 bytes. Vivado's patch of the same LUTs changes 7,699 bytes (about 254 frames) |
| Difference-based partial bitstream (`write_bitstream -reference_bitfile`) | R0 (xcvu9p, no card) | Vivado produced a 103 KB file in 41.9 s. Loading was not tested |

**Time split of the R1 patch path:**

| Step | OpenML | CERNBox |
|---|---|---|
| Open routed checkpoint | 150.4 s | 152.5 s |
| Set INIT (the content change) | 0.7 s | 4.9 s |
| Write partial bitstream for the whole user region | 373.0 s | 382.9 s |
| `xclbinutil` swap | 0.5 s | 0.9 s |

Bitstream writing takes about 71% of the time and covers the entire user region (the patched xclbin is 30.8 MB). R0 measured the OpenML update itself at about 0.13% of frames (on xcvu9p).

**Blockers:**
1. **No available tool writes LUT contents into the bitstream** (RapidWright result above). A seconds-scale path needs a custom map from each LUT's INIT bits to its configuration bits on the U50 device, plus CRC/ECC fixes for edited frames. The map can be built by flipping one INIT bit at a time and diffing the bitstreams; this has not been done.
2. **Loading a small partial bitstream on the U50 is unproven.** The only verified load path is a full xclbin load through XRT (3.47 s at Checkpoint 1). Whether the U50 shell or the gate accepts a difference bitstream is unknown, and the gate is down (§4.1).
3. **Two remaining steps are unblocked but undone:**
   - a persistent Vivado session would remove the 150 s checkpoint open (estimated 6.2 min instead of 8.7 min);
   - writing only the changed frames on the U50 flow would shorten the 373 s write. R0 measured 41.9 s for this on xcvu9p.

   R1 deferred both in favour of baselines and the RQ3 pilot.

### 4.5 Build-time measurements are too noisy for fine comparisons
- **Symptom:** identical template builds took 40.7, 61.6 and 73.8 min.
- **Evidence:**

  | Build | Design | Node load at start / end | Wall time |
  |---|---|---|---|
  | CP1 build 1 | OpenML template | not recorded | 61.6 min |
  | CP1 build 2 | OpenML template | not recorded | 40.7 min |
  | R1 t3 | OpenML template | 14.5 / 4.2 | 73.8 min |
  | R1 o1 | OpenML normal build (model A) | 16.0 / 8.0 | 69.4 min |
  | R1 o2 | OpenML normal build (model A) | 16.0 / 8.4 | 69.9 min |
  | R1 cbt1 | CERNBox template | 45.6 / 10.6 | 59.4 min |

  All four R1 builds ran together on node01. R0 observed node-to-node variation of up to about 50%.
- **Cause:** shared, contended nodes. The spread between identical builds hides any template-vs-normal difference.

### 4.6 Kernel time varies between card runs (minor)
The three U50 runs gave median kernel times of 0.273, 0.331 and 0.320 ms for 65,536 samples. The input data and kernel were identical; only the LUT contents differed. The cause has not been measured.

## 5. Next steps

**RQ3 rerun on better data**
1. **Screen the other exchanges in the same HF dataset** (Coinbase, OKX, Kraken, Binance futures). Its README states these were collected with the fixed pipeline; this is unverified. A trade-id continuity check takes a few minutes per file. If the data is clean, the pipeline reruns with minor changes.
2. **Candidate sources, none verified yet:**

   | Option | Why it might work | Check first |
   |---|---|---|
   | Other exchanges in the same HF dataset (Coinbase, OKX, Kraken, Binance futures) | README states the fixed pipeline collected them | Trade-id continuity (minutes per hour); date range |
   | Binance public archive (`data.binance.vision`) | Complete daily trade dumps over several years and market regimes | Which order-book history exists, and for which period |
   | Paid tick-level order-book vendors (Tardis.dev; LOBSTER for Nasdaq) | Full order book, standard in research | Cost or academic access |
   | Non-finance drifting benchmark (as in Hoang et al., ICML 2026) | Drift known to hurt a frozen model | Fit with the low-latency inference story |
3. **Protocol changes for a fair test:**
   - first show that a frozen model degrades on the new data; if it does not, RQ3 has no room to show a benefit there;
   - add an oracle model trained on the test period, as the upper bound on any update gain;
   - tune the fine-tune recipe per interval, and log training vs live loss per update;
   - cover 6–12 months spanning several volatility regimes;
   - add a shifted-label placebo run.

**Update speed (RQ1 and the systems contribution)**
1. Keep Vivado open between updates (removes about 150 s).
2. Write and load a difference bitstream on the U50, if the shell and gate allow it.
3. Build an INIT-to-bitstream bit map for the U50 device to reach seconds.
4. Compare runtime-writable variants (CFGLUT5, LUTRAM) for microsecond updates.

**Cost and training**
- RQ1 across LUT-network families: HGQ-LUT, DWN, and wide-table PolyLUT/NeuraLUT.
- RQ2: template-aware training.
- Repeat build timings on an idle or exclusive node.

## 6. Questions for the professor
1. **Gate:** can staff reset the gate host? It fails with `max_*_namespaces exceeded`.
2. **Data:** which drifting dataset does the professor recommend, and can the course or lab fund or access a full order-book source?
3. **U50 loading:** does the course setup permit partial-bitstream loads or ICAP access, or should faster updates target runtime-writable LUTs (CFGLUT5/LUTRAM)?
4. **Direction:** is a custom INIT-to-bitstream bit map an acceptable research direction for reaching seconds-scale updates?
5. **Timing runs:** may timing runs use exclusive Slurm nodes (`--exclusive`)?
6. **Venue:** should the work target a systems venue (update speed and cost) or an application venue (drift)?

## 7. Paper readiness
The core supports a paper. The literature search found no prior work that makes LUT neural networks updatable without recompilation, and KANELÉ lists it as future work. The project has a bit-exact demonstration on a real card and a measured cost argument based on table width.

**Gaps a reviewer would raise:**
1. **Mechanism novelty.** Patching a routed design's contents sits close to Vivado's ECO flow and to earlier tunable-LUT work (Ghent DCS/TLUTs, JBits). A 5–8× speed-up from scripted Vivado reads as engineering. Seconds- or millisecond-scale updates on the card would make it a systems contribution.
2. **Motivation.** RQ3 needs a dataset or task where a frozen model degrades and updates recover accuracy.
3. **Breadth.** Results cover one network family (KANELÉ). The cost curve across families (RQ1) carries the general claim.

**Estimate:**
- a short paper or poster becomes realistic with a seconds-scale update on the card plus the RQ1 study on 2–3 families;
- a full paper also needs millisecond reconfiguration or runtime-writable LUTs, and an RQ3 result on adequate data.
