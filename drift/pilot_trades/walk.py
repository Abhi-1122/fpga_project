"""A2+A3: frozen-architecture LUT-style additive net (6-bit inputs, fan-in 6 sparse edges = 64-entry tables,
6-bit hidden activations) + causal walk-forward with update policies. usage: python3.12 walk.py ASSET [seeds]
Output: results/conf_ASSET.npz (per-day 3x3 confusion per policy/seed), results/upd_ASSET.csv (update count, GPU time)."""
import sys, os, time, numpy as np, torch, torch.nn.functional as Fn
from sklearn.linear_model import LogisticRegression
D = os.path.expanduser("~/data/lob"); H = 10; DAY = 86400; dev = "cuda"
SENS = os.environ.get('SENS')                      # sensitivity run: gentler fine-tune (7 d window, lr 1e-4, 1 epoch)
INIT, W_FT, W_RT = 7 * DAY, (7 * DAY if SENS else DAY), 7 * DAY          # initial window, fine-tune window, retrain window (seconds)
F, H1, FI, NB = 17, 48, 6, 64                     # features, hidden units, fan-in, table size (6-bit)
LAM = 100.0                                       # table smoothness weight (picked on the initial window, SOL, val day)
POL = {"never": None, "ft_1d": DAY, "ft_6h": 6 * 3600, "ft_1h": 3600, "ft_15m": 900, "ft_5m": 300, "retrain_1d": DAY}

class Net(torch.nn.Module):
    def __init__(s, seed):
        super().__init__(); g = torch.Generator().manual_seed(seed)
        pick = lambda n, m: torch.stack([torch.randperm(m, generator=g)[:FI] for _ in range(n)])
        s.register_buffer("in1", pick(H1, F)); s.register_buffer("in2", pick(3, H1))   # frozen connectivity
        s.T1 = torch.nn.Parameter(0.1 * torch.randn(H1, FI, NB, generator=g)); s.b1 = torch.nn.Parameter(torch.zeros(H1))
        s.T2 = torch.nn.Parameter(0.1 * torch.randn(3, FI, NB, generator=g)); s.b2 = torch.nn.Parameter(torch.zeros(3))
        s.register_buffer("h", torch.arange(H1)[:, None]); s.register_buffer("o", torch.arange(3)[:, None]); s.register_buffer("k", torch.arange(FI)[None])
    def forward(s, c):                                     # c: [B,F] long codes 0..63
        a = s.T1[s.h, s.k, c[:, s.in1]].sum(2) + s.b1       # table lookups + sum, [B,H1]
        step = 8 / (NB - 1); ac = a.clamp(-4, 4)
        aq = ac + ((ac / step).round() * step - ac).detach()  # 6-bit hidden activation (STE)
        u = ((aq + 4) / step).clamp(0, NB - 1); i0 = u.detach().floor().clamp(0, NB - 2).long(); fr = u - i0
        i0, fr = i0[:, s.in2], fr[:, s.in2]                  # [B,3,FI]; fr==0 at grid points => exact table lookup
        return (s.T2[s.o, s.k, i0] * (1 - fr) + s.T2[s.o, s.k, i0 + 1] * fr).sum(2) + s.b2

def fit(m, C, Y, lo, hi, epochs, lr, bs=256, val=None):
    opt = torch.optim.AdamW(m.parameters(), lr=lr, weight_decay=1e-3); best = (1e9, None, 0)
    for e in range(epochs):
        p = torch.randperm(hi - lo, device=dev) + lo
        for i in range(0, len(p), bs):
            j = p[i:i + bs]; opt.zero_grad(); l = Fn.cross_entropy(m(C[j].long()), Y[j])
            for T in (m.T1, m.T2): l = l + LAM * ((T[..., 2:] - 2 * T[..., 1:-1] + T[..., :-2]) ** 2).mean()   # table smoothness
            l.backward(); opt.step()
        if val:
            with torch.no_grad(): l = Fn.cross_entropy(m(C[val[0]:val[1]].long()), Y[val[0]:val[1]]).item()
            if l < best[0]: best = (l, {k: v.clone() for k, v in m.state_dict().items()}, e + 1)
    if val: m.load_state_dict(best[1])
    return best[2]

def conf(Y, P, day, nd):
    c = torch.bincount(day * 9 + Y * 3 + P, minlength=nd * 9); return c.view(nd, 3, 3).cpu().numpy()

def run(a, seeds):
    z = np.load(f"{D}/feat_{a}.npz"); s = z["s"].astype(np.int64); X = z["X"]; yr = z["yret"]
    ni = np.searchsorted(s, INIT); nv = np.searchsorted(s, INIT - DAY)       # init = [0,ni); train [0,nv), val [nv,ni)
    # --- everything below is fitted on the initial window only (leakage rule) ---
    thr = np.quantile(np.abs(yr[:ni]), 1 / 3)
    edges = np.quantile(X[:ni], np.linspace(0, 1, NB + 1)[1:-1], axis=0)    # [63,F]
    mu, sd = X[:ni].mean(0), X[:ni].std(0) + 1e-9
    y = np.where(yr < -thr, 0, np.where(yr > thr, 2, 1))
    codes = np.stack([np.searchsorted(edges[:, f], X[:, f]) for f in range(F)], 1).astype(np.uint8)
    print(a, "thr_bps", 1e4 * thr, "class share init", np.bincount(y[:ni], minlength=3) / ni, flush=True)
    C = torch.tensor(codes, device=dev); Y = torch.tensor(y, device=dev); Sg = torch.tensor(s, device=dev)
    day = torch.tensor(s // DAY - INIT // DAY, device=dev).clamp(min=0); nd = int(s[-1] // DAY - INIT // DAY + 1)
    Z = ((X - mu) / sd).clip(-5, 5); end = s[-1] + 1
    out = {p: np.zeros((len(seeds), nd, 3, 3), np.int64) for p in list(POL) + ["lr_never", "lr_retrain_1d"]}
    times = {p: [] for p in POL}; nupd = {p: np.zeros(len(seeds), int) for p in POL}
    for si, seed in enumerate(seeds):
        torch.manual_seed(seed); torch.cuda.manual_seed(seed)
        base = Net(seed).to(dev); E = fit(base, C, Y, 0, nv, 40, 2e-3, val=(nv, ni))
        lr0 = LogisticRegression(max_iter=300).fit(Z[:ni], y[:ni]); print(a, seed, "best epoch", E, flush=True)
        for pol, I in POL.items():
            m = Net(seed).to(dev); m.load_state_dict(base.state_dict()); tau = INIT; seen = ni
            while tau < end:
                nxt = tau + (I or end); lo, hi = np.searchsorted(s, tau), np.searchsorted(s, nxt)
                if hi > lo:
                    nl = np.searchsorted(s, tau - H)                   # samples with s+H<tau: label complete before tau
                    if I and nl > seen:                                 # update only if new labelled data exists
                        w = tau - (W_RT if pol == "retrain_1d" else W_FT); a_ = np.searchsorted(s, w)
                        torch.cuda.synchronize(); t = time.time()
                        if pol == "retrain_1d": m = Net(seed).to(dev); fit(m, C, Y, a_, nl, E, 2e-3)
                        else: fit(m, C, Y, a_, nl, 1 if SENS else 2, 1e-4 if SENS else 5e-4)
                        torch.cuda.synchronize(); times[pol].append(time.time() - t); nupd[pol][si] += 1; seen = nl
                    with torch.no_grad(): P = torch.cat([m(C[i:min(i + 20000, hi)].long()).argmax(1) for i in range(lo, hi, 20000)])
                    out[pol][si] += conf(Y[lo:hi], P, day[lo:hi], nd)
                tau = nxt
        for nm, I in (("lr_never", None), ("lr_retrain_1d", DAY)):
            lr = lr0; tau = INIT
            while tau < end:
                nxt = tau + (I or end); l, h = np.searchsorted(s, tau), np.searchsorted(s, nxt)
                if h > l:
                    if I:
                        a_, nl = np.searchsorted(s, tau - W_RT), np.searchsorted(s, tau - H)
                        if nl - a_ > 100: lr = LogisticRegression(max_iter=300).fit(Z[a_:nl], y[a_:nl])
                    P = torch.tensor(lr.predict(Z[l:h]), device=dev)
                    out[nm][si] += conf(Y[l:h], P, day[l:h], nd)
                tau = nxt

        print(a, seed, "done", {p: round(float(np.trace(out[p][si].sum(0)) / out[p][si].sum()), 4) for p in out}, flush=True)
    np.savez(f"results/conf_{a}{'_sens' if SENS else ''}.npz", seeds=seeds, thr=thr, E=E, **out)
    with open(f"results/upd_{a}{'_sens' if SENS else ''}.csv", "w") as f:
        f.write("policy,updates_per_seed,median_update_ms,p95_update_ms\n")
        for p in POL: t = np.array(times[p] or [0]) * 1e3; f.write(f"{p},{nupd[p].mean():.0f},{np.median(t):.1f},{np.percentile(t,95):.1f}\n")

if __name__ == "__main__":
    run(sys.argv[1], [int(x) for x in sys.argv[2].split(",")] if len(sys.argv) > 2 else [0, 1, 2])
