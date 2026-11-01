"""B4 reference baselines on the same samples/protocol: logistic regression (standardised features, statistics from the initial window)
and sklearn HistGradientBoostingClassifier, frozen ('never') and periodically retrained on a trailing window (labels complete before the update).
Hyper-parameters are fixed a priori (not tuned). usage: python3.12 baselines.py SYM TASK -> results/SYM_TASK_test_{lr_never,lr_1d,hgb_never,hgb_7d}.npz"""
import sys, warnings, numpy as np, torch; warnings.filterwarnings("ignore")
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
import walk, feat
DAY = walk.DAY; sym, H = sys.argv[1], int(sys.argv[2]); R = walk.R
z = np.load(f"{feat.D}/feat_{sym}.npz"); s = z["s"].astype(np.int64); X = z["X"]; yr = z[f"y{H}"]
ni = np.searchsorted(s, walk.INIT_END - H); st = walk.init_stats(s, X, yr, ni); Y = feat.make_labels(yr, st["thr"])
mu, sd = X[:ni].mean(0), X[:ni].std(0) + 1e-9; Z = np.clip((X - mu) / sd, -5, 5).astype(np.float32)
rg = (X[:, walk.RV] > st["rvcut"][0]).astype(int) + (X[:, walk.RV] > st["rvcut"][1]); ss = lambda t: int(np.searchsorted(s, t))
lo0, hi0 = ss(walk.TS), ss(walk.TE); nwk = -(-(walk.TE - walk.TS) // walk.WEEK)
mk_lr = lambda: LogisticRegression(max_iter=300); mk_hgb = lambda: HistGradientBoostingClassifier(max_iter=100, max_depth=6, learning_rate=0.1, early_stopping=False, random_state=0)
def run(name, mk, I, W, sub, feats_):
    conf = np.zeros((1, nwk, 3, 3, 3), np.int64); model = mk().fit(feats_[:ni:sub], Y[:ni:sub]); t = walk.TS; P = np.zeros(hi0 - lo0, int)
    while t < walk.TE:
        nxt = min(t + (I or walk.TE - walk.TS), walk.TE)
        if I:
            nl, wlo = ss(t - H), ss(t - W); assert s[nl - 1] + H < t; model = mk().fit(feats_[wlo:nl:sub], Y[wlo:nl:sub])
        lo, hi = ss(t), ss(nxt); P[lo - lo0:hi - lo0] = model.predict(feats_[lo:hi]); t = nxt
    sl = slice(lo0, hi0); wk = (s[sl] - walk.TS) // walk.WEEK
    np.add.at(conf[0], (wk, rg[sl], Y[sl], P), 1)
    np.savez_compressed(f"{R}/{sym}_{H}_test_{name}.npz", conf=conf, cfg=f"I={I} W={W} sub={sub}", t0=walk.TS); print(name, "MCC", walk.mcc_of(conf.sum((1, 2))).mean(), flush=True)
run("lr_never", mk_lr, None, None, 1, Z); run("hgb_never", mk_hgb, None, None, 2, X)
run("lr_1d", mk_lr, DAY, 14 * DAY, 5, Z); run("hgb_7d", mk_hgb, 7 * DAY, 28 * DAY, 10, X)
