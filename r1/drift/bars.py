"""A1: trades -> 1 s bars -> causal features + 10 s forward return, valid samples only.
usage: python3.12 bars.py ASSET   (writes ~/data/lob/feat_ASSET.npz); python3.12 bars.py --selftest
Findings baked in: trade_id jumps show only one ~5 min contiguous chunk per hour exists (flush-overwrite bug),
so a sample s is valid only if bars [s-60, s+H] lie inside one chunk and touch no flagged hour / known gap."""
import sys, re, os, numpy as np, pandas as pd
D = os.path.expanduser("~/data/lob"); H = 10; LB = 60
NAMES = [f"ret{k}" for k in (1, 5, 10, 30, 60)] + [f"ofi{k}" for k in (1, 5, 30, 60)] + ["svlog10"] + \
        [f"cnt{k}" for k in (1, 10, 60)] + ["vwap10", "vwap60", "rv30", "rv60"]

def load(a):
    d = pd.concat([pd.read_parquet(f"{D}/trades/binance/{a}/2026-0{m}.parquet") for m in (6, 7, 8)])
    assert (np.diff(d.timestamp_ms.values) >= 0).all()
    return d

def feats(sec, p, q, bm, S0, n):
    """features at every second index 0..n-1, using bars <= index only"""
    i = sec - S0
    vol = np.bincount(i, q, n); sv = np.bincount(i, np.where(bm, -q, q), n)
    cnt = np.bincount(i, minlength=n).astype(float); pq = np.bincount(i, p * q, n)
    last = np.r_[np.where(np.diff(i) != 0)[0], len(i) - 1]
    px = np.full(n, np.nan); px[i[last]] = p[last]
    px = pd.Series(px).ffill().bfill().values; lp = np.log(px)
    r1 = np.r_[0, np.diff(lp)]
    cs = lambda x: np.r_[0, np.cumsum(x)]
    cv, cs_, cc, cpq, cr2 = cs(vol), cs(sv), cs(cnt), cs(pq), cs(r1 ** 2)
    def win(c, k):  # sum over bars s-k+1..s, aligned to index s
        out = np.zeros(n); out[k - 1:] = c[k:] - c[:-k] if k > 1 else c[1:] - c[:-1]; return out
    F = []
    for k in (1, 5, 10, 30, 60): F.append(np.r_[np.zeros(k), lp[k:] - lp[:-k]])
    for k in (1, 5, 30, 60): F.append(win(cs_, k) / (win(cv, k) + 1e-9))
    F.append(np.sign(win(cs_, 10)) * np.log1p(np.abs(win(cs_, 10)) * px))
    for k in (1, 10, 60): F.append(np.log1p(win(cc, k)))
    for k in (10, 60):
        v = win(cv, k); F.append(np.where(v > 0, win(cpq, k) / np.maximum(v, 1e-9) / px - 1, 0) * 1e4)
    for k in (30, 60): F.append(np.sqrt(win(cr2, k)) * 1e4)
    return np.stack(F, 1).astype(np.float32), lp

def flagged_hours(a):
    L = open(f"{D}/limitations_section.md").read(); out = set()
    for blk in re.split(r"\n### ", L):
        if blk.startswith(f"`trades/binance/{a}/"):
            out |= {pd.Timestamp(m).floor("h") for m in re.findall(r"\| (2026-\d\d-\d\d \d\d:\d\d) UTC", blk)}
    return out

def build(a):
    d = load(a); sec = (d.timestamp_ms.values // 1000).astype(np.int64)
    S0 = sec[0] // 86400 * 86400; n = int(sec[-1] - S0 + 1)
    X, lp = feats(sec, d.price.values, d.quantity.values, d.buyer_maker.values, S0, n)
    ids = d.trade_id.values; g = np.where(np.diff(ids) != 1)[0]
    st = np.r_[0, g + 1]; en = np.r_[g, len(ids) - 1]          # chunk = contiguous trade ids
    cov = np.zeros(n + 1)
    for s_, e_ in zip(sec[st], sec[en]): cov[s_ - S0 + 1] += 1; cov[e_ - S0] -= 1  # shrink by 1 s each side
    covered = np.cumsum(cov[:n]) > 0
    bad = np.zeros(n, bool)                                     # flagged hours + documented 2026-07-05 gap
    t0 = lambda t: int(pd.Timestamp(t).timestamp()) - S0
    for h in flagged_hours(a): bad[t0(h):t0(h) + 3600] = True
    bad[t0("2026-07-05 20:56"):t0("2026-07-05 21:40")] = True
    c1, c2 = np.r_[0, np.cumsum(covered)], np.r_[0, np.cumsum(bad)]
    s = np.arange(LB, n - H)
    ok = (c1[s + H + 1] - c1[s - LB] == LB + H + 1) & (c2[s + H + 1] - c2[s - LB] == 0)
    s = s[ok]
    nfl = sum(1 for h in flagged_hours(a))
    print(a, f"trades={len(d)} chunks={len(st)} flagged_hours={nfl} valid_samples={len(s)} of {n} s ({100*len(s)/n:.1f}%)",
          f"chunk_len_s median={np.median(sec[en]-sec[st]):.0f}")
    np.savez(f"{D}/feat_{a}.npz", S0=S0, s=s.astype(np.int32), X=X[s], yret=(lp[s + H] - lp[s]).astype(np.float32))

def selftest():
    d = load("SOLUSDT").iloc[:300000]; sec = (d.timestamp_ms.values // 1000).astype(np.int64)
    S0 = sec[0] // 86400 * 86400; n = int(sec[-1] - S0 + 1); cut = n // 2
    a = lambda dd: feats((dd.timestamp_ms.values // 1000).astype(np.int64), dd.price.values, dd.quantity.values, dd.buyer_maker.values, S0, n)[0]
    X0 = a(d); d2 = d.copy(); m = (sec - S0) > cut
    rng = np.random.default_rng(0)                              # corrupt every trade after `cut`
    d2.loc[m, "price"] = d2.price.values[m] * rng.uniform(0.5, 2, m.sum()); d2.loc[m, "quantity"] *= 7; d2.loc[m, "buyer_maker"] = ~d2.buyer_maker.values[m]
    X1 = a(d2); assert np.array_equal(X0[:cut + 1], X1[:cut + 1]); assert not np.array_equal(X0[cut + 1:], X1[cut + 1:])
    print("SELFTEST OK: features at s<=cut unchanged when all later trades are corrupted")

if __name__ == "__main__":
    selftest() if sys.argv[1] == "--selftest" else build(sys.argv[1])
