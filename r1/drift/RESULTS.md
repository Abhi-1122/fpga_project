# R1 Track A: RQ3 pilot, does frequent updating help on drifting order-book data?

Date: 26 Oct 2026. Code: `bars.py` (data to features), `walk.py` (model and walk-forward protocol), `analyze.py` and `sens.py` (metrics, CIs, figures). Outputs in `results/`.

## Verdict

**Inconclusive on this data.** The pilot found no gain from updating, but it could not have shown one: the frozen model showed no decay (per-day MCC trend CIs contain 0), the 15 min and 1 h policies made identical updates because the data comes in hourly chunks, and only about 7% of trades were retained. Within that limit, with the architecture frozen, updating the table contents more often did not improve the main metrics on any of the three assets. Relative to a model that is trained once on the first 7 days and never touched, all 18 fine-tune and daily-retrain comparisons (6 policies x 3 assets) have a lower or equal MCC: 17 are significantly lower (paired 95% day-bootstrap CI below zero), 1 is indistinguishable (ETH, 6 h: -0.003 [-0.008, +0.002]), none is higher. Macro-F1 is significantly lower in 15 of 18 and unchanged in 3 (ETH at 1 h, 15 min, 5 min). The loss tends to grow as the interval shrinks (BTC MCC 0.232 never, 0.212 at 6 h, 0.180 at 1 h, 0.168 at 5 min). Plain accuracy is the one metric that moves up with updating: +0.3 to +4.2 points at 1 d, 6 h and daily retrain (all significant), but at 1 h to 5 min it is 3-5 points *below* `never` for BTC and ETH and +1 to +2 points above for SOL. The accuracy gain tracks the models predicting the "flat" class more often as the share of flat labels rises (true flat share in the live period 61-70%, versus 33% in the initial window); it is not better direction calling. A float logistic regression that is never updated is at least as good as the quantised LUT-style net (MCC 0.239 / 0.196 / 0.203 versus 0.232 / 0.196 / 0.169 for BTC / ETH / SOL). A gentler fine-tune (7 d window, lr 1e-4, 1 epoch, 1 seed) shrinks the loss but still does not beat `never` on MCC.

An interval at which updating "stops helping" cannot be located in this data: it never helps for MCC and macro-F1, and the accuracy benefit exists only at 6 h or longer. The pilot therefore gives **no evidence that the FPGA fast-update path would pay off on these 3 months of Binance spot trades with this feature set and model**, and it does not answer RQ3. It does not show that frequent updating cannot help in general, because of the data limits below. Track B of R2 (`r2/drift/RESULTS.md`) repeats the test on complete data.

## Data and what turned out to be wrong with it

- Source: HF `Goooddy/crypto-lob-stream`, Binance spot `trades`, BTCUSDT / ETHUSDT / SOLUSDT, 2026-06 to 2026-08 (no September for Binance). Raw files stay in `~/data/lob/` (outside the repo).
- **Only about 5 minutes of contiguous trades per hour exist.** `trade_id` is contiguous inside a chunk and jumps by 2.2e3 to 5.8e5 ids between chunks; there are 2,135 jumps in 2,136 hours (SOL), each spanning about 3,300 s, and the missing ids are 93% of all ids between the first and last trade. The README states 93% of volume is retained; the trade ids show the opposite (7% retained). The flush-overwrite bug described in the dataset's "Known limitations" therefore affects nearly every hour, not 8-52% of them. This was not caught by the hour list in `limitations_section.md`, which flags only the hours that are even narrower than normal.
- Consequences: (1) usable samples are about 4.8% of wall-clock time (about 4,050 per day, 365-369k per asset over 82 live days + 7 initial days); (2) data arrives as hourly bursts, so "5 min", "15 min" and "1 h" update intervals all fall on the same chunks. Fine-tunes happen only when new labelled data exists: 1,437 updates for 15 min and 1 h (identical), 2,470-2,476 for 5 min (a chunk spans two 5-min blocks), 326 for 6 h, 81 for 1 d. The 5 min, 15 min and 1 h results are thus nearly the same experiment, and the 5-min policy differs only by sometimes updating twice per chunk.
- A1b (top-of-book from snapshots and depth diffs) was **dropped**: the depth files share the same flush-overwrite bug, and no price information other than trades was needed for the pilot. The "mid" is the last trade price in the 1-second bar (forward-filled inside a chunk), so bid-ask bounce is part of the label.
- Excluded: any sample whose window [s-60 s, s+10 s] is not fully inside one contiguous-id chunk (chunk edges shrunk by 1 s), touches an hour flagged in `limitations_section.md` for that file (544 / 543 / 544 flagged hours for SOL / BTC / ETH), or overlaps the documented 2026-07-05 20:56-21:40 UTC gap.

## Setup

- **Features** (17, all from bars up to and including second s): log-returns over 1, 5, 10, 30, 60 s; taker-side signed-volume imbalance over 1, 5, 30, 60 s; signed log notional over 10 s; log trade counts over 1, 10, 60 s; VWAP minus last price (bps) over 10 and 60 s; realised volatility over 30 and 60 s.
- **Label**: sign of the log price change from s to s+10 s in 3 classes; flat if |r| <= threshold, the 1/3 quantile of |r| on the initial window (BTC 0.76 bps, ETH 1.11 bps, SOL 1.53 bps). Initial class shares are 33.5 / 33.3 / 33.1% (roughly balanced by construction).
- **Model** (`walk.py`): each input quantised to 6 bits (quantile edges from the initial window, frozen); 48 hidden units, each the sum of 6 table lookups (random sparse connectivity, 64-entry table per edge) plus a bias; hidden activation clamped to [-4, 4] and quantised to 6 bits (straight-through gradient); 3 outputs, each the sum of 6 table lookups on hidden units (interpolated between the 64 nodes in training, exact table lookups at the quantised inputs). 18.4k + 1.2k table values; connectivity and quantisers are frozen so an update changes only table contents, as on the FPGA template. A table-smoothness penalty (weight 100) was chosen on the validation day of the SOL initial window (3 settings tried) and used for all assets. Baseline: logistic regression on standardised features (statistics from the initial window).
- **Protocol**: the initial model is trained on days 0-5 with day 6 as validation for early stopping (epoch 4-7). Live period: the remaining 82 UTC days. Policies: never; fine-tune every 1 d, 6 h, 1 h, 15 min, 5 min on the trailing 24 h of samples whose label is complete (2 epochs from current weights, AdamW lr 5e-4); full retrain daily from random weights on the trailing 7 d (same epochs as the initial fit). A block [tau, tau+interval) is scored with the model produced by the update at tau, and an update is skipped if no new labelled sample exists since the previous one. 3 seeds (seed changes the connectivity and initial tables); logistic regression is deterministic.
- **Metrics**: confusion matrices per day, pooled over days; accuracy, macro-F1 and multi-class MCC. CIs: bootstrap over the 82 live days (2,000 resamples, same resamples for all policies so differences are paired), metric averaged over the 3 seeds. The CI covers day-to-day variation only. Seed spread of pooled MCC is within +-0.01 (e.g. BTC never 0.229-0.235, 5 min 0.167-0.169; SOL never 0.161-0.178, retrain 0.117-0.138).

## Results

![metric vs interval](results/metric_vs_interval.png)

Figure: MCC versus update interval per asset (`results/metric_vs_interval.png`). Full table: `results/metrics_all.csv`.

**MCC** (pooled over 82 live days, mean of 3 seeds; 95% day-bootstrap CI; Δ = paired difference to `never`)

| policy | BTCUSDT | ETHUSDT | SOLUSDT |
|---|---|---|---|
| never | 0.232 [0.217, 0.247] | 0.196 [0.184, 0.208] | 0.169 [0.153, 0.183] |
| fine-tune 1 d | 0.202 [0.186, 0.217]<br>Δ -0.030 [-0.039, -0.022] | 0.181 [0.167, 0.194]<br>Δ -0.015 [-0.023, -0.009] | 0.129 [0.106, 0.147]<br>Δ -0.040 [-0.057, -0.025] |
| fine-tune 6 h | 0.212 [0.196, 0.229]<br>Δ -0.020 [-0.027, -0.014] | 0.193 [0.180, 0.206]<br>Δ -0.003 [-0.008, +0.002] | 0.151 [0.129, 0.168]<br>Δ -0.018 [-0.032, -0.006] |
| fine-tune 1 h | 0.180 [0.163, 0.197]<br>Δ -0.052 [-0.060, -0.044] | 0.162 [0.148, 0.176]<br>Δ -0.034 [-0.041, -0.027] | 0.150 [0.131, 0.167]<br>Δ -0.019 [-0.031, -0.008] |
| fine-tune 15 min | 0.179 [0.162, 0.196]<br>Δ -0.053 [-0.061, -0.046] | 0.163 [0.149, 0.177]<br>Δ -0.033 [-0.040, -0.026] | 0.150 [0.130, 0.167]<br>Δ -0.019 [-0.031, -0.008] |
| fine-tune 5 min | 0.168 [0.151, 0.184]<br>Δ -0.064 [-0.073, -0.056] | 0.150 [0.136, 0.164]<br>Δ -0.046 [-0.053, -0.038] | 0.145 [0.126, 0.161]<br>Δ -0.025 [-0.036, -0.014] |
| full retrain 1 d (7 d window) | 0.176 [0.157, 0.193]<br>Δ -0.056 [-0.072, -0.042] | 0.153 [0.137, 0.167]<br>Δ -0.043 [-0.057, -0.032] | 0.131 [0.112, 0.148]<br>Δ -0.038 [-0.053, -0.025] |
| logistic regression, never | 0.239 [0.222, 0.256]<br>Δ +0.007 [-0.000, +0.013] | 0.196 [0.183, 0.210]<br>Δ +0.000 [-0.005, +0.005] | 0.203 [0.185, 0.220]<br>Δ +0.034 [+0.028, +0.040] |
| logistic regression, retrain 1 d | 0.206 [0.190, 0.222]<br>Δ -0.026 [-0.033, -0.018] | 0.182 [0.168, 0.196]<br>Δ -0.014 [-0.021, -0.007] | 0.150 [0.129, 0.167]<br>Δ -0.019 [-0.030, -0.009] |

**macro-F1** (pooled over 82 live days, mean of 3 seeds; 95% day-bootstrap CI; Δ = paired difference to `never`)

| policy | BTCUSDT | ETHUSDT | SOLUSDT |
|---|---|---|---|
| never | 0.440 [0.430, 0.448] | 0.406 [0.398, 0.414] | 0.406 [0.397, 0.414] |
| fine-tune 1 d | 0.393 [0.379, 0.406]<br>Δ -0.046 [-0.055, -0.038] | 0.374 [0.363, 0.385]<br>Δ -0.032 [-0.039, -0.025] | 0.332 [0.317, 0.346]<br>Δ -0.074 [-0.087, -0.062] |
| fine-tune 6 h | 0.416 [0.403, 0.428]<br>Δ -0.024 [-0.030, -0.018] | 0.396 [0.386, 0.406]<br>Δ -0.010 [-0.015, -0.005] | 0.355 [0.338, 0.370]<br>Δ -0.051 [-0.064, -0.039] |
| fine-tune 1 h | 0.421 [0.412, 0.430]<br>Δ -0.018 [-0.024, -0.014] | 0.406 [0.399, 0.414]<br>Δ +0.000 [-0.004, +0.005] | 0.383 [0.370, 0.396]<br>Δ -0.023 [-0.033, -0.013] |
| fine-tune 15 min | 0.420 [0.411, 0.429]<br>Δ -0.019 [-0.024, -0.014] | 0.407 [0.400, 0.415]<br>Δ +0.001 [-0.003, +0.006] | 0.383 [0.370, 0.396]<br>Δ -0.023 [-0.033, -0.013] |
| fine-tune 5 min | 0.418 [0.409, 0.427]<br>Δ -0.021 [-0.027, -0.016] | 0.406 [0.398, 0.413]<br>Δ -0.000 [-0.005, +0.005] | 0.389 [0.377, 0.400]<br>Δ -0.017 [-0.025, -0.008] |
| full retrain 1 d (7 d window) | 0.372 [0.356, 0.386]<br>Δ -0.068 [-0.082, -0.056] | 0.349 [0.336, 0.361]<br>Δ -0.057 [-0.069, -0.047] | 0.338 [0.325, 0.350]<br>Δ -0.069 [-0.080, -0.058] |
| logistic regression, never | 0.448 [0.438, 0.458]<br>Δ +0.009 [+0.005, +0.013] | 0.397 [0.387, 0.407]<br>Δ -0.009 [-0.013, -0.005] | 0.425 [0.413, 0.435]<br>Δ +0.019 [+0.014, +0.024] |
| logistic regression, retrain 1 d | 0.397 [0.385, 0.409]<br>Δ -0.042 [-0.049, -0.035] | 0.374 [0.363, 0.386]<br>Δ -0.032 [-0.037, -0.026] | 0.354 [0.339, 0.367]<br>Δ -0.052 [-0.062, -0.042] |

**accuracy** (pooled over 82 live days, mean of 3 seeds; 95% day-bootstrap CI; Δ = paired difference to `never`)

| policy | BTCUSDT | ETHUSDT | SOLUSDT |
|---|---|---|---|
| never | 0.643 [0.617, 0.671] | 0.615 [0.590, 0.641] | 0.658 [0.631, 0.687] |
| fine-tune 1 d | 0.653 [0.627, 0.681]<br>Δ +0.010 [+0.008, +0.012] | 0.623 [0.598, 0.649]<br>Δ +0.008 [+0.006, +0.009] | 0.700 [0.673, 0.726]<br>Δ +0.042 [+0.038, +0.046] |
| fine-tune 6 h | 0.649 [0.622, 0.677]<br>Δ +0.006 [+0.004, +0.007] | 0.621 [0.595, 0.647]<br>Δ +0.006 [+0.004, +0.007] | 0.699 [0.672, 0.726]<br>Δ +0.041 [+0.037, +0.045] |
| fine-tune 1 h | 0.611 [0.582, 0.642]<br>Δ -0.032 [-0.036, -0.028] | 0.585 [0.557, 0.613]<br>Δ -0.031 [-0.035, -0.027] | 0.680 [0.652, 0.709]<br>Δ +0.022 [+0.019, +0.026] |
| fine-tune 15 min | 0.611 [0.582, 0.642]<br>Δ -0.033 [-0.036, -0.029] | 0.585 [0.557, 0.613]<br>Δ -0.030 [-0.034, -0.027] | 0.680 [0.652, 0.709]<br>Δ +0.022 [+0.018, +0.025] |
| fine-tune 5 min | 0.597 [0.568, 0.627]<br>Δ -0.047 [-0.051, -0.043] | 0.569 [0.541, 0.597]<br>Δ -0.046 [-0.051, -0.042] | 0.668 [0.639, 0.698]<br>Δ +0.010 [+0.007, +0.013] |
| full retrain 1 d (7 d window) | 0.649 [0.622, 0.677]<br>Δ +0.005 [+0.002, +0.009] | 0.619 [0.592, 0.645]<br>Δ +0.003 [+0.000, +0.005] | 0.699 [0.672, 0.725]<br>Δ +0.040 [+0.036, +0.044] |
| logistic regression, never | 0.644 [0.617, 0.673]<br>Δ +0.001 [-0.003, +0.004] | 0.622 [0.597, 0.648]<br>Δ +0.007 [+0.005, +0.009] | 0.666 [0.637, 0.695]<br>Δ +0.008 [+0.004, +0.011] |
| logistic regression, retrain 1 d | 0.654 [0.627, 0.682]<br>Δ +0.010 [+0.008, +0.012] | 0.624 [0.598, 0.650]<br>Δ +0.009 [+0.007, +0.010] | 0.699 [0.673, 0.725]<br>Δ +0.041 [+0.036, +0.045] |

**Predicted class shares** (mean of 3 seeds, live period): the accuracy changes follow the share of "flat" predictions.

| asset | policy | pred. down | pred. flat | pred. up |
|---|---|---|---|---|
| BTCUSDT | true label share | 0.182 | 0.638 | 0.180 |
| BTCUSDT | never | 0.124 | 0.794 | 0.082 |
| BTCUSDT | ft_1d | 0.070 | 0.887 | 0.043 |
| BTCUSDT | ft_6h | 0.081 | 0.850 | 0.069 |
| BTCUSDT | ft_1h | 0.120 | 0.762 | 0.117 |
| BTCUSDT | ft_5m | 0.134 | 0.735 | 0.131 |
| ETHUSDT | true label share | 0.198 | 0.608 | 0.194 |
| ETHUSDT | never | 0.076 | 0.821 | 0.103 |
| ETHUSDT | ft_1d | 0.063 | 0.890 | 0.048 |
| ETHUSDT | ft_6h | 0.078 | 0.853 | 0.069 |
| ETHUSDT | ft_1h | 0.123 | 0.759 | 0.118 |
| ETHUSDT | ft_5m | 0.140 | 0.726 | 0.134 |
| SOLUSDT | true label share | 0.155 | 0.697 | 0.149 |
| SOLUSDT | never | 0.111 | 0.808 | 0.081 |
| SOLUSDT | ft_1d | 0.023 | 0.962 | 0.015 |
| SOLUSDT | ft_6h | 0.032 | 0.941 | 0.027 |
| SOLUSDT | ft_1h | 0.060 | 0.883 | 0.057 |
| SOLUSDT | ft_5m | 0.075 | 0.856 | 0.069 |

**Sensitivity: gentler fine-tune** (`results/sensitivity.csv`, seed 0, 7 d window, 1 epoch, lr 1e-4, compared with seed 0 of `never`). MCC change versus `never` [95% day-bootstrap CI]:

| interval | BTCUSDT | ETHUSDT | SOLUSDT |
|---|---|---|---|
| 1 d | -0.023 [-0.030, -0.017] | -0.010 [-0.015, -0.005] | -0.040 [-0.052, -0.028] |
| 6 h | -0.014 [-0.021, -0.009] | -0.003 [-0.007, +0.001] | -0.024 [-0.037, -0.013] |
| 1 h | -0.022 [-0.028, -0.016] | -0.009 [-0.013, -0.006] | -0.015 [-0.025, -0.006] |
| 15 min | -0.022 [-0.029, -0.016] | -0.010 [-0.013, -0.006] | -0.016 [-0.026, -0.007] |
| 5 min | -0.025 [-0.032, -0.019] | -0.013 [-0.018, -0.008] | -0.014 [-0.023, -0.005] |

The gentle recipe makes the loss roughly independent of the interval (-0.003 to -0.040), but no setting beats `never`.

## Drift evidence

![drift](results/drift.png)

Per-day statistics against the initial window are in `results/drift_daily.csv` (figure: `results/drift.png`; the MCC curve is scaled x5).

- **Feature drift**: the two-sample KS distance between each live day and the initial window, averaged over the 17 features, is 0.24-0.25 on average per asset (day range 0.07-0.45; maximum over features 0.55-0.59). It rises from 0.21-0.22 in the first half of the live period to 0.27-0.28 in the second half (BTC 0.208 to 0.266, ETH 0.219 to 0.269, SOL 0.216 to 0.279). Part of the level is sampling noise and time-of-day mix from the 4,000-sample days, so only the rise is evidence of drift.
- **Label drift** (strongest effect): with the threshold fixed on the initial window, the daily flat share ranges 0.22-0.97 (BTC), 0.26-0.96 (ETH), 0.36-0.95 (SOL), with means 0.65 / 0.62 / 0.70. Volatility fell after the first week, so a fixed bps threshold makes "flat" the majority class. This is a property of the labelling, not only of the model.
- **Performance drift of the never-updated model**: per-day MCC averages 0.170 (first half) and 0.169 (second half) for BTC, 0.149 and 0.145 for ETH, 0.107 and 0.095 for SOL. The linear trend is -6e-5, -1.7e-4 and -2.9e-4 MCC/day; every 95% CI (day bootstrap) contains zero (BTC [-6.9e-4, +5.4e-4], ETH [-7.0e-4, +4.1e-4], SOL [-7.7e-4, +1.6e-4]). **Feature and label distributions drift, but the frozen model's ranking skill does not measurably decay within the 82 days.** That is the most likely reason updating brings no gain: there is little decay to repair, and fine-tuning on about 4,000 to 20,000 samples adds noise.

## Update cost on the GPU versus the FPGA patch path

Median GPU time per fine-tune (2 epochs on the trailing 24 h, RTX 3070 Ti, batch 256, python overhead included): 57-80 ms (p95 about 90 ms) for all assets; a full daily retrain takes 1.0-1.6 s (SOL p95 3.3 s). Training is therefore not the bottleneck for any interval: the FPGA path (patch path of 8.7-9.0 min measured in R1, 7.5 min in Checkpoint 1; see `r1/hw/RESULTS.md`) is longer than the 5-min interval and uses 60-100% of the 15-min and 1-h intervals, while a full rebuild (40-74 min) cannot follow any interval shorter than about 1 h. Since sub-hourly updates did not help here, the interval that matters for the patch path is 1 h or longer, where it fits.

## Leakage checks

- **Features**: `bars.py --selftest` corrupts every trade after a cut time (random prices x0.5-2, quantity x7, flipped side) and verifies all features at seconds <= cut are bit-identical; passed. All windows end at the sample second (no centred windows).
- **Labels and time ordering**: a training sample at update time tau must satisfy s+10 < tau (label complete) and lie in [tau-window, tau); an evaluation sample satisfies s >= tau, and the block ends at the next update. Enforced with `searchsorted` bounds in `walk.py` (no sample is ever in both sets; the 10 s label horizon is excluded from training right before each update).
- **Frozen items**: label threshold, quantile edges, standardisation statistics and the connectivity are computed from samples with s < 7 d only; early stopping used day 6 of the initial window only. The smoothness penalty weight was selected on that same initial-window validation day (SOL only).
- **Bad data**: samples touching chunk gaps, flagged hours and the known gap are excluded from training and evaluation alike.
- **Sanity**: a never-updated logistic regression and the quantised net reach similar MCC, and macro-F1 and MCC are well below accuracy, so the accuracy of 0.6-0.7 is not a skill indicator (flat share 0.6-0.7).
- **Not done**: no permutation or shifted-label placebo run; no purge between the validation day and day 7 beyond the 10 s horizon.

## Limits

- About 5 min of data per hour, one chunk per hour: intervals below 1 h are not separable (above), the trailing 24 h window holds only about 24 chunks (about 4,000 samples), and 82 live days give 82 bootstrap units.
- Trade-only features and a last-price "mid": the signal is mostly bid-ask bounce and flow imbalance.
- One architecture and one hyper-parameter setting per policy (plus one sensitivity setting); fine-tune settings were not tuned per interval. Each fine-tune runs 2 epochs over the trailing 24 h window, so shorter intervals also mean many more gradient steps on the same recent data (1,437 updates at 1 h vs 81 at 1 d for BTC). The loss at short intervals is therefore partly over-fitting to the recent window, not only an effect of update frequency. The gentler sensitivity setting reduces this but does not remove it. A tuned recipe or a model with real regime-dependence could behave differently.
- Fixed bps threshold: the label drifts with volatility. An adaptive threshold would change the question (and is not template-compatible without extra logic).
- RQ2 (template-aware training) and real FPGA tables from this model are out of scope.

## Reproduce

`python3.12 bars.py --selftest`, then `bars.py {SOLUSDT,BTCUSDT,ETHUSDT}`, `walk.py ASSET 0,1,2` (and `SENS=1 walk.py ASSET 0`), `analyze.py`, `sens.py`. Needs the three parquet months per asset in `~/data/lob/trades/binance/ASSET/`. Runtime about 30-40 min for 3 seeds per asset, three assets in parallel on one RTX 3070 Ti.
