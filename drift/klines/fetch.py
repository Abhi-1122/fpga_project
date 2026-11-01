"""B2: download Binance spot 1 s klines (daily zips, in memory, so no zip is ever left on disk) -> one parquet per symbol-month
in ~/data/binance_1s/. open_time is normalised to ms (2025 files are in microseconds). Writes manifest_<SYM>.csv (rows per day, unit, status).
usage: python3.12 fetch.py [SYM ...]   3 parallel downloads, retries with backoff; resumable (skips existing months)."""
import sys, os, io, time, zipfile, datetime as dt, urllib.request, urllib.error
import pandas as pd
from concurrent.futures import ThreadPoolExecutor
D = os.path.expanduser("~/data/binance_1s"); os.makedirs(D, exist_ok=True)
U = "https://data.binance.vision/data/spot/daily/klines/{s}/1s/{s}-1s-{d}.zip"
COLS = ["open_time", "open", "high", "low", "close", "volume", "close_time", "quote_volume", "ntrades", "taker_buy_base", "taker_buy_quote", "ignore"]

def get(sym, day):
    for k in range(6):
        try:
            b = urllib.request.urlopen(U.format(s=sym, d=day), timeout=60).read()
            z = zipfile.ZipFile(io.BytesIO(b)); df = pd.read_csv(z.open(z.namelist()[0]), header=None, names=COLS)
            unit = "us" if df.open_time.iloc[0] > 1e14 else "ms"
            if unit == "us": df["open_time"] //= 1000
            return day, df.drop(columns=["close_time", "ignore"]), unit, "ok"
        except urllib.error.HTTPError as e:
            if e.code == 404: return day, None, "", "404"
            time.sleep(2 ** k)
        except Exception: time.sleep(2 ** k)
    return day, None, "", "failed"

def month(sym, ym, ex):
    f = f"{D}/{sym}_{ym}.parquet"; y, m = map(int, ym.split("-"))
    days = [(dt.date(y, m, 1) + dt.timedelta(i)).isoformat() for i in range(31)]; days = [d for d in days if d[:7] == ym]
    res = list(ex.map(lambda d: get(sym, d), days)); man = []; dfs = []
    for d, df, u, st in res:
        man.append(dict(symbol=sym, day=d, rows=0 if df is None else len(df), unit=u, status=st))
        if df is not None: dfs.append(df)
    if dfs: pd.concat(dfs).astype({"ntrades": "int32"}).to_parquet(f, index=False)
    return man

if __name__ == "__main__":
    syms = sys.argv[1:] or ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    with ThreadPoolExecutor(3) as ex:
        for sym in syms:
            mp = f"{D}/manifest_{sym}.csv"; old = pd.read_csv(mp) if os.path.exists(mp) else pd.DataFrame(); rows = [old] if len(old) else []
            for y in (2024, 2025):
                for m in range(1, 13):
                    ym = f"{y}-{m:02d}"
                    if len(old) and (old.day.str[:7] == ym).any(): continue
                    t = time.time(); man = month(sym, ym, ex); rows.append(pd.DataFrame(man))
                    pd.concat(rows).to_csv(mp, index=False)
                    print(sym, ym, "rows", sum(r["rows"] for r in man), "missing", sum(r["status"] != "ok" for r in man), f"{time.time()-t:.0f}s", flush=True)
