"""B5: protocol (fixed before any test result was looked at) and walk-forward engine.
usage: walk.py --selftest
       walk.py init SYM TASK                  initial model (3 seeds) + frozen statistics        -> ~/data/binance_1s/init_SYM_TASK.pt
       walk.py grid SYM TASK NAME [...]       validation (2024-02..03) grid for policy family NAME (ft_1d ... ft_5m, rt_30d, rt_7d, rt_1d, oracle)
       walk.py choose SYM TASK                best config per family on validation               -> results/chosen_SYM_TASK.json
       walk.py test SYM TASK NAME [...]       test (2024-04..2025-12) run of NAME ('never', 'ft_5m', ..., 'oracle', 'placebo:ft_1h') with chosen config
TASK is the label horizon in seconds (10 or 60). Time unit: seconds since T0 (2024-01-01 00:00 UTC); a sample is s, its label horizon ends at s+H."""
import sys, os, json, itertools, time, numpy as np, pandas as pd, torch, torch.nn.functional as Fn
import warnings; warnings.filterwarnings("ignore")
import feat, lut
D = feat.D; DAY = 86400; R = os.path.dirname(os.path.abspath(__file__)) + "/results"
ts = lambda d: int(pd.Timestamp(d, tz="UTC").timestamp()) - feat.T0
# ---- fixed periods (protocol in REPORT.md, RQ3 section) ----
VAL0, INIT_END = ts("2024-01-25"), ts("2024-02-01")     # initial window = 2024-01; early-stop validation = its last week
VS, VE = ts("2024-02-01"), ts("2024-04-01")              # recipe-tuning validation
TS, TE = ts("2024-04-01"), ts("2026-01-01")              # test: never used for any choice
SEEDS = [0, 1, 2]; RV = feat.NAMES.index("rv60"); WEEK = 7 * DAY; LEAK = 0     # LEAK: selftest-only look-ahead injection (seconds)
INTERVALS = {"1d": DAY, "6h": 6 * 3600, "1h": 3600, "15m": 900, "5m": 300}
FT_STEPS = {"1d": 960, "6h": 240, "1h": 40, "15m": 12, "5m": 4}      # 40-48 steps per hour for every interval
FT_GRID = [dict(lr=lr, W=W * DAY, rho=rho) for lr in (3e-4, 1e-3) for W in (1, 7) for rho in (0.0, 0.5)]       # 8 per interval
RT_INT = {"30d": 30 * DAY, "7d": 7 * DAY, "1d": DAY}
RT_GRID = [dict(W=W * DAY, steps=st, lr=2e-3) for W in (14, 28) for st in (1500, 4000)]                      # 4 per interval
REP_SPAN = 28 * DAY; BS_FT, BS_RT = 256, 512
OR_GRID = [dict(steps=st, lr=lr) for st in (1000, 3000) for lr in (1e-3, 3e-3)]          # oracle: trained from scratch on one week
ORF_GRID = [dict(steps=st, lr=lr) for st in (300, 1000) for lr in (3e-4, 1e-3)]          # oracle_ft: the frozen model fine-tuned on the week (stronger bound)

def init_stats(s, X, yret, ni):
    """everything fitted on the initial window = samples [0, ni) only: label threshold, quantiser edges, volatility-regime cuts"""
    return dict(thr=float(np.quantile(np.abs(yret[:ni]), 1 / 3)), edges=np.quantile(X[:ni], np.linspace(0, 1, lut.NB + 1)[1:-1], axis=0).astype(np.float32),
                rvcut=np.quantile(X[:ni, RV], [1 / 3, 2 / 3]).astype(np.float32))

def prepare(s, X, yret, H, dev, st=None):
    """sample arrays -> (stats, codes C uint8 [N,F] on dev, labels Y int8, regime Rg int8). Stats come from the initial window only."""
    ni = np.searchsorted(s, INIT_END - H)              # initial window: samples whose label horizon ends before 2024-02-01
    st = st or init_stats(s, X, yret, ni)
    Xg = torch.tensor(X, device=dev); E = torch.tensor(st["edges"], device=dev).T.contiguous()          # E [F,63]
    C = torch.stack([torch.bucketize(Xg[:, f].contiguous(), E[f]).to(torch.uint8) for f in range(X.shape[1])], 1)
    Y = torch.tensor(feat.make_labels(yret, st["thr"]), device=dev)
    cut = torch.tensor(st["rvcut"], device=dev); Rg = ((Xg[:, RV] > cut[0]).to(torch.int8) + (Xg[:, RV] > cut[1]).to(torch.int8))
    del Xg, E; torch.cuda.empty_cache()
    return st, C, Y, Rg, ni

def load(sym, task, dev):
    z = np.load(f"{D}/feat_{sym}.npz"); s = z["s"].astype(np.int64)
    return (s,) + prepare(s, z["X"], z[f"y{task}"], task, dev)

def mcc_of(c):
    """multi-class MCC of a confusion matrix [...,3,3] (rows = true)"""
    c = np.asarray(c, float); t = np.trace(c, axis1=-2, axis2=-1); n = c.sum((-2, -1)); r = c.sum(-1); p = c.sum(-2)
    return (t * n - (r * p).sum(-1)) / np.sqrt(np.maximum((n ** 2 - (p ** 2).sum(-1)) * (n ** 2 - (r ** 2).sum(-1)), 1e-12))

def conf_of(P, Y, wk, rg, nwk):
    """P [M,n] predictions, Y [n], wk [n] week index, rg [n] regime -> confusion [M,nwk,3,3(regime),3,3] (numpy int64)"""
    M = P.shape[0]; key = ((torch.arange(M, device=P.device)[:, None] * nwk + wk[None]) * 3 + rg[None].long()) * 9 + Y[None].long() * 3 + P.long()
    return torch.bincount(key.reshape(-1), minlength=M * nwk * 27).view(M, nwk, 3, 3, 3).cpu().numpy()

def run_policy(m, S, C, Y, s, H, t0, t1, pol, shuffle_labels=False, init=None, log=None):
    """walk-forward over [t0,t1). pol: kind 'never' | 'ft' | 'rt'; I update interval (s). The block [tau, tau+I) is scored with the model
    produced by the update at tau, trained only on samples whose label horizon ended before tau (s + H < tau).
    Returns predictions [M, n_eval] (int8), per-block train loss and live loss [nblocks, M]."""
    dev = C.device; M = m.M; ss = lambda t: int(np.searchsorted(s, t)); lo0, hi0 = ss(t0), ss(t1)
    if init is not None: m.load_state_dict(init)
    I = pol.get("I") or (t1 - t0); nb = -(-(t1 - t0) // I)
    P = torch.zeros(M, hi0 - lo0, dtype=torch.int8, device=dev); tl = torch.full((nb, M), float("nan"), device=dev); ll = torch.full((nb, M), float("nan"), device=dev)
    for k in range(nb):
        tau = t0 + k * I; nxt = min(tau + I, t1); lo, hi = ss(tau), ss(nxt)
        if pol["kind"] != "never":
            nl = ss(tau - H + LEAK)                                             # samples with s < tau-H, i.e. s+H < tau: label complete before tau
            wlo = ss(tau - pol["W"]); assert 0 <= wlo <= nl
            assert LEAK or nl == 0 or s[nl - 1] + H < tau, "training sample whose label horizon crosses the update time"
            if nl - wlo > 100:
                if pol.get("reset"): m.load_state_dict(init)                  # placebo variant: every update starts from the initial tables (noise cannot accumulate)
                if pol["kind"] == "rt": m.reinit(); tl[k] = S[BS_RT].run(pol["steps"], pol["lr"], (wlo, nl), shuffle_labels=shuffle_labels)
                else:
                    rlo = ss(tau - pol["W"] - REP_SPAN); rep = (rlo, wlo) if (pol["rho"] > 0 and wlo - rlo > 100) else None
                    tl[k] = S[BS_FT].run(pol["steps"], pol["lr"], (wlo, nl), rep, pol["rho"] if rep else 0.0, shuffle_labels=shuffle_labels)
        if hi > lo:
            assert s[lo] >= tau and s[hi - 1] < nxt                              # scored samples start at the block, end before the next update
            lg = lut.predict(m, C, lo, hi); P[:, lo - lo0:hi - lo0] = lg.argmax(2).to(torch.int8)
            ll[k] = Fn.cross_entropy(lg.reshape(-1, 3), Y[lo:hi].repeat(M).long(), reduction="none").view(M, -1).mean(1)
        if log and k % max(1, nb // 20) == 0: print(log, f"block {k}/{nb}", flush=True)
    return P, tl, ll

def oracle(m, S, C, Y, s, H, t0, t1, cfg, log=None, init=None):
    """per week a model trained on that week only; hour-blocked 2-fold cross-fitting (even hours predict odd hours and vice versa).
    Training samples whose label horizon leaves their hour are dropped (purge). Upper bound for what updating can give (uses the future)."""
    dev = C.device; ss = lambda t: int(np.searchsorted(s, t)); lo0, hi0 = ss(t0), ss(t1); M = m.M
    P = torch.zeros(M, hi0 - lo0, dtype=torch.int8, device=dev); sg = torch.tensor(s, device=dev)
    for w0 in range(t0, t1, WEEK):
        lo, hi = ss(w0), ss(min(w0 + WEEK, t1)); idx = torch.arange(lo, hi, device=dev); hr = sg[lo:hi] // 3600; same = (sg[lo:hi] + H) // 3600 == hr
        for f in (0, 1):
            tr = idx[(hr % 2 != f) & same]; te = (hr % 2 == f)
            if len(tr) < 100 or not te.any(): continue
            m.reinit() if init is None else m.load_state_dict(init); S[BS_RT].run(cfg["steps"], cfg["lr"], tr)
            lg = lut.predict(m, C, lo, hi); P[:, lo - lo0:hi - lo0][:, te] = lg.argmax(2).to(torch.int8)[:, te]
        if log: print(log, "week", (w0 - t0) // WEEK, flush=True)
    return P

def steppers(m, C, Y): return {BS_FT: lut.Stepper(m, C, Y, BS_FT), BS_RT: lut.Stepper(m, C, Y, BS_RT)}

def summarize(P, Y, Rg, s, t0, t1):
    ss = lambda t: int(np.searchsorted(s, t)); lo0, hi0 = ss(t0), ss(t1); nwk = -(-(t1 - t0) // WEEK)
    wk = torch.tensor((s[lo0:hi0] - t0) // WEEK, device=Y.device)
    return conf_of(P, Y[lo0:hi0], wk, Rg[lo0:hi0], nwk)

def init_model(sym, task, dev):
    s, st, C, Y, Rg, ni = load(sym, task, dev); H = task; ss = lambda t: int(np.searchsorted(s, t))
    m = lut.Net(SEEDS, dev); S = lut.Stepper(m, C, Y, BS_FT)
    tr, va = (0, ss(VAL0 - H)), (ss(VAL0), ni)
    best, bstep, done = lut.fit_initial(m, S, C, Y, tr, va)
    print(sym, task, "initial fit: val CE", best.tolist(), "best step", bstep, "total steps", done, "thr_bps", 1e4 * st["thr"], "n_init", ni, flush=True)
    torch.save(dict(sd=m.state_dict(), stats=st, best_ce=best.cpu(), bstep=bstep, steps=done), f"{D}/init_{sym}_{task}.pt")

def specs(name):
    """policy family name -> (kind, interval seconds, list of config dicts)"""
    if name == "never": return [dict(kind="never")]
    f, i = name.split("_")
    if f == "ft": return [dict(kind="ft", I=INTERVALS[i], steps=FT_STEPS[i], **g) for g in FT_GRID]
    return [dict(kind="rt", I=RT_INT[i], **g) for g in RT_GRID]

def cfg_key(c): return json.dumps({k: v for k, v in c.items() if k not in ("I",)}, sort_keys=True)

def run_named(sym, task, name, split, cfgs, tag="", placebo=False):
    dev = torch.device("cuda"); s, st, C, Y, Rg, ni = load(sym, task, dev); H = task
    ck = torch.load(f"{D}/init_{sym}_{task}.pt", map_location=dev); m = lut.Net(SEEDS, dev); m.load_state_dict(ck["sd"])
    assert abs(ck["stats"]["thr"] - st["thr"]) < 1e-12
    S = steppers(m, C, Y); t0, t1 = (VS, VE) if split == "val" else (TS, TE); rows = []
    for ci, cfg in enumerate(cfgs):
        t = time.time()
        if name.startswith("oracle"): P = oracle(m, S, C, Y, s, H, t0, t1, cfg, log=f"{sym}{task} {name}", init=ck["sd"] if name == "oracle_ft" else None); tl = ll = np.zeros((1, len(SEEDS)))
        else: P, tl, ll = run_policy(m, S, C, Y, s, H, t0, t1, cfg, shuffle_labels=placebo, init=ck["sd"], log=f"{sym}{task} {name}")
        cf = summarize(P, Y, Rg, s, t0, t1); c = cf.sum((1, 2)); mcc = mcc_of(c).mean(); acc = (np.trace(c, axis1=-2, axis2=-1) / c.sum((-2, -1))).mean()
        rows.append(dict(sym=sym, task=task, split=split, policy=name, cfg=cfg_key(cfg), mcc=mcc, acc=acc, secs=time.time() - t,
                         train_loss=float(np.nanmean(tl.cpu().numpy() if hasattr(tl, "cpu") else tl)), live_loss=float(np.nanmean(ll.cpu().numpy() if hasattr(ll, "cpu") else ll))))
        print(rows[-1], flush=True)
        if split == "test":
            np.savez_compressed(f"{R}/{sym}_{task}_test_{tag or name}.npz", conf=cf, cfg=cfg_key(cfg), t0=t0,
                                tl=(tl.cpu().numpy() if hasattr(tl, "cpu") else tl).astype(np.float32), ll=(ll.cpu().numpy() if hasattr(ll, "cpu") else ll).astype(np.float32))
        else:
            np.savez_compressed(f"{R}/{sym}_{task}_val_{name}_{ci}.npz", conf=cf, cfg=cfg_key(cfg))
    out = f"{R}/grid_{sym}_{task}.csv" if split == "val" else f"{R}/testrun_{sym}_{task}.csv"
    pd.DataFrame(rows).to_csv(out, mode="a", header=not os.path.exists(out), index=False)

def choose(sym, task):
    g = pd.read_csv(f"{R}/grid_{sym}_{task}.csv"); g = g[g.policy != "never"]; best = {}
    for name, d in g.groupby("policy"):
        r = d.sort_values("mcc", ascending=False).iloc[0]; best[name] = dict(cfg=json.loads(r.cfg), mcc=float(r.mcc), n_grid=len(d))
    json.dump(best, open(f"{R}/chosen_{sym}_{task}.json", "w"), indent=1); print(json.dumps(best, indent=1))

# ---------------------------------------------------------------------------------------------------------------- selftest
def selftest():
    """CPU, synthetic 1 s market, ~20 s. Asserts: (1) walk-forward invariance: corrupting all prices after time T leaves the predictions of every
    sample s <= T scored by a block that starts at tau <= T bit-identical (so no update used a label that was not complete) for ft, rt and
    the placebo; (2) power: the same check FAILS when a look-ahead of 2 days is injected into the training-set bound; (3) the training pool of
    every update ends at s+H < tau (asserted inside run_policy for every block); (4) initial-window statistics are unchanged by later data;
    (5) oracle folds are hour-disjoint and purged; (6) CUDA-graph step == eager step (if CUDA is present)."""
    global SEEDS, LEAK, INIT_END
    torch.set_num_threads(1); torch.manual_seed(0); dev = torch.device("cpu"); rng = np.random.default_rng(1)
    n = 12 * DAY
    r = np.random.default_rng(1).standard_normal(n) * 2e-4 * (1 + 0.5 * np.sin(np.arange(n) / 50000.0))
    def kl(rr, cut=None):
        rr = rr.copy()
        if cut is not None: rr[cut + 1:] = np.random.default_rng(9).standard_normal(n - cut - 1) * 1e-3     # corrupt the future
        close = 100 * np.exp(np.cumsum(rr)); g = np.random.default_rng(2); vv = g.exponential(1.0, n); tb = vv * g.uniform(0, 1, n)
        if cut is not None: vv[cut + 1:] *= 5
        return close, vv, close * vv, g.poisson(5, n).astype(float), np.minimum(tb, vv), close * np.minimum(tb, vv)
    SEEDS = [0, 1]; H = 10; T = 9 * DAY + 40000; out = {}
    old_init = INIT_END; INIT_END = 3 * DAY                                       # shrink the protocol periods to the synthetic series
    for tag, cut in (("clean", None), ("corrupt", T)):
        cl = kl(r, cut); X, lp = feat.feats(*cl); bad = np.zeros(n, bool); s, x, ys = feat.samples(0, X, lp, bad, 0, n)
        st, C, Y, Rg, ni = prepare(s, x, ys[0], H, dev)
        out[tag] = dict(s=s, st=st, X=x, y=ys[0], C=C, Y=Y)
    a, b = out["clean"], out["corrupt"]
    # (4) statistics fitted on the initial window do not see data after it
    for k in ("thr", "edges", "rvcut"): assert np.array_equal(a["st"][k], b["st"][k]), k
    assert T > INIT_END
    m = lut.Net(SEEDS, dev); S0 = lut.Stepper(m, a["C"], a["Y"], BS_FT); trn = (0, int(np.searchsorted(a["s"], INIT_END - 5000)))
    lut.fit_initial(m, S0, a["C"], a["Y"], trn, (trn[1], int(np.searchsorted(a["s"], INIT_END - H))), ev=50, pat=2, maxsteps=100)
    init = {k: v.clone() for k, v in m.state_dict().items()}
    t0, t1 = 4 * DAY, 11 * DAY; pols = {"ft": dict(kind="ft", I=6 * 3600, steps=6, lr=3e-3, W=DAY, rho=0.5), "rt": dict(kind="rt", I=DAY, steps=20, lr=3e-3, W=2 * DAY),
                                         "placebo_ft": dict(kind="ft", I=6 * 3600, steps=6, lr=3e-3, W=DAY, rho=0.5)}
    def go(d, pol, leak=0, shuf=False):
        global LEAK; LEAK = leak; torch.manual_seed(5)
        mm = lut.Net(SEEDS, dev); SS = {BS_FT: lut.Stepper(mm, d["C"], d["Y"], BS_FT), BS_RT: lut.Stepper(mm, d["C"], d["Y"], BS_RT)}
        P, tl, ll = run_policy(mm, SS, d["C"], d["Y"], d["s"], H, t0, t1, pol, shuffle_labels=shuf, init=init); LEAK = 0; return P
    def same_before_T(pol, leak=0, shuf=False):
        Pa, Pb = go(a, pol, leak, shuf), go(b, pol, leak, shuf); lo0 = int(np.searchsorted(a["s"], t0))
        # a sample s is scored by the block starting at tau = floor to the interval; the block must start <= T and the sample itself s <= T
        I = pol["I"]; blk = t0 + ((a["s"][lo0:int(np.searchsorted(a["s"], t1))] - t0) // I) * I
        sel = torch.tensor((blk <= T) & (a["s"][lo0:lo0 + len(blk)] <= T))
        eq = torch.equal(Pa[:, sel], Pb[:, sel]); return eq, sel.sum().item(), bool((Pa[:, ~sel] != Pb[:, ~sel]).any())
    for nm, pol in pols.items():
        eq, ns, differs_after = same_before_T(pol, shuf=nm.startswith("placebo")); assert eq and ns > 1000, (nm, eq, ns)
        assert differs_after, "test has no power: predictions after T should differ"
        print(f"  {nm}: predictions of {ns} samples at s<=T identical under future corruption; differ after T: {differs_after}")
    eq, ns, _ = same_before_T(pols["ft"], leak=2 * DAY); assert not eq, "look-ahead injection was NOT detected by the invariance test"
    print("  injected 2-day look-ahead is detected (predictions before T change)")
    # (5) oracle folds
    sg = a["s"]; lo, hi = int(np.searchsorted(sg, 5 * DAY)), int(np.searchsorted(sg, 6 * DAY)); hr = sg[lo:hi] // 3600
    for f in (0, 1):
        tr = (hr % 2 != f) & ((sg[lo:hi] + H) // 3600 == hr); te = hr % 2 == f
        assert not (set(hr[tr]) & set(hr[te])) and ((sg[lo:hi][tr] + H) // 3600 % 2 != f).all()
    mo = lut.Net(SEEDS, dev); SS = {BS_FT: lut.Stepper(mo, a["C"], a["Y"], BS_FT), BS_RT: lut.Stepper(mo, a["C"], a["Y"], BS_RT)}
    Po = oracle(mo, SS, a["C"], a["Y"], a["s"], H, 5 * DAY, 6 * DAY, dict(steps=5, lr=1e-3)); assert Po.shape[1] == hi - lo and (Po >= 0).all()
    Po2 = oracle(mo, SS, a["C"], a["Y"], a["s"], H, 5 * DAY, 6 * DAY, dict(steps=5, lr=1e-3), init=init); assert Po2.shape == Po.shape
    # (6) CUDA graph step equals the eager step
    if torch.cuda.is_available():
        g = torch.device("cuda"); Cg, Yg = a["C"].to(g), a["Y"].to(g); outs = []
        for graph in (True, False):
            mg = lut.Net(SEEDS, g); Sg = lut.Stepper(mg, Cg, Yg, 64); Sg.use_graph = graph; torch.manual_seed(3); Sg.run(30, 1e-3, (0, len(Cg))); outs.append(mg.T1.detach().cpu())
        assert torch.allclose(outs[0], outs[1], atol=1e-4), (outs[0] - outs[1]).abs().max()
        assert (outs[0] - lut.Net(SEEDS, g).T1.detach().cpu()).abs().max() > 1e-3, 'training step did not move the tables'
        print("  CUDA-graph training step matches eager step (max |dT| %.2e)" % (outs[0] - outs[1]).abs().max())
    INIT_END = old_init
    print("walk.py SELFTEST OK")

if __name__ == "__main__":
    c = sys.argv[1]
    if c == "--selftest": selftest()
    elif c == "init": init_model(sys.argv[2], int(sys.argv[3]), torch.device("cuda"))
    elif c == "choose": choose(sys.argv[2], int(sys.argv[3]))
    elif c == "grid":
        for nm in sys.argv[4:]: run_named(sys.argv[2], int(sys.argv[3]), nm, "val", {"oracle": OR_GRID, "oracle_ft": ORF_GRID}.get(nm) or specs(nm))
    elif c == "test":
        sym, task = sys.argv[2], int(sys.argv[3]); cj = os.environ.get("CHOSEN", f"{R}/chosen_{sym}_{task}.json"); ch = json.load(open(cj)) if os.path.exists(cj) else {}
        for nm in sys.argv[4:]:
            pl = nm.startswith("placebo"); base = nm.split(":")[1] if pl else nm; rs = nm.startswith("placeboreset:")
            if base == "never": cfgs = [dict(kind="never")]
            elif base.startswith("oracle"): cfgs = [ch[base]["cfg"]]
            else: cfgs = [dict(kind=ch[base]["cfg"].get("kind", base[:2]), I=(INTERVALS if base[:2] == "ft" else RT_INT)[base[3:]], **{k: v for k, v in ch[base]["cfg"].items() if k != "kind"})]
            if base.startswith("ft"): cfgs[0]["steps"] = FT_STEPS[base[3:]]
            if rs: cfgs[0]["reset"] = True
            run_named(sym, task, base, "test", cfgs, tag=nm.replace(":", "_"), placebo=pl)
