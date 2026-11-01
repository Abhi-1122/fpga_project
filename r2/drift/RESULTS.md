# R2 Track B: RQ3 on complete Binance 1-second klines

Date: 1 Nov 2026. Code: `fetch.py`, `feat.py`, `lut.py`, `walk.py`, `baselines.py`, `analyze.py`, `completeness.py`, `b1_screen.py`. Outputs: `results/`. Raw data: `~/data/binance_1s/` (outside the repo).

## Summary

| Question | Answer on this data |
|---|---|
| Is the data complete? | Yes. BTCUSDT, ETHUSDT, SOLUSDT, 2024-01-01 to 2025-12-31: 731 days each, every day has exactly 86,400 rows, no gap. |
| Does a frozen model decay? | No practical decay. BTC 10 s: weekly-MCC trend -3e-6 per week, 95% CI [-3.8e-4, +3.5e-4] (contains 0). The same holds for SOL 10 s and BTC 60 s. ETH 10 s has a CI that only just excludes 0 (-4.2e-4 [-8.5e-4, -2e-5]) while the last four weeks score higher than the first four. MCC does depend on volatility regime (BTC: 0.196 low, 0.161 mid, 0.072 high). |
| How much headroom is there? | Small. BTC 10 s: from-scratch weekly oracle +0.0053 [0.0042, 0.0063] MCC over `never`, fine-tuned weekly oracle +0.0074 [0.0061, 0.0084] (about 2.7% of 0.273). Some policies score higher than these oracles, so they are not upper bounds. |
| Does updating help? | Slightly, on BTC and ETH. BTC 10 s: every update policy beats `never` by +0.002 to +0.010 MCC with CIs excluding 0. SOL 10 s: no policy helps (-0.002 to -0.006). |
| Do more frequent updates help more? | No. BTC 10 s gain by interval: 5 min +0.0023, 15 min +0.0046, 1 h +0.0073, 6 h +0.0103, 1 d +0.0088. The gain rises with the interval up to 6 h. The sub-hourly intervals use 4 to 12 steps per update (see Deviations), so interval and steps per update are confounded. |
| Primary comparison (fixed on validation) | Fine-tune every 1 h: +0.0073 [0.0063, 0.0081] MCC over `never` (BTC 10 s, 3 seeds, paired week bootstrap). |
| Placebo | Shuffled labels with accumulating updates: -0.136 [-0.147, -0.126], far from 0 but strongly negative, so no spurious gain. A placebo whose every update restarts from the initial tables: +0.0028 [0.0022, 0.0033], about 40% of the 1 h gain. |

The effect sizes are small. The honest reading is: updating the table contents gives a small, consistent gain on two of three assets, the gain does not grow as the interval shrinks below 6 h, and there is no evidence that sub-hourly updates pay off on this data.

## B0: R1 wording

`r1/drift/RESULTS.md` (Verdict) and the RQ3 outcome line plus the pointer line in `progress.md` now say "inconclusive on this data", with the three reasons (no frozen-model decay, 15 min and 1 h policies made identical updates because of hourly chunks, about 7% of trades retained). All R1 numbers are kept. The suggested `CProj_research.md` section 17 change is in `cproj_s17.diff` (the file itself was not edited).

## B1: screen of the other exchanges in `Goooddy/crypto-lob-stream`

The README lists seven further venues (Binance futures, Coinbase, OKX spot and swap, Kraken, Bybit spot and linear, "from 2026-09-01"). The repository contains no file for any of them: the `main` branch has Binance spot files only (27 parquet files), the `refs/convert/parquet` branch exposes only Binance configs, and the last commit is dated 2026-09-01 (`results/b1_hf_listing.txt`). There was therefore nothing to download or screen, and no download had to be deleted. The only measurable files are the nine local Binance spot trade files; the continuity check was repeated on all of them.

| Exchange | Asset | Month | Trades | Trade ids spanned | Retained | Chunks per hour |
|---|---|---|---|---|---|---|
| binance | BTCUSDT | 2026-06 | 8,118,466 | 110,901,219 | 7.32% | 1.0 |
| binance | BTCUSDT | 2026-07 | 6,363,416 | 84,096,242 | 7.57% | 1.0 |
| binance | BTCUSDT | 2026-08 | 6,753,343 | 91,876,508 | 7.35% | 1.0 |
| binance | ETHUSDT | 2026-06 | 7,528,634 | 104,883,220 | 7.18% | 1.0 |
| binance | ETHUSDT | 2026-07 | 5,145,787 | 70,145,961 | 7.34% | 1.0 |
| binance | ETHUSDT | 2026-08 | 5,464,592 | 73,618,691 | 7.42% | 1.0 |
| binance | SOLUSDT | 2026-06 | 2,091,680 | 29,170,435 | 7.17% | 1.0 |
| binance | SOLUSDT | 2026-07 | 1,335,152 | 18,356,433 | 7.27% | 1.0 |
| binance | SOLUSDT | 2026-08 | 1,983,398 | 26,873,141 | 7.38% | 1.0 |
| binance_futures, coinbase, okx, okx_swap, kraken, bybit, bybit_linear | all | none published | 0 | n/a | n/a | n/a |

Every hour of every Binance file is exactly one chunk. The July ETH value, not measured in R1, is 7.34%. No order-book dataset was found, so B2 stays the primary data.

## B2: data and completeness

Source: `https://data.binance.vision/data/spot/daily/klines/<SYM>/1s/` daily zips, 2024-01-01 to 2025-12-31. `fetch.py` downloaded 3 parallel requests with retries, read each zip in memory and wrote one parquet per symbol-month (72 files, about 7 GB). No zip was written to disk.

| Symbol | Days | Rows | Expected rows | Days without 86,400 rows | Millisecond days | Microsecond days | Zero-trade seconds |
|---|---|---|---|---|---|---|---|
| BTCUSDT | 731 | 63,158,400 | 63,158,400 | 0 | 366 | 365 | 5.9% |
| ETHUSDT | 731 | 63,158,400 | 63,158,400 | 0 | 366 | 365 | 15.3% |
| SOLUSDT | 731 | 63,158,400 | 63,158,400 | 0 | 366 | 365 | 19.6% |

- Open times are in milliseconds for all of 2024 and microseconds from 2025-01-01. `fetch.py` detects the unit per file (value above 1e14) and stores milliseconds.
- No close is non-positive and every consecutive step is exactly 1 s (`results/zero_trade.csv`). `results/gaps.csv` is empty. A run of 5 or more missing seconds would invalidate every sample whose window touches it; none occurred, so no sample was dropped (`feat.py` log: `missing_s 0 bad_s 0` for each month).
- Seconds without a trade are rows with zero volume and the previous close; they stay in the data.
- Samples: every 5th second (stride 5), 12,631,656 per symbol. Consecutive seconds overlap heavily (10 s labels), so the stride loses little information and keeps a 21-month, 3-seed, 5-minute-interval run feasible.

## B3: features and labels

- 17 features ported from R1 to klines, each at second s from bars up to and including s: log returns over 1, 5, 10, 30, 60 s; taker imbalance (taker-buy minus taker-sell volume over volume) over 1, 5, 30, 60 s; signed quote notional over 10 s (log-scaled); log trade counts over 1, 10, 60 s; VWAP (quote volume over volume) minus close in bps over 10 and 60 s; realised volatility over 30 and 60 s.
- Label: sign of the close-to-close log change from s to s+H, in 3 classes, H = 10 s (primary) and 60 s (second task). Flat when |r| is below the 1/3 quantile of |r| on the initial window (2024-01) only: BTC 0.259 bps (10 s) and 1.792 bps (60 s), ETH 0.471 and 2.059, SOL 1.965 and 4.994. In the test period the BTC 10 s label shares are 31.1% down, 37.7% flat, 31.2% up.
- Quantiser edges (63 per feature), the volatility-regime cut points (tertiles of 60 s realised volatility, 2.49 and 4.66 bps for BTC) and all other statistics come from the initial window only.

## B4: model and reference baselines

- LUT network, as in R1 (`lut.py`): inputs quantised to 6 bits with frozen edges, 48 hidden units each the sum of 6 table lookups (random sparse frozen connectivity, 64-entry table per edge) plus a bias, hidden activation clamped and quantised to 6 bits, 3 outputs each the sum of 6 table lookups. 18.4k plus 1.2k table values. Connectivity and quantisers are frozen, so an update changes table contents and biases only, as in the KANELE-style template. Table smoothness penalty weight 100, AdamW weight decay 1e-3, initial-fit learning rate 2e-3 and batch 256 were inherited from R1 and not retuned.
- Three seeds (connectivity and initial tables) train as one batched module with independent mini-batches per seed. Training steps run as CUDA graphs.
- Initial model: trained on 2024-01-01 to 2024-01-24, early-stopped on 2024-01-25 to 2024-01-31 (best steps 2,500 to 21,500 across seeds, assets and horizons, `~/data/binance_1s/init_*.pt`). Validation cross-entropy BTC 10 s: 0.9726 to 0.9733.
- Reference baselines (`baselines.py`, hyper-parameters fixed a priori, not tuned): logistic regression on standardised features, never updated and retrained daily on the trailing 14 d (every 5th sample); `HistGradientBoostingClassifier` (100 iterations, depth 6), never updated and retrained weekly on the trailing 28 d (every 10th sample).

## B5: protocol

| Item | Setting |
|---|---|
| Initial training | 2024-01 (train days 1 to 24, early-stop validation days 25 to 31) |
| Recipe-tuning validation | 2024-02-01 to 2024-03-31 |
| Test | 2024-04-01 to 2025-12-31 (640 days, 92 weeks; the last week has 3 days) |
| Scoring | A block [tau, tau + interval) is scored by the model produced by the update at tau. The training pool of that update contains only samples with s + H < tau. |
| Fine-tune recipe grid (8 per interval) | learning rate {3e-4, 1e-3}, trailing window {1 d, 7 d}, replay share {0, 0.5} (replay drawn from the 28 d before the window). Steps per update fixed by interval: 960 (1 d), 240 (6 h), 40 (1 h), 12 (15 min), 4 (5 min), i.e. 40 to 48 steps per hour. Batch 256, fresh AdamW state per update. |
| Full-retrain grid (4 per interval) | trailing window {14 d, 28 d}, steps {1,500, 4,000}, batch 512, learning rate 2e-3, random tables each time, same frozen connectivity. Intervals monthly (30 d), weekly, daily. |
| Oracle | per test week, models trained on that week with hour-blocked 2-fold cross-fitting (even hours predict odd hours and vice versa; training samples whose label horizon leaves their hour are purged). `oracle`: from random tables, grid {1,000, 3,000 steps} x {1e-3, 3e-3}. `oracle_ft` (added): the frozen model fine-tuned on the other fold, grid {300, 1,000 steps} x {3e-4, 1e-3}. Both chosen on validation weeks. |
| Primary policy | The update policy with the best validation MCC: fine-tune every 1 h (0.2851). |
| Statistics | 3 seeds; metric of the pooled confusion matrix averaged over seeds; paired bootstrap over weeks (2,000 resamples, same resamples for every policy) for 95% CIs against `never`. The CI covers week-to-week variation only, not seed or recipe variation. |
| Metrics | MCC (primary), macro-F1, accuracy |

Validation results, BTC 10 s (best configuration per family, `results/grid_BTCUSDT_10.csv`, chosen configurations in `results/chosen_BTCUSDT_10.json`):

| Family | Best validation MCC | Grid size |
|---|---|---|
| never | 0.2746 | 1 |
| fine-tune 1 d | 0.2840 | 8 |
| fine-tune 6 h | 0.2850 | 8 |
| fine-tune 1 h | 0.2851 | 8 |
| fine-tune 15 min | 0.2837 | 8 |
| fine-tune 5 min | 0.2814 | 8 |
| retrain daily | 0.2802 | 4 |
| retrain weekly | 0.2781 | 4 |
| retrain monthly | 0.2755 | 4 |
| oracle (from scratch) | 0.2816 | 4 |
| oracle (fine-tuned) | 0.2849 | 4 |

The validation differences between intervals are at most 0.004 MCC, so the choice per interval is weakly determined.

## B6: results

### Decay check (frozen model, test period)

| Asset, horizon | Weekly-MCC trend per week [95% CI] | Mean of first 4 weeks | Mean of last 4 weeks | MCC on validation | MCC on test (pooled) |
|---|---|---|---|---|---|
| BTC 10 s | -3e-6 [-3.8e-4, +3.5e-4] | 0.222 | 0.284 | 0.2746 | 0.2728 |
| ETH 10 s | -4.2e-4 [-8.5e-4, -2e-5] | 0.169 | 0.229 | n/a | 0.1743 |
| SOL 10 s | +7e-5 [-1.1e-4, +2.5e-4] | 0.136 | 0.180 | n/a | 0.1655 |
| BTC 60 s | +1.4e-4 [-1.8e-4, +4.5e-4] | 0.097 | 0.178 | n/a | 0.1634 |

The weekly series is noisy and the frozen model does not lose skill over 21 months on BTC, SOL and the BTC 60 s task. The marginal ETH trend is small (about -0.04 MCC over 91 weeks if taken literally) and is contradicted by the higher last-four-week mean. The frozen model is regime dependent:

| Asset (10 s) | Regime (tertile of initial-window realised volatility) | MCC `never` [95% CI] | Share of test samples |
|---|---|---|---|
| BTC | low | 0.196 [0.191, 0.201] | 41% |
| BTC | mid | 0.161 [0.157, 0.165] | 31% |
| BTC | high | 0.072 [0.068, 0.075] | 28% |
| ETH | low / mid / high | 0.132 / 0.116 / 0.051 | 21% / 31% / 48% |
| SOL | low / mid / high | 0.049 / 0.047 / 0.021 | 69% / 18% / 13% |

Skill is lowest in high volatility on every asset. Because the regime mix stays roughly stable on BTC, this dependence does not turn into a decline of the frozen model.

### Headroom (BTC 10 s)

| Reference | MCC | Minus `never` [95% CI] |
|---|---|---|
| never | 0.2728 | 0 |
| oracle (from scratch, one week, half the hours) | 0.2781 | +0.0053 [+0.0042, +0.0063] |
| oracle (frozen model fine-tuned on the week) | 0.2802 | +0.0074 [+0.0061, +0.0084] |

The headroom measured this way is about +0.005 to +0.007 MCC. It is not a strict upper bound: fine-tune every 6 h (+0.0103) and every 1 d (+0.0088) score higher than both oracles, because each oracle sees only half a week of data and is evaluated on the other half. The oracle minus `never` gap does not grow over the test period (trend -5e-5 [-1.2e-4, +1e-5] per week for the scratch oracle; -7.7e-5 [-1.5e-4, -1.6e-5] for the fine-tuned oracle).

### Policy table, BTC 10 s (test, 3 seeds, paired week-bootstrap 95% CI)

| Policy | MCC [95% CI] | Δ MCC vs never [95% CI] | Δ macro-F1 vs never [95% CI] | Δ accuracy vs never [95% CI] |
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
| logistic regression, never | 0.2480 [0.2384, 0.2576] | -0.0248 [-0.0263, -0.0232] | -0.0127 | -0.0196 |
| logistic regression, retrain daily | 0.2660 [0.2571, 0.2742] | -0.0068 [-0.0086, -0.0051] | -0.0122 | -0.0027 |
| gradient boosting, never | 0.2757 [0.2664, 0.2846] | +0.0029 [+0.0026, +0.0033] | +0.0018 | +0.0026 |
| gradient boosting, retrain weekly | 0.2697 [0.2602, 0.2787] | -0.0031 [-0.0042, -0.0021] | -0.0046 | -0.0007 |

![metric vs interval](results/metric_vs_interval.png)

Figure: MCC and paired MCC difference against update interval, BTC 10 s (`results/metric_vs_interval.png`; the same figures per asset and horizon are `results/metric_vs_interval_<SYM>_<H>.png`).

Reading:

- Every LUT-network update policy has a significantly positive MCC difference on BTC 10 s, between +0.0023 and +0.0103. Relative to MCC 0.273 this is +1% to +4%.
- The best interval fixed on validation is 1 h (+0.0073 [0.0063, 0.0081]). The largest test gain, 6 h (+0.0103), is a post-hoc maximum over 11 policies and carries selection bias; validation put 6 h and 1 h within 0.0001 MCC of each other.
- The gain shrinks monotonically from 6 h to 5 min. No interval shorter than 6 h beats 6 h. This does not support the premise that faster updates help more. The fine-tune steps per update fall with the interval (4 at 5 min against 240 at 6 h), so the data cannot separate "less frequent is better" from "more steps per update is better".
- Macro-F1 changes are mixed in sign (sub-hourly intervals lower, 6 h and 1 d higher); accuracy rises for every policy.
- The gradient-boosting model that is never updated (0.2757) is within 0.0029 of the LUT network and above `never`; the LUT network with the best fine-tune recipe is above it. Logistic regression is worse, by -0.025 when never updated.
- Seed spread of the paired MCC difference (BTC 10 s, per seed): 1 h +0.0081, +0.0073, +0.0065; 6 h +0.0113, +0.0099, +0.0096; 5 min +0.0052, 0.0000, +0.0018.

### Replication on other assets and the 60 s horizon

Recipes were not tuned for these runs: the BTC 10 s configurations were reused (see Deviations). Δ MCC vs `never` [95% CI]:

| Policy | ETH 10 s | SOL 10 s | BTC 60 s |
|---|---|---|---|
| never (MCC) | 0.1743 | 0.1655 | 0.1634 |
| fine-tune 1 d | +0.0079 [+0.0062, +0.0097] | -0.0015 [-0.0040, +0.0008] | +0.0056 [+0.0038, +0.0071] |
| fine-tune 1 h | +0.0063 [+0.0043, +0.0082] | -0.0022 [-0.0051, +0.0004] | +0.0034 [+0.0017, +0.0048] |
| fine-tune 15 min | +0.0044 [+0.0024, +0.0062] | -0.0035 [-0.0066, -0.0008] | not run |
| retrain weekly | +0.0047 [+0.0026, +0.0067] | -0.0060 [-0.0088, -0.0035] | not run |
| oracle (fine-tuned) | +0.0084 [+0.0065, +0.0100] | -0.0041 [-0.0073, -0.0014] | +0.0072 [+0.0049, +0.0091] |
| placebo (accumulating) | -0.0921 [-0.0988, -0.0857] | -0.0758 [-0.0893, -0.0653] | -0.0532 [-0.0605, -0.0472] |

ETH and BTC 60 s follow the BTC 10 s pattern with a smaller 1 h gain than 1 d gain. On SOL, the oracle is itself below `never`: with these recipes there is no headroom, and the sign of the update gain is zero or negative. The ETH 60 s and SOL 60 s runs contain only `never` and the baselines (`results/policy_table_ETHUSDT_60.csv`, `results/policy_table_SOLUSDT_60.csv`).

### Placebo

| Run | Δ MCC vs never [95% CI] BTC 10 s | ETH 10 s | SOL 10 s | BTC 60 s |
|---|---|---|---|---|
| Labels shuffled within each update's training window, updates accumulate (1 h policy, validation-best) | -0.1359 [-0.1472, -0.1263] | -0.0921 | -0.0758 | -0.0532 |
| Same, every update restarts from the initial tables | +0.0028 [+0.0022, +0.0033] | not run | not run | not run |

The plan expected a gain "about 0". The accumulating placebo does not give that: fine-tuning on random labels for 15,360 updates degrades the model by 0.14 MCC, so the placebo detects the absence of a positive spurious gain (no leakage-like improvement), not a zero gain. The restart variant stays close to 0 but not at 0: +0.0028, which is about 40% of the 1 h gain (+0.0073). A likely cause is class-prior recalibration, because shuffled labels still carry the label marginal of the recent window (flat share 37.7% in the test period against 33% in the initial window). This explanation was not isolated by a bias-only update. The placebo cannot detect a look-ahead in the training-pool bound, because shuffling destroys label information inside the pool as well; that property is checked by the invariance selftest below.

### Overfitting log (train loss on the update's own last 4 steps against live loss on the next block)

BTC 10 s, `results/overfit_BTCUSDT_10.csv`:

| Policy | Updates | Train loss | Next-block live loss | Gap (live minus train) | Share of updates with live above train |
|---|---|---|---|---|---|
| fine-tune 1 d | 640 | 0.9450 | 0.9501 | +0.0051 | 64% |
| fine-tune 6 h | 2,560 | 0.9479 | 0.9482 | +0.0003 | 59% |
| fine-tune 1 h | 15,360 | 0.9413 | 0.9508 | +0.0095 | 58% |
| fine-tune 15 min | 61,440 | 0.9466 | 0.9544 | +0.0078 | 57% |
| fine-tune 5 min | 184,320 | 0.9584 | 0.9576 | -0.0007 | 58% |
| retrain daily | 640 | 0.9513 | 0.9537 | +0.0025 | 64% |

The gaps are small. Live loss at 1 h and 15 min is above train loss, consistent with mild fitting to the trailing window, but the live loss of every update policy is also below that of `never` (0.9614 on test).

## Leakage checks

- `feat.py --selftest`: corrupting every input (price, volume, counts, taker volumes) after a cut leaves all features at or before the cut bit-identical, and changes later features; a label depends on bars s..s+H only (closes after s+H are randomised, the label stays equal; changing bar s+H changes it); the label threshold, quantiser edges, mean and standard deviation computed from the initial window do not change when data after the window is corrupted.
- `walk.py --selftest` (CPU, synthetic market, about 30 s): a full walk-forward (fine-tune, full retrain and the placebo) is run twice, once on clean data and once with all prices after time T replaced. The predictions of all 94,401 samples with s at or before T that are scored by a block starting at or before T are identical, and predictions after T differ (the test has power). A deliberately injected 2-day look-ahead in the training-pool bound makes this check fail, so the check detects a leak. The oracle folds are checked to be hour-disjoint and purged, and the CUDA-graph training step is checked against the eager step (maximum table difference 0 on this run).
- `walk.py` asserts, for every update of every run, that the last training sample satisfies s + H < tau, and that scored samples start at the block start and end before the next update (`walk.py:70`, `walk.py:78`).
- No choice used test data: recipes and the primary policy were fixed on 2024-02 to 2024-03. The only test-period runs executed before the choice were `never` and the baselines, which involve no choice. Two additions were made during the work: `oracle_ft` (added after the validation result of the from-scratch oracle, before any test-period policy run; its configuration was chosen on validation) and the `placeboreset` variant (a diagnostic added after the accumulating placebo came out far from 0, so it was designed after seeing a test result). Neither changes any policy configuration.
- Not covered: deployment latency (the table patch takes seconds to minutes; a model is assumed available at tau) and any dependence between the 3 seeds' CIs beyond the week bootstrap.

## Deviations from the plan

| Deviation | Reason |
|---|---|
| B1 could not screen other exchanges | The dataset repository holds no file for them (listing in `results/b1_hf_listing.txt`). The Binance spot files were re-measured instead. |
| Samples every 5th second | Keeps 12.6M samples per symbol and a 184,320-block 5-minute run inside the time budget. |
| Initial window: train days 1 to 24, validation days 25 to 31 | Reading "first 3 weeks train" as all of January except the final week. |
| Steps per update fixed by interval (40 to 48 per hour), not part of the grid | Keeps the gradient budget per hour roughly constant. Consequence: sub-hourly intervals get 4 to 12 steps per update, so interval and steps per update are confounded. Not tested against a larger budget. |
| Added `oracle_ft` and `placeboreset` | The from-scratch oracle trains on half a week and is below the update policies, so it is not an upper bound; the accumulating placebo is far from 0. |
| ETH 10 s, SOL 10 s and BTC 60 s use the BTC 10 s recipes; no own validation grids | Time budget: the BTC 10 s grid plus test took several hours on one GPU. ETH and SOL 10 s ran 1 d, 1 h, 15 min fine-tune, weekly retrain, `oracle_ft` and the placebo (no 6 h, 5 min, daily or monthly retrain, scratch oracle). BTC 60 s ran 1 d and 1 h fine-tune, `oracle_ft` and the placebo. ETH 60 s and SOL 60 s ran `never` and baselines only. |
| Placebo shuffles labels over the whole training window, not day-block-wise | Windows of 1 d would have no other day to shuffle with. |
| Wall times in `results/testrun_*.csv` are not benchmarks | Up to 6 processes shared one GPU. |
| Raw monthly parquet (about 7 GB) and feature files (about 3 GB) are kept in `~/data/binance_1s/` | Needed to rerun; zips were never written and no screening download existed. |

## Reproduce

```
cd r2/drift
python3.12 feat.py --selftest ; python3.12 walk.py --selftest
python3.12 fetch.py ; python3.12 feat.py BTCUSDT                  # data and features
python3.12 walk.py init BTCUSDT 10                                # initial model
python3.12 walk.py grid BTCUSDT 10 ft_1h rt_7d oracle_ft ...      # validation grids
python3.12 walk.py choose BTCUSDT 10
python3.12 walk.py test BTCUSDT 10 never ft_1h placebo:ft_1h ...  # test runs
python3.12 baselines.py BTCUSDT 10 ; python3.12 analyze.py BTCUSDT 10
python3.12 analyze.py --recompute BTCUSDT 10 ft_1h mcc            # one CI from the CSV only
```

## Claims ledger

| Claim | Evidence (file:line or command) |
|---|---|
| Other exchanges have no files in the HF repo | `results/b1_hf_listing.txt:4`, `:7` to `:9` |
| Binance retention 7.2% to 7.6%, 1 chunk per hour | `results/b1_screen.csv:2` to `:10` |
| 731 days, 63,158,400 rows, no short day, 366 ms days and 365 us days per symbol | `results/completeness.csv:2` to `:4`; `results/gaps.csv` has only a header |
| Zero-trade seconds 5.9% BTC | `results/zero_trade.csv:2` |
| No missing or bad seconds in any month | `python3.12 feat.py BTCUSDT` log lines `missing_s 0 bad_s 0` (rerun to see; features in `~/data/binance_1s/feat_BTCUSDT.npz`) |
| Frozen BTC 10 s MCC 0.2728 on test, 0.2746 on validation | `results/policy_table_BTCUSDT_10.csv:29`; `results/grid_BTCUSDT_10.csv:2` |
| Frozen BTC trend -3e-6 per week, CI [-3.8e-4, +3.5e-4] | `results/decay_BTCUSDT_10.csv:2` |
| Frozen ETH, SOL, BTC 60 s trends | `results/decay_ETHUSDT_10.csv:2`, `results/decay_SOLUSDT_10.csv:2`, `results/decay_BTCUSDT_60.csv:2` |
| BTC MCC by volatility regime 0.196 / 0.161 / 0.072 | `results/regime_BTCUSDT_10.csv:2` to `:4` |
| Oracle headroom +0.0053 (scratch), +0.0074 (fine-tuned) | `results/policy_table_BTCUSDT_10.csv:32`, `:35` |
| Oracle gap trend over the test period | `results/decay_BTCUSDT_10.csv:3`, `:4` |
| Fine-tune 1 h +0.0073 [0.0063, 0.0081], 6 h +0.0103, 1 d +0.0088, 15 min +0.0046, 5 min +0.0023 | `results/policy_table_BTCUSDT_10.csv:8`, `:14`, `:5`, `:2`, `:11` |
| Retrain daily / weekly / monthly +0.0065 / +0.0055 / +0.0035 | `results/policy_table_BTCUSDT_10.csv:44`, `:50`, `:47` |
| 1 h is the validation-best update policy | `python3.12 walk.py choose BTCUSDT 10` (output in `results/chosen_BTCUSDT_10.json:24` onward); `results/grid_BTCUSDT_10.csv:3` to `:10` |
| Accumulating placebo -0.1359 | `results/policy_table_BTCUSDT_10.csv:38` |
| Restart placebo +0.0028 | `results/policy_table_BTCUSDT_10.csv:41` |
| Placebo on ETH, SOL, BTC 60 s | `results/policy_table_ETHUSDT_10.csv:29`, `results/policy_table_SOLUSDT_10.csv:29`, `results/policy_table_BTCUSDT_60.csv:26` |
| SOL: no update policy helps, oracle below never | `results/policy_table_SOLUSDT_10.csv:5`, `:8`, `:26`, `:32` |
| ETH and BTC 60 s gains | `results/policy_table_ETHUSDT_10.csv:5`, `:8`; `results/policy_table_BTCUSDT_60.csv:2`, `:5`, `:23` |
| Baseline MCCs (logistic regression, gradient boosting) | `results/policy_table_BTCUSDT_10.csv:20`, `:26` and the `lr_1d`, `hgb_7d` rows |
| Train loss against live loss per update | `results/overfit_BTCUSDT_10.csv` |
| One CI recomputed from the CSV alone | `python3.12 analyze.py --recompute BTCUSDT 10 ft_1h mcc` prints value 0.28008, CI [0.27081, 0.28864], delta +0.00727 [+0.00626, +0.00812] |
| Training pool bound s + H < tau asserted on every update | `walk.py:68`, `walk.py:70`; selftest `walk.py:151` to `:200` |
| Injected look-ahead is detected | `walk.py:196` (run `python3.12 walk.py --selftest`) |
| Features causal, labels use bars s..s+H only | `feat.py:94`, `feat.py:101` (run `python3.12 feat.py --selftest`) |
| Fixed periods and grids | `walk.py:14` to `:26` |
| R1 wording changed, numbers kept | `git diff r1/drift/RESULTS.md progress.md`; suggested section 17 change in `r2/drift/cproj_s17.diff` |
