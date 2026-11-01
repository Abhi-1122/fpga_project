"""B3: 1 s klines -> causal features (the 17 R1 features, ported) + 3-class labels for 10 s and 60 s horizons.
usage: python3.12 feat.py SYM     (reads ~/data/binance_1s/SYM_YYYY-MM.parquet, writes ~/data/binance_1s/feat_SYM.npz)
       python3.12 feat.py --selftest   (causality / label-horizon / initial-window-only assertions, < 1 min)
Time index: s = seconds since T0 = 2024-01-01 00:00 UTC. Bar s covers [s, s+1). A sample at second s uses bars <= s only
(its decision time is the end of bar s). Its label uses bars s+1..s+H (close(s+H) vs close(s)), known at the end of bar s+H.
Samples: every STRIDE-th second (s % STRIDE == 0), kept only if no run of >= GAP missing/seconds touches [s-LB, s+Hmax]."""
import sys, os, glob, numpy as np, pandas as pd
D = os.path.expanduser("~/data/binance_1s"); T0 = int(pd.Timestamp("2024-01-01", tz="UTC").timestamp())
STRIDE, LB, HS, GAP = 5, 60, (10, 60), 5
NAMES = [f"ret{k}" for k in (1, 5, 10, 30, 60)] + [f"ofi{k}" for k in (1, 5, 30, 60)] + ["svlog10"] + \
        [f"cnt{k}" for k in (1, 10, 60)] + ["vwap10", "vwap60", "rv30", "rv60"]

def feats(close, vol, qv, nt, tb, tbq):
    """close/vol/... : float arrays on a contiguous 1 s grid. Returns X [n,17] float32 and log close. Row i uses inputs <= i only
    (cumulative sums are sequential, so row i is bit-identical whatever follows). Rows i < 60 are incomplete and never used."""
    n = len(close); lp = np.log(close); r1 = np.r_[0, np.diff(lp)]
    cs = lambda x: np.r_[0, np.cumsum(x)]
    cv, cqv, cc, csv, csq, cr2 = cs(vol), cs(qv), cs(nt), cs(2 * tb - vol), cs(2 * tbq - qv), cs(r1 ** 2)
    def win(c, k):                                   # sum over bars i-k+1..i, aligned to index i
        out = np.zeros(n); out[k - 1:] = c[k:] - c[:-k]; return out
    F = []
    for k in (1, 5, 10, 30, 60): F.append(np.r_[np.zeros(k), lp[k:] - lp[:-k]])
    for k in (1, 5, 30, 60): F.append(win(csv, k) / (win(cv, k) + 1e-9))           # taker-buy minus taker-sell volume / volume
    S = win(csq, 10); F.append(np.sign(S) * np.log1p(np.abs(S)))                   # signed quote notional (10 s)
    for k in (1, 10, 60): F.append(np.log1p(win(cc, k)))                           # trade counts
    for k in (10, 60):                                                             # VWAP (quote vol / vol) minus close, bps
        v = win(cv, k); F.append(np.where(v > 0, win(cqv, k) / np.maximum(v, 1e-12) / close - 1, 0) * 1e4)
    for k in (30, 60): F.append(np.sqrt(win(cr2, k)) * 1e4)                        # realised volatility
    return np.stack(F, 1).astype(np.float32), lp

def grid(df, t0, t1):
    """reindex a kline frame to every second t0..t1 (seconds since T0); returns arrays + missing mask (close forward-filled)"""
    g = pd.DataFrame(index=np.arange(t0, t1 + 1)); d = df.set_index(df.open_time // 1000 - T0)
    d = d[~d.index.duplicated()]
    miss = ~g.index.isin(d.index)
    d = d.reindex(g.index)
    close = d.close.ffill().bfill().values
    z = lambda c: d[c].fillna(0).values.astype(np.float64)
    return close, z("volume"), z("quote_volume"), z("ntrades"), z("taker_buy_base"), z("taker_buy_quote"), miss

def bad_mask(miss):
    """seconds inside a run of >= GAP consecutive missing seconds (exchange outage, not a quiet second)"""
    m = np.r_[False, miss, False].astype(np.int8); d = np.diff(m); st, en = np.where(d == 1)[0], np.where(d == -1)[0]
    bad = np.zeros(len(miss), bool)
    for a, b in zip(st, en):
        if b - a >= GAP: bad[a:b] = True
    return bad

def month_chunk(sym, ym, months):
    """one month plus 120 s of pre-roll and 70 s of post-roll; returns (s0, arrays, miss)"""
    i = months.index(ym); parts = []
    if i > 0: parts.append(pd.read_parquet(f"{D}/{sym}_{months[i-1]}.parquet").iloc[-130:])
    cur = pd.read_parquet(f"{D}/{sym}_{ym}.parquet"); parts.append(cur)
    if i + 1 < len(months): parts.append(pd.read_parquet(f"{D}/{sym}_{months[i+1]}.parquet").iloc[:80])
    df = pd.concat(parts); t0 = int(df.open_time.min() // 1000) - T0; t1 = int(df.open_time.max() // 1000) - T0
    return t0, grid(df, t0, t1), cur

def samples(t0, X, lp, bad, lo, hi):
    """valid sample seconds in [lo, hi) (absolute s) and their labels' raw returns. Needs the chunk to cover [s-LB, s+max(HS)]."""
    s = np.arange(lo, hi); s = s[s % STRIDE == 0]; i = s - t0
    ok = (i >= LB) & (i + max(HS) < len(lp)); s, i = s[ok], i[ok]
    cb = np.r_[0, np.cumsum(bad)]
    ok = (cb[i + max(HS) + 1] - cb[i - LB] == 0); s, i = s[ok], i[ok]
    return s, X[i], [(lp[i + h] - lp[i]).astype(np.float32) for h in HS]

def build(sym):
    months = sorted(os.path.basename(f)[len(sym) + 1:-8] for f in glob.glob(f"{D}/{sym}_20??-??.parquet")); out = []
    for ym in months:
        t0, (close, vol, qv, nt, tb, tbq, miss), cur = month_chunk(sym, ym, months)
        X, lp = feats(close, vol, qv, nt, tb, tbq); bad = bad_mask(miss)
        lo = int(cur.open_time.min() // 1000) - T0; hi = int(cur.open_time.max() // 1000) - T0 + 1
        s, x, y = samples(t0, X, lp, bad, lo, hi); out.append((s, x, y[0], y[1]))
        print(sym, ym, "rows", len(cur), "missing_s", int(miss.sum()), "bad_s", int(bad.sum()), "samples", len(s), flush=True)
    s = np.concatenate([o[0] for o in out]).astype(np.int32)
    np.savez(f"{D}/feat_{sym}.npz", s=s, X=np.concatenate([o[1] for o in out]), y10=np.concatenate([o[2] for o in out]), y60=np.concatenate([o[3] for o in out]))
    print(sym, "total samples", len(s))

def make_labels(yret, thr):
    return np.where(yret < -thr, 0, np.where(yret > thr, 2, 1)).astype(np.int8)

def selftest():
    """(1) features at i <= cut unchanged when every input after the cut is corrupted (and changed after the cut: the test has power);
    (2) a label depends on bars s..s+H only: corrupting closes after s+H leaves y(s) unchanged; (3) the label threshold, quantile edges
    and mean/std computed from the initial window are unchanged when all data after the window is corrupted."""
    f = sorted(glob.glob(f"{D}/BTCUSDT_20??-??.parquet"))[0]; df = pd.read_parquet(f).iloc[:200000]
    t0 = int(df.open_time.min() // 1000) - T0; t1 = int(df.open_time.max() // 1000) - T0
    c, v, q, n, tb, tbq, miss = grid(df, t0, t1); N = len(c); cut = N // 2; rng = np.random.default_rng(0)
    def corrupt(a, cut):
        a = [x.copy() for x in a]; k = N - cut - 1
        a[0][cut + 1:] *= rng.uniform(0.5, 2, k)                                   # close
        for j in range(1, 6): a[j][cut + 1:] = a[j][cut + 1:] * rng.uniform(0.2, 9, k) + 1.0
        return a
    X0, lp0 = feats(c, v, q, n, tb, tbq); a = corrupt([c, v, q, n, tb, tbq], cut); X1, lp1 = feats(*a)
    assert np.array_equal(X0[:cut + 1], X1[:cut + 1]), "feature at i<=cut depends on later data (look-ahead)"
    assert not np.array_equal(X0[cut + 61:], X1[cut + 61:])
    # (2) label horizon
    bad = np.zeros(N, bool); s0, x0, y0 = samples(t0, X0, lp0, bad, t0, t1)
    for h, yh in zip(HS, y0):
        for k in rng.choice(len(s0), 300, replace=False):
            i = s0[k] - t0; cc = c.copy(); cc[i + h + 1:] *= rng.uniform(0.5, 2, N - i - h - 1)
            lpc = np.log(cc); assert np.float32(lpc[i + h] - lpc[i]) == yh[k], "label depends on bars after s+H"
            cc = c.copy(); cc[i + h] *= 1.5; assert np.float32(np.log(cc)[i + h] - np.log(cc)[i]) != yh[k]   # power: bar s+H does matter
    # (3) initial-window statistics use only the initial window
    ni = np.searchsorted(s0, t0 + N // 3); Xi = x0[:ni]; yi = y0[0][:ni]
    s1, x1, y1 = samples(t0, X1, lp1, bad, t0, t1)
    stat = lambda X, y: (np.quantile(np.abs(y[:ni]), 1 / 3), np.quantile(X[:ni], np.linspace(0, 1, 65)[1:-1], axis=0), X[:ni].mean(0), X[:ni].std(0))
    # window [0, N//3) is entirely before the cut (N//2), so corruption after the cut must not change any statistic
    for u, w in zip(stat(x0, y0[0]), stat(x1, y1[0])): assert np.array_equal(u, w)
    # stride / alignment and bad-gap mask
    assert (s0 % STRIDE == 0).all() and bad_mask(np.r_[np.zeros(3, bool), np.ones(5, bool), np.zeros(2, bool), np.ones(4, bool)]).sum() == 5
    print("feat.py SELFTEST OK: features causal, label horizon exact, initial-window statistics independent of later data")

if __name__ == "__main__":
    selftest() if sys.argv[1] == "--selftest" else build(sys.argv[1])
