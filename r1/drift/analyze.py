"""A3/A4: day-bootstrap CIs for acc/macro-F1/MCC per policy, paired deltas vs 'never', drift (KS, labels), figures."""
import os, numpy as np, pandas as pd, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from scipy.stats import ks_2samp
D = os.path.expanduser("~/data/lob"); DAY = 86400; INIT = 7 * DAY; B = 2000
ASSETS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
ORDER = ["never", "ft_1d", "ft_6h", "ft_1h", "ft_15m", "ft_5m", "retrain_1d", "lr_never", "lr_retrain_1d"]

def metrics(c):                       # c [...,3,3] rows=true
    t = np.trace(c, axis1=-2, axis2=-1); s = c.sum((-2, -1)); r = c.sum(-1); p = c.sum(-2)
    f1 = (2 * np.einsum("...ii->...i", c) / np.maximum(r + p, 1)).mean(-1)
    mcc = (t * s - (r * p).sum(-1)) / np.sqrt(np.maximum((s ** 2 - (p ** 2).sum(-1)) * (s ** 2 - (r ** 2).sum(-1)), 1))
    return np.stack([t / s, f1, mcc], -1)          # [..., 3] = acc, macroF1, MCC

rng = np.random.default_rng(0); rows = []; fig, ax = plt.subplots(1, 3, figsize=(13, 3.6), sharey=False)
for ai, a in enumerate(ASSETS):
    z = np.load(f"results/conf_{a}.npz"); nd = z["never"].shape[1]
    W = rng.multinomial(nd, np.ones(nd) / nd, B)                     # day-bootstrap weights, shared by all policies (paired)
    boot, pt = {}, {}
    for p in ORDER:
        c = z[p].astype(float); pt[p] = metrics(c.sum(1)).mean(0)    # [3], mean over seeds of pooled metric
        boot[p] = metrics(np.einsum("bd,sdij->bsij", W, c)).mean(1)  # [B,3]
    for p in ORDER:
        for mi, mn in enumerate(["acc", "macroF1", "MCC"]):
            ci = np.percentile(boot[p][:, mi], [2.5, 97.5]); d = boot[p][:, mi] - boot["never"][:, mi]
            dci = np.percentile(d, [2.5, 97.5]); rows.append(dict(asset=a, policy=p, metric=mn, value=pt[p][mi], lo=ci[0], hi=ci[1],
                d_vs_never=pt[p][mi] - pt["never"][mi], d_lo=dci[0], d_hi=dci[1]))
    n = z["never"][0].sum(); print(a, "eval samples", int(n), "days", nd, "thr_bps", z["thr"] * 1e4)
    xs = ["never", "ft_1d", "ft_6h", "ft_1h", "ft_15m", "ft_5m"]; R = pd.DataFrame(rows); R = R[(R.asset == a) & (R.metric == "MCC")].set_index("policy")
    ax[ai].errorbar(range(6), R.loc[xs, "value"], [R.loc[xs, "value"] - R.loc[xs, "lo"], R.loc[xs, "hi"] - R.loc[xs, "value"]], fmt="o-", capsize=3, label="fine-tune (24 h window)")
    for p, m in (("retrain_1d", "s"), ("lr_never", "^"), ("lr_retrain_1d", "v")):
        ax[ai].errorbar([0.15 if p != "retrain_1d" else 1.15 + (p == "lr_never")], [R.loc[p, "value"]], [[R.loc[p, "value"] - R.loc[p, "lo"]], [R.loc[p, "hi"] - R.loc[p, "value"]]], fmt=m, capsize=3, label=p)
    ax[ai].set_xticks(range(6)); ax[ai].set_xticklabels(["never", "1 d", "6 h", "1 h", "15 min", "5 min"]); ax[ai].set_title(a); ax[ai].set_xlabel("update interval"); ax[ai].grid(alpha=.3)
ax[0].set_ylabel("MCC (95% day-bootstrap CI)"); ax[0].legend(fontsize=7); plt.tight_layout(); plt.savefig("results/metric_vs_interval.png", dpi=110)
R = pd.DataFrame(rows); R.round(4).to_csv("results/metrics_all.csv", index=False)

# drift evidence: per-day mean KS over features vs initial window; label shares; never-model MCC by day
fig, ax = plt.subplots(1, 3, figsize=(13, 3.4)); dr = []
for ai, a in enumerate(ASSETS):
    f = np.load(f"{D}/feat_{a}.npz"); s, X, yr = f["s"].astype(np.int64), f["X"], f["yret"]; ni = np.searchsorted(s, INIT)
    thr = np.load(f"results/conf_{a}.npz")["thr"]; d = s // DAY; y = np.where(yr < -thr, 0, np.where(yr > thr, 2, 1))
    z = np.load(f"results/conf_{a}.npz")["never"].sum(0); days = np.arange(INIT // DAY, s[-1] // DAY + 1)
    mccd = np.array([metrics(c.astype(float))[2] if c.sum() > 200 else np.nan for c in z])
    for i, dd in enumerate(days):
        m = d == dd
        if m.sum() < 200: continue
        ks = np.array([ks_2samp(X[:ni, j][::5], X[m, j]).statistic for j in range(X.shape[1])])
        dr.append(dict(asset=a, day=int(dd - INIT // DAY), n=int(m.sum()), mean_KS=ks.mean(), max_KS=ks.max(), p_down=(y[m] == 0).mean(), p_flat=(y[m] == 1).mean(), p_up=(y[m] == 2).mean(), mcc_never=mccd[i]))
    t = pd.DataFrame([r for r in dr if r["asset"] == a]); ax[ai].plot(t.day, t.mean_KS, label="mean KS vs init window"); ax[ai].plot(t.day, t.p_flat, label="P(flat)")
    ax[ai].plot(t.day, t.mcc_never * 5, label="MCC of never-updated x5", alpha=.6); ax[ai].set_title(a); ax[ai].set_xlabel("day after initial window")
ax[0].legend(fontsize=7); plt.tight_layout(); plt.savefig("results/drift.png", dpi=110)
T = pd.DataFrame(dr); T.round(4).to_csv("results/drift_daily.csv", index=False)
for a in ASSETS:
    t = T[T.asset == a].dropna(); h = len(t) // 2
    sl = np.polyfit(t.day, t.mcc_never, 1)[0]; bs = []
    for _ in range(B): i = rng.integers(0, len(t), len(t)); bs.append(np.polyfit(t.day.values[i], t.mcc_never.values[i], 1)[0])
    print(a, f"KS first-half {t.mean_KS[:h].mean():.3f} second-half {t.mean_KS[h:].mean():.3f}; MCC(never) first-half {t.mcc_never[:h].mean():.4f} second-half {t.mcc_never[h:].mean():.4f}; slope/day {sl:.2e} CI {np.percentile(bs,[2.5,97.5])}; P(flat) {t.p_flat.min():.2f}-{t.p_flat.max():.2f}")
print(R[R.metric == "MCC"].pivot(index="policy", columns="asset", values="value").reindex(ORDER).round(4))
