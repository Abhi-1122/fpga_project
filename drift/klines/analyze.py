"""B5/B6 analysis. Step 1 (export): results/SYM_TASK_test_*.npz -> results/weekly_conf_SYM_TASK.csv (policy, seed, week, regime, 9 confusion cells).
Step 2: every statistic is computed from that CSV only, so a reviewer can recompute any CI without the npz files.
usage: python3.12 analyze.py SYM TASK            (export + tables + figure)
       python3.12 analyze.py --recompute SYM TASK POLICY [METRIC]   (one paired CI vs never from the CSV only; METRIC = mcc|f1|acc)"""
import sys, os, glob, json, numpy as np, pandas as pd, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
R = os.path.dirname(os.path.abspath(__file__)) + "/results"; B = 2000; CELLS = [f"c{i}{j}" for i in range(3) for j in range(3)]
METRICS = ["mcc", "f1", "acc"]

def metrics(c):                                   # c [...,3,3] rows = true class -> [...,3] = mcc, macro-F1, accuracy
    t = np.trace(c, axis1=-2, axis2=-1); n = c.sum((-2, -1)); r = c.sum(-1); p = c.sum(-2)
    f1 = (2 * np.einsum("...ii->...i", c) / np.maximum(r + p, 1)).mean(-1)
    mcc = (t * n - (r * p).sum(-1)) / np.sqrt(np.maximum((n ** 2 - (p ** 2).sum(-1)) * (n ** 2 - (r ** 2).sum(-1)), 1e-12))
    return np.stack([mcc, f1, t / np.maximum(n, 1)], -1)

def export(sym, task):
    rows = []
    for f in sorted(glob.glob(f"{R}/{sym}_{task}_test_*.npz")):
        name = os.path.basename(f)[len(f"{sym}_{task}_test_"):-4]; c = np.load(f)["conf"]            # [M,W,R,3,3]
        for m in range(c.shape[0]):
            for w in range(c.shape[1]):
                for g in range(c.shape[2]): rows.append([name, m, w, g] + c[m, w, g].reshape(-1).tolist())
    pd.DataFrame(rows, columns=["policy", "seed", "week", "regime"] + CELLS).to_csv(f"{R}/weekly_conf_{sym}_{task}.csv", index=False)

def load_conf(sym, task):
    d = pd.read_csv(f"{R}/weekly_conf_{sym}_{task}.csv"); out = {}
    for p, g in d.groupby("policy"):
        a = np.zeros((g.seed.max() + 1, g.week.max() + 1, 3, 3, 3))
        a[g.seed, g.week, g.regime] = g[CELLS].values.reshape(-1, 3, 3); out[p] = a
    return out

def boot_weights(nw, seed=0): return np.random.default_rng(seed).multinomial(nw, np.ones(nw) / nw, B)

def ci(cw, ref, Wt):
    """cw, ref [M,W,3,3] weekly confusions. Returns point, 95% CI, paired delta point/CI (mean over seeds of the pooled metric)"""
    pt = metrics(cw.sum(1)).mean(0); bs = metrics(np.einsum("bw,mwij->bmij", Wt, cw)).mean(1)
    pr = metrics(ref.sum(1)).mean(0); br = metrics(np.einsum("bw,mwij->bmij", Wt, ref)).mean(1)
    q = lambda x: np.percentile(x, [2.5, 97.5], axis=0)
    return pt, q(bs), pt - pr, q(bs - br)

def slope_ci(y, Wt_seed=1):
    """OLS slope of weekly metric vs week index, bootstrap over weeks (pairs)"""
    x = np.arange(len(y)); sl = np.polyfit(x, y, 1)[0]; rng = np.random.default_rng(Wt_seed); bs = []
    for _ in range(B): i = rng.integers(0, len(y), len(y)); bs.append(np.polyfit(x[i], y[i], 1)[0])
    return sl, np.percentile(bs, [2.5, 97.5])

def fmt(v, lo, hi, d=3): return f"{v:.{d}f} [{lo:.{d}f}, {hi:.{d}f}]"

def main(sym, task):
    export(sym, task); C = load_conf(sym, task); cw = {p: a.sum(2) for p, a in C.items()}; nw = cw["never"].shape[1]; Wt = boot_weights(nw); ref = cw["never"]
    rows = []
    for p, a in cw.items():
        pt, ciq, d, dq = ci(a, ref, Wt)
        for mi, mn in enumerate(METRICS): rows.append(dict(sym=sym, task=task, policy=p, metric=mn, value=pt[mi], lo=ciq[0, mi], hi=ciq[1, mi], d_vs_never=d[mi], d_lo=dq[0, mi], d_hi=dq[1, mi]))
    T = pd.DataFrame(rows); T.round(5).to_csv(f"{R}/policy_table_{sym}_{task}.csv", index=False)
    # decay check: weekly MCC of the frozen model, trend, regimes
    wm = metrics(cw["never"])[..., 0].mean(0); sl, slq = slope_ci(wm); dec = [dict(what="never weekly MCC slope per week", value=sl, lo=slq[0], hi=slq[1], first4=wm[:4].mean(), last4=wm[-4:].mean(), mean_all=wm.mean())]
    for on in ("oracle", "oracle_ft"):
        if on not in cw: continue
        wo = metrics(cw[on])[..., 0].mean(0); sl2, q2 = slope_ci(wo - wm); dec.append(dict(what=f"{on} minus never weekly MCC slope per week", value=sl2, lo=q2[0], hi=q2[1], first4=(wo - wm)[:4].mean(), last4=(wo - wm)[-4:].mean(), mean_all=(wo - wm).mean()))
    pd.DataFrame(dec).round(6).to_csv(f"{R}/decay_{sym}_{task}.csv", index=False)
    rg = []
    for p in ("never", "oracle", "oracle_ft"):
        if p not in C: continue
        a = C[p]                                                       # [M,W,3reg,3,3]
        for g in range(3):
            pt = metrics(a[:, :, g].sum(1)).mean(0)[0]; bs = metrics(np.einsum("bw,mwij->bmij", Wt, a[:, :, g])).mean(1)[:, 0]
            rg.append(dict(policy=p, regime=["low", "mid", "high"][g], mcc=pt, lo=np.percentile(bs, 2.5), hi=np.percentile(bs, 97.5), n=a[:, :, g].sum() / a.shape[0]))
    pd.DataFrame(rg).round(5).to_csv(f"{R}/regime_{sym}_{task}.csv", index=False)
    # overfitting log: train loss vs next-block live loss per update
    ov = []
    for f in sorted(glob.glob(f"{R}/{sym}_{task}_test_*.npz")):
        z = np.load(f); name = os.path.basename(f)[len(f"{sym}_{task}_test_"):-4]
        if "tl" not in z.files: continue
        tl, ll = z["tl"], z["ll"]; ok = ~np.isnan(tl).any(1) & ~np.isnan(ll).any(1)
        if ok.sum() < 2 or name == "oracle": continue
        ov.append(dict(policy=name, updates=int(ok.sum()), train_loss=tl[ok].mean(), live_loss=ll[ok].mean(), gap=(ll[ok] - tl[ok]).mean(), corr=np.corrcoef(tl[ok].mean(1), ll[ok].mean(1))[0, 1], share_live_gt_train=(ll[ok] > tl[ok]).mean()))
    pd.DataFrame(ov).round(5).to_csv(f"{R}/overfit_{sym}_{task}.csv", index=False)
    # figure: MCC (and delta vs never) against update interval
    ints = ["1d", "6h", "1h", "15m", "5m"]; fig, ax = plt.subplots(1, 2, figsize=(11, 3.8)); g = T[T.metric == "mcc"].set_index("policy")
    x = list(range(len(ints))); have = [i for i in ints if f"ft_{i}" in g.index]
    if have:
        xs = [ints.index(i) for i in have]; v = g.loc[[f"ft_{i}" for i in have]]
        ax[0].errorbar(xs, v.value, [v.value - v.lo, v.hi - v.value], fmt="o-", capsize=3, label="fine-tune")
        ax[1].errorbar(xs, v.d_vs_never, [v.d_vs_never - v.d_lo, v.d_hi - v.d_vs_never], fmt="o-", capsize=3, label="fine-tune")
    for xp, (p, mk) in zip((-0.9, -0.7, -0.5, -0.3), (("rt_1d", "s"), ("rt_7d", "^"), ("rt_30d", "v"), ("placeboreset_ft_1h", "x"))):   # the accumulating placebo (about -0.1) is in the tables, not the plot
        if p in g.index:
            r = g.loc[p]; ax[0].errorbar([xp], [r.value], [[r.value - r.lo], [r.hi - r.value]], fmt=mk, capsize=3, label=p)
            ax[1].errorbar([xp], [r.d_vs_never], [[r.d_vs_never - r.d_lo], [r.d_hi - r.d_vs_never]], fmt=mk, capsize=3, label=p)
    for k, a in enumerate(ax):
        if "never" in g.index and k == 0: a.axhline(g.loc["never", "value"], color="k", ls="--", label="never")
        for on, col in (("oracle", "g"), ("oracle_ft", "c")):
            if on in g.index and k == 0: a.axhline(g.loc[on, "value"], color=col, ls=":", label=f"{on} (weekly, cross-fitted)")
        if k == 1: a.axhline(0, color="k", ls="--")
        a.set_xticks(x); a.set_xticklabels(ints); a.set_xlabel("update interval"); a.grid(alpha=.3)
    ax[0].set_ylabel("MCC (95% week-bootstrap CI)"); ax[1].set_ylabel("MCC minus never (paired 95% CI)"); ax[0].legend(fontsize=7); ax[0].set_title(f"{sym}, {task} s label"); plt.tight_layout()
    plt.savefig(f"{R}/metric_vs_interval_{sym}_{task}.png", dpi=110); print(T[T.metric == "mcc"].round(4).to_string()); print(pd.DataFrame(dec).round(5).to_string()); print(pd.DataFrame(rg).round(4).to_string())

def recompute(sym, task, policy, metric="mcc"):
    C = load_conf(sym, task); cw = {p: a.sum(2) for p, a in C.items()}; Wt = boot_weights(cw["never"].shape[1]); mi = METRICS.index(metric)
    pt, q, d, dq = ci(cw[policy], cw["never"], Wt)
    print(f"{sym} {task}s {policy} {metric}: value {pt[mi]:.5f} CI [{q[0, mi]:.5f}, {q[1, mi]:.5f}]; delta vs never {d[mi]:+.5f} CI [{dq[0, mi]:+.5f}, {dq[1, mi]:+.5f}]")

if __name__ == "__main__":
    if sys.argv[1] == "--recompute": recompute(*sys.argv[2:])
    else: main(sys.argv[1], int(sys.argv[2]))
