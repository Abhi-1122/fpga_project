"""Accuracy matrix, bootstrap intervals, LUT counts and the pre-registered decision for the CESNET check (CESNET-QUIC22 and CESNET-TLS-Year22).
usage: python3.12 evaluate.py [--dataset quic22|tlsy22] [--work ~/cesnet_work] [--results DIR]
Needs <work>/<variant>_<day>.npz (prep.py) and <work>/models/*.preds.npz, *.npz (train.py). Writes (default results: results_quic22/ or results_tls/ next to this script) acc_matrix.csv, majority.csv, bootstrap.csv, luts.csv, per_class.csv (recall per class for every train/test day pair).
acc[train day i][test day j]: j == i is the held-out 10% test split of day i, j > i is the whole of day j (the model never saw it).
Bootstrap, 1000 resamples over flows, RandomState(0): for (b) retrained vs stale on the same flows the per-flow difference in {-1,0,1} is resampled
(multinomial, exactly the flow bootstrap of the mean); for (a) the two accuracies come from different flows (test split vs a later day), so the two sets are
resampled independently (binomial). The decision uses BALANCED accuracy (mean per-class recall): the dataset caps saved flows per service per day
(stats_<day>.json, saved vs seen), so class shares differ between days by construction and plain accuracy would mix that sampling artefact into the drift.
Its bootstrap resamples within each class (stratified), as above. Plain accuracy is reported alongside.
Decision rule (fixed before any full result was seen; variant A = early10 with poly_s, variant B = Lcompat with poly_L), all on balanced accuracy:
  useful   LUT same-day test >= float MLP - 0.10 and >= chance (1/K) + 0.20
  drifts   the first-day model loses >= 0.02 between its test split and the last day, 95% CI excludes 0
  recovers on the last day the model of the day before it beats the first-day model by >= 0.01, 95% CI excludes 0
  The printed decision line names the combination of criteria that hold (its wording is kept as in the logs of the reported runs)."""
import argparse, os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/../../families/simplified")
import ir as IR
from prep import DATASETS

DAYS = DATASETS["quic22"][1]
LUT = {"early10": "poly_s", "Lcompat": "poly_L"}
NB = 1000


def ci(x): return float(np.percentile(x, 2.5)), float(np.percentile(x, 97.5))


def boot_unpaired(c1, c2, rng):
    d = rng.binomial(len(c1), c1.mean(), NB) / len(c1) - rng.binomial(len(c2), c2.mean(), NB) / len(c2)
    return float(c1.mean() - c2.mean()), *ci(d)


def boot_paired(c1, c2, rng):
    n = len(c1); d = c1.astype(np.int8) - c2.astype(np.int8); k = [(d == -1).sum(), (d == 0).sum(), (d == 1).sum()]
    m = rng.multinomial(n, np.array(k) / n, NB); return float(d.mean()), *ci((m[:, 2] - m[:, 0]) / n)


def bal(c, y): return float(np.mean([c[y == k].mean() for k in np.unique(y)]))


def boot_unpaired_bal(c1, y1, c2, y2, rng):
    def draws(c, y): return np.mean([rng.binomial((y == k).sum(), c[y == k].mean(), NB) / (y == k).sum() for k in np.unique(y)], 0)
    return bal(c1, y1) - bal(c2, y2), *ci(draws(c1, y1) - draws(c2, y2))


def boot_paired_bal(c1, c2, y, rng):
    out = []
    for k in np.unique(y):
        d = c1[y == k].astype(np.int8) - c2[y == k].astype(np.int8); n = len(d)
        m = rng.multinomial(n, np.array([(d == -1).sum(), (d == 0).sum(), (d == 1).sum()]) / n, NB); out.append((m[:, 2] - m[:, 0]) / n)
    return bal(c1, y) - bal(c2, y), *ci(np.mean(out, 0))


def lut6(ir_):
    return int(sum(L["src"].shape[0] * L["nb"] * max(1, 2 ** (L["src"].shape[1] - 6)) for L in ir_["layers"]))


def main():
    global DAYS
    ap = argparse.ArgumentParser(); ap.add_argument("--dataset", default="quic22", choices=list(DATASETS)); ap.add_argument("--work", default="~/cesnet_work"); ap.add_argument("--results", default=None)
    a = ap.parse_args(); DAYS = DATASETS[a.dataset][1]; W = os.path.expanduser(a.work)
    R = os.path.expanduser(a.results or os.path.dirname(os.path.abspath(__file__)) + ("/results_quic22" if a.dataset == "quic22" else "/results_tls")); os.makedirs(R, exist_ok=True)
    acc, maj, boot, luts, pcr, verdict = [], [], [], [], [], {}
    rng = np.random.RandomState(0)
    for v in LUT:
        D = {d: np.load(f"{W}/{v}_{d}.npz") for d in DAYS if os.path.exists(f"{W}/{v}_{d}.npz")}
        y = {d: D[d]["y"] for d in D}; sp = {d: D[d]["split"] for d in D}
        for d in D:
            top = np.bincount(y[d][sp[d] == 0]).argmax(); te = sp[d] == 2
            maj.append(dict(variant=v, day=d, majority_class=str(D[d]["classes"][top]), acc_test_split=float((y[d][te] == top).mean()), acc_full_day=float((y[d] == top).mean())))
        corr, lab = {}, {}             # (model, train day, test day) -> per-flow correctness on the evaluated flows; (train, test day) -> their labels
        for m in ("mlp", LUT[v]):
            for i in D:
                f = f"{W}/models/{v}_{m}_{i}.preds.npz"
                if not os.path.exists(f): print("missing", f); continue
                P = np.load(f)
                for j in D:
                    if j < i: continue
                    s = sp[j] == 2 if j == i else np.ones(len(y[j]), bool)
                    corr[m, i, j] = P[f"pred_{j}"][s] == y[j][s]; lab[i, j] = y[j][s]
                    acc.append(dict(variant=v, model=m, train_day=i, test_day=j, eval_set="test split" if j == i else "full day", n=int(s.sum()),
                                    acc=float(corr[m, i, j].mean()), bal_acc=bal(corr[m, i, j], lab[i, j])))
                    pcr += [dict(variant=v, model=m, train_day=i, test_day=j, cls=str(D[j]["classes"][k]), n=int((lab[i, j] == k).sum()),
                                 recall=float(corr[m, i, j][lab[i, j] == k].mean())) for k in np.unique(lab[i, j])]
                if m != "mlp":
                    z = np.load(f"{W}/models/{v}_{m}_{i}.npz"); ir_ = IR.prune(dict(nin=int(z["nin"]), popcount=None,
                        layers=[dict(src=z[f"src{l}"], tab=z[f"tab{l}"], nb=int(z["nb"][l])) for l in range(len(z["nb"]))]))
                    luts.append(dict(variant=v, model=m, train_day=i, neurons_per_layer=[L["src"].shape[0] for L in ir_["layers"]], lut6=lut6(ir_)))
        g = lambda m, i, j: corr.get((m, i, j))
        mj = {r["day"]: r for r in maj if r["variant"] == v}
        lut, mlp = g(LUT[v], DAYS[0], DAYS[0]), g("mlp", DAYS[0], DAYS[0])
        if lut is None or mlp is None or g(LUT[v], DAYS[0], DAYS[-1]) is None:
            print(v, "incomplete: cannot decide"); continue
        l00 = lab[DAYS[0], DAYS[0]]; K = len(D[DAYS[0]]["classes"]); bl, bm = bal(lut, l00), bal(mlp, l00)
        useful = bl >= bm - 0.10 and bl >= 1 / K + 0.20
        pa = boot_unpaired(lut, g(LUT[v], DAYS[0], DAYS[-1]), rng)
        boot.append(dict(variant=v, metric="acc", comparison=f"{LUT[v]} {DAYS[0]}: test split minus {DAYS[-1]} full day (unpaired)", diff=pa[0], lo=pa[1], hi=pa[2]))
        pt, lo, hi = boot_unpaired_bal(lut, l00, g(LUT[v], DAYS[0], DAYS[-1]), lab[DAYS[0], DAYS[-1]], rng)
        drifts = pt >= 0.02 and lo > 0
        boot.append(dict(variant=v, metric="bal_acc", comparison=f"{LUT[v]} {DAYS[0]}: test split minus {DAYS[-1]} full day (unpaired, stratified)", diff=pt, lo=lo, hi=hi))
        rec = None
        for j in DAYS[1:]:
            i = DAYS[DAYS.index(j) - 1]
            if i == DAYS[0] or g(LUT[v], i, j) is None: continue            # the second day's model would only be compared with itself
            ra = boot_paired(g(LUT[v], i, j), g(LUT[v], DAYS[0], j), rng)
            boot.append(dict(variant=v, metric="acc", comparison=f"{LUT[v]} trained {i} minus trained {DAYS[0]}, on {j} (paired)", diff=ra[0], lo=ra[1], hi=ra[2]))
            r = boot_paired_bal(g(LUT[v], i, j), g(LUT[v], DAYS[0], j), lab[DAYS[0], j], rng)
            boot.append(dict(variant=v, metric="bal_acc", comparison=f"{LUT[v]} trained {i} minus trained {DAYS[0]}, on {j} (paired, stratified)", diff=r[0], lo=r[1], hi=r[2]))
            if j == DAYS[-1]: rec = r
        recovers = rec is not None and rec[0] >= 0.01 and rec[1] > 0
        verdict[v] = (useful, drifts, recovers, bl, bm, 1 / K, pt, lo, hi, rec)
    pd.DataFrame(acc).to_csv(f"{R}/acc_matrix.csv", index=False); pd.DataFrame(maj).to_csv(f"{R}/majority.csv", index=False)
    pd.DataFrame(boot).to_csv(f"{R}/bootstrap.csv", index=False); pd.DataFrame(luts).to_csv(f"{R}/luts.csv", index=False); pd.DataFrame(pcr).to_csv(f"{R}/per_class.csv", index=False)
    for v, (u, d, r, al, am, mj0, pt, lo, hi, rec) in verdict.items():
        print(f"\nvariant {v} ({LUT[v]}), balanced accuracy")
        print(f"  useful   {u}: LUT {al:.4f}, float MLP {am:.4f} (need >= MLP - 0.10), chance {mj0:.4f} (need >= +0.20)")
        print(f"  drifts   {d}: {DAYS[0]} model test split minus {DAYS[-1]} = {pt:+.4f} [{lo:+.4f}, {hi:+.4f}] (need >= 0.02, CI > 0)")
        print("  recovers", r if rec is None else f"{r}: {DAYS[-2]} model minus {DAYS[0]} model on {DAYS[-1]} = {rec[0]:+.4f} [{rec[1]:+.4f}, {rec[2]:+.4f}] (need >= 0.01, CI > 0)")
        print("  decision:", "all three criteria hold: useful, drifts, retraining recovers" if u and d and r else "no update need on this data (useful, no drift)" if u and not d
              else "not useful on this data" if not u else "useful and drifts but retraining does not recover: not covered by the rule, report as is")


if __name__ == "__main__":
    main()
