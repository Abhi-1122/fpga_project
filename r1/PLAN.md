# R1 plan: RQ3 drift pilot + fair hardware baselines and scaling

Branch `r1-rq3-drift-baselines`. Owner: G Sai Abhishek. Started 26 Oct 2026.

There are two tracks. Track B is mostly cluster time, so its builds are launched first. Track A is then done while they run.

## Track A: RQ3 pilot (does frequent fine-tuning help on drifting order-book data?)

**Question:** with the model architecture frozen (fixed connectivity, so that an update only changes table contents, as on the FPGA template), does updating a small quantized LUT-style network more often improve out-of-sample accuracy on Binance data? Updates are compared at every 5 min, 15 min, 1 h, 6 h, 1 day, and never.

**Setup (local laptop only).**
- Use `/usr/bin/python3.12`, which already has torch 2.5.1+cu121 (RTX 3070 Ti, CUDA works), numpy, pandas, polars, pyarrow, sklearn, huggingface_hub and matplotlib. **Do not install anything.**
- Code goes in `r1/drift/`.
- Raw data goes to `~/data/lob/`, outside the repo. There is 34 GB free.
- Only the tables, figures and small CSVs are committed.

**Data.** HF dataset `Goooddy/crypto-lob-stream`, Binance spot, months 2026-06/07/08 (no September exists yet).
- `trades/binance/{BTC,ETH,SOL}USDT/*.parquet`: 10-60 MB per month.
- `depth/...`: 80-390 MB per month. These are incremental L2 diffs.
- `snapshots/...`: sparse full books.
- `limitations_section.md` lists the hours with damaged coverage. Exclude those hours (and the documented gaps) from both training and evaluation.

**Steps.**
1. **A1 Data.**
   - Start with SOLUSDT trades for all 3 months, then add BTC and ETH.
   - Build 1-second bars with these features: returns at several lags, signed volume (taker side), trade count, VWAP-minus-mid proxy, realized volatility, and order-flow imbalance over 1/5/30/60 s.
   - **Optional A1b:** reconstruct top-of-book (best bid/ask, top-5 depth imbalance) from snapshot + depth diffs for one asset and one month. Do this only if it works within about 1.5 h; otherwise drop it and say so.
   - **Label:** sign of the mid/price move over the next H = 10 s, in 3 classes (down / flat / up). Set the flat threshold from the *initial* training window so the classes are roughly balanced.
2. **A2 Model.** A LUT-NN-like network:
   - inputs quantized to 6 bits (fixed quantizer fitted on the initial window);
   - small fan-in, either a sparse MLP with a fixed random mask (fan-in 6, 2 layers) or a KANELÉ-like additive model, with quantized hidden activations;
   - logistic regression as the float baseline.
   - **The connectivity mask and quantizer are frozen after initial training**, because updates may only change weights (i.e. table contents).
3. **A3 Protocol** (walk-forward, strictly causal):
   - Initial training on the first 7 days.
   - Then step through the rest, with these update policies:
     - never;
     - fine-tune every {1 d, 6 h, 1 h, 15 min, 5 min} on a trailing window (e.g. last 24 h), for a few epochs from the current weights;
     - full retrain daily on a trailing 7 d window.
   - Evaluate each model only on data *after* its update time, up to the next update.
   - **Metrics:** accuracy, macro-F1 and MCC, per day and overall, with bootstrap or per-day-variance confidence intervals.
   - Also measure drift itself: per-day feature KS distance and label distribution against the initial window.
   - Record GPU fine-tune time per update. This shows what update rate the FPGA patch path (about 7.5 min measured, see `r0/hw/hw_checkpoint1.md`) can sustain, compared with a full rebuild (41-61 min).
4. **A4 Write-up.**
   - `r1/drift/RESULTS.md`: impersonal voice, honest, with negative or null results reported plainly.
   - One figure of metric versus update interval, per asset.
   - A clear verdict: does frequent updating help, by how much, and at which interval it stops helping.
   - Note any leakage checks performed.

**Out of scope here:** template-aware training (RQ2) and generating real FPGA tables from the trained model. Those are later.

## Track B: fair hardware baselines and scaling (cluster, U50)

Reuse `r0/hw/` (wrapper, HLS movers, pack/link/patch scripts, host) on the cluster in `~/lutnn_r0/hw/`. Cluster rules are in `r0/hw/HW_PLAN.md`:
- Slurm only;
- `-x node04,node05`;
- `source ~/lutnn_r0/smoke/env.sh`;
- 20 GB quota, about 8.6 GB used. Delete `_x*` directories after copying the routed DCP somewhere if space gets tight;
- never use the GEMM grader or token;
- `fpga-submit --check` before every card submission. Card limits: 5 min per job, 2 queued, a few per hour.

1. **B1 Repeat builds (OpenML), for variance:**
   - one more template link (`--save-temps`);
   - **2 traditional links of trained model A.** Use the original KANELÉ RTL with xpm ROMs (`gen_openml/orig` + `memA/*.mem`), packaged with the same wrapper. The .mem files must be inside the IP or reachable by synthesis.
   - If the original ROM RTL cannot be packaged within about 1 h of effort, fall back to the template RTL with model-A contents (`gen_openml/tmpl`) and label it as such.
   - Record for each link: wall time, node, and `uptime` load at start and end.
2. **B2 CERNBox on the U50 (scaling).**
   - `gen_cernbox`: din 128 b (16 x 8 b), dout 30 b, 5,416 table LUT6. Make the wrapper width-generic. Latency D must be re-derived from the KAN.vhd stages and confirmed with the two-seed xsim check, as in `r0/hw`.
   - Then: golden sims (Brand, A), template link with `tmpl_Brand`, patch to `patch_A.txt`, and card runs with the template (Brand) and with patched A.
   - Report the same table as `r0/hw/hw_checkpoint1.md`: mismatches, load, kernel time, link time vs patch-path time, INIT readback, unrouted, WNS.
3. **B3 Write-up.** `r1/hw/RESULTS.md` (impersonal):
   - the link-time distribution (template vs traditional);
   - patch path vs link for OpenML and CERNBox;
   - whether the ratio grows with model size.

## Not in this PR (later)
- Direct bitstream bit-flipping patcher.
- Persistent Vivado session.
- Difference-based partial bitstream on the card.
- Runtime-writable LUTs (CFGLUT5/LUTRAM).
- RQ2.
- Slide refresh.
