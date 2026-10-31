"""B1: trade-id continuity per exchange/asset/month. Only Binance spot files exist in the HF repo (see results/b1_hf_listing.txt),
so this measures the 9 local Binance files (already in ~/data/lob, read only). Output results/b1_screen.csv."""
import os, numpy as np, pandas as pd
D = os.path.expanduser("~/data/lob/trades/binance"); rows = []
for a in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
    for m in ("2026-06", "2026-07", "2026-08"):
        d = pd.read_parquet(f"{D}/{a}/{m}.parquet", columns=["timestamp_ms", "trade_id"]); ids = d.trade_id.values
        g = np.where(np.diff(ids) != 1)[0]; nch = len(g) + 1
        hrs = d.timestamp_ms.values // 3600000; nh = len(np.unique(hrs))
        span = ids[-1] - ids[0] + 1
        ch = pd.Series(np.r_[0, g + 1]); hs = pd.Series(hrs[np.r_[0, g + 1]]).value_counts()
        rows.append(dict(exchange="binance", asset=a, month=m, trades=len(d), id_span=int(span), retained_pct=100 * len(d) / span,
                         hours_with_data=nh, chunks=nch, chunks_per_hour=nch / nh, hours_with_1_chunk_pct=100 * (hs == 1).mean()))
        print(rows[-1], flush=True)
pd.DataFrame(rows).round(3).to_csv("results/b1_screen.csv", index=False)
