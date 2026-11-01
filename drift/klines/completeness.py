"""B2: completeness of the downloaded 1 s klines (from manifest_SYM.csv written by fetch.py). Output results/completeness.csv + gap list."""
import os, sys, pandas as pd
D = os.path.expanduser("~/data/binance_1s"); rows = []; gaps = []
for sym in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
    f = f"{D}/manifest_{sym}.csv"
    if not os.path.exists(f): continue
    m = pd.read_csv(f); exp = pd.date_range("2024-01-01", "2025-12-31").strftime("%Y-%m-%d"); have = m[m.status == "ok"]
    dayrows = have.set_index("day").rows; short = dayrows[dayrows != 86400]
    us = have[have.unit == "us"].day
    rows.append(dict(symbol=sym, days_expected=len(exp), days_downloaded=len(have), days_missing=len(set(exp) - set(have.day)), total_rows=int(have.rows.sum()),
                     expected_rows=len(exp) * 86400, days_not_86400_rows=len(short), missing_rows_in_files=int((86400 - short).sum()),
                     first_us_day=us.min() if len(us) else "", ms_days=int((have.unit == "ms").sum()), us_days=int((have.unit == "us").sum())))
    for d, r in short.items(): gaps.append(dict(symbol=sym, day=d, rows=int(r), missing=86400 - int(r)))
    for d in sorted(set(exp) - set(have.day)): gaps.append(dict(symbol=sym, day=d, rows=0, missing=86400))
pd.DataFrame(rows).to_csv("results/completeness.csv", index=False); pd.DataFrame(gaps).to_csv("results/gaps.csv", index=False)
print(pd.DataFrame(rows).T.to_string()); print(pd.DataFrame(gaps).to_string())
# zero-trade seconds (rows exist, ntrades == 0; close carried forward by Binance) and basic sanity
import glob, numpy as np
z = []
for sym in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
    tot = zt = 0; bad = 0
    for f in sorted(glob.glob(f"{D}/{sym}_20??-??.parquet")):
        d = pd.read_parquet(f, columns=["open_time", "close", "ntrades", "volume"]); tot += len(d); zt += int((d.ntrades == 0).sum())
        bad += int((d.close <= 0).sum() + (np.diff(d.open_time.values) != 1000).sum())
    z.append(dict(symbol=sym, rows=tot, zero_trade_seconds=zt, zero_trade_pct=100 * zt / tot, nonpositive_close_or_irregular_step=bad))
pd.DataFrame(z).round(3).to_csv("results/zero_trade.csv", index=False); print(pd.DataFrame(z).round(3).to_string())
