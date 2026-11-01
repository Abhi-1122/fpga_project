#!/usr/bin/env python3
"""Minimal torch implementations of PolyLUT, NeuraLUT and DWN for JSC (OpenML), exporting the integer table IR used by ir.py.
usage: train_fams.py poly|neura|dwn <name> key=value ...
  poly/neura: F= beta= hidden=64,32 obits=4 epochs= deg=2 N=8 (neura sub-MLP width) seed=
  dwn:        T= layers=96,50 (last must be 5*g) epochs= seed=
Model selection uses the validation split only; the test split is evaluated once, through the integer golden model, at the end."""
import sys, os, json, time, itertools, numpy as np, torch, torch.nn as nn, torch.nn.functional as Fn
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jsc, ir as IR

dev = "cuda"
OUT = os.path.expanduser("~/rq1_work/ir"); os.makedirs(OUT, exist_ok=True)


def code_to_val(c, B): return (2 * c - (2 ** B - 1)) / (2 ** B - 1)


def quant_act(y, B):
    lv = 2 ** B - 1
    u = (y.clamp(-1, 1) + 1) / 2 * lv
    c = torch.round(u)
    return u + (c - u).detach()                 # straight-through; returns code (float)


class TableLayer(nn.Module):
    """n neurons, each: F sources (codes of bits_in) -> function -> BN -> quant to bits_out. kind 'poly' or 'neura'."""
    def __init__(self, n_prev, n, F, bits_in, bits_out, kind, deg=2, N=8, gen=None):
        super().__init__()
        self.n, self.F, self.bi, self.bo, self.kind = n, F, bits_in, bits_out, kind
        src = np.stack([gen.choice(n_prev, size=F, replace=False) for _ in range(n)])
        self.register_buffer("src", torch.from_numpy(src))
        if kind == "poly":
            self.mon = [()] + [c for d in range(1, deg + 1) for c in itertools.combinations_with_replacement(range(F), d)]
            self.W = nn.Parameter(torch.randn(n, len(self.mon)) * 0.3)
        else:
            self.W1 = nn.Parameter(torch.randn(n, F, N) / F ** .5); self.b1 = nn.Parameter(torch.zeros(n, N))
            self.W2 = nn.Parameter(torch.randn(n, N, N) / N ** .5); self.b2 = nn.Parameter(torch.zeros(n, N))
            self.W3 = nn.Parameter(torch.randn(n, N) / N ** .5); self.Ws = nn.Parameter(torch.randn(n, F) / F ** .5)
            self.b3 = nn.Parameter(torch.zeros(n))
        self.bn = nn.BatchNorm1d(n)

    @staticmethod
    def _mono(x, m):
        r = x[..., m[0]]
        for i in m[1:]: r = r * x[..., i]
        return r

    def pre(self, x):                            # x [B,n,F] values -> y [B,n]
        if self.kind == "poly":
            feats = torch.stack([torch.ones_like(x[..., 0]) if len(m) == 0 else self._mono(x, m) for m in self.mon], -1)
            return (feats * self.W).sum(-1)
        h = Fn.relu(torch.einsum("bnf,nfh->bnh", x, self.W1) + self.b1)
        h = Fn.relu(torch.einsum("bnh,nhg->bng", h, self.W2) + self.b2)
        return torch.einsum("bnh,nh->bn", h, self.W3) + (x * self.Ws).sum(-1) + self.b3

    def forward(self, codes):                    # codes [B,n_prev] float -> codes [B,n]
        x = code_to_val(codes[:, self.src], self.bi)
        return quant_act(self.bn(self.pre(x)), self.bo)

    @torch.no_grad()
    def enumerate(self):                         # -> tab [n, 2^(F*bi)] int codes, address = sum code_f << (bi*f)
        K = 1 << (self.F * self.bi)
        a = torch.arange(K, device=dev)
        c = torch.stack([(a >> (self.bi * f)) & ((1 << self.bi) - 1) for f in range(self.F)], 1).float()
        x = code_to_val(c, self.bi)[:, None, :].expand(K, self.n, self.F).contiguous()
        out = []
        for s in range(0, K, 8192):
            out.append(torch.round(quant_act(self.bn(self.pre(x[s:s + 8192])), self.bo)))
        return torch.cat(out).T.long().cpu().numpy()


class TableNet(nn.Module):
    def __init__(self, kind, F, beta, hidden, obits, deg, N, seed, nfeat=16):
        super().__init__()
        g = np.random.RandomState(seed); self.beta = beta
        sizes = [nfeat] + list(hidden) + [5]
        self.layers = nn.ModuleList()
        for l in range(len(sizes) - 1):
            last = l == len(sizes) - 2
            self.layers.append(TableLayer(sizes[l], sizes[l + 1], F, beta, obits if last else beta, kind, deg, N, g))
        self.obits = obits
        self.scale = nn.Parameter(torch.tensor(4.0))
    def forward(self, codes):
        for L in self.layers: codes = L(codes)
        return code_to_val(codes, self.obits) * self.scale
    def to_ir(self):
        layers = []
        for l, L in enumerate(self.layers):
            nprev_bits = self.beta if l else self.beta                 # bits per previous neuron / feature
            src = np.zeros((L.n, L.F * L.bi), dtype=np.int64)
            s = L.src.cpu().numpy()
            for i in range(L.n):
                for f in range(L.F):
                    for b in range(L.bi): src[i, f * L.bi + b] = s[i, f] * L.bi + b
            layers.append(dict(src=src, tab=L.enumerate(), nb=L.bo))
        return dict(nin=16 * self.beta, layers=layers, popcount=None)


# ---------------------------------------------------------------- DWN
class LUTLayer(nn.Module):
    """n LUT6 nodes on binary inputs; hard forward, EFD-style backward (Bacellar et al. 2024), fixed random connectivity."""
    def __init__(self, n_prev, n, gen, k=6):
        super().__init__()
        self.n, self.k = n, k
        perm = np.concatenate([gen.permutation(n_prev) for _ in range(int(np.ceil(n * k / n_prev)))])[: n * k].reshape(n, k)
        for i in range(n):                                              # avoid duplicate sources in one node
            while len(set(perm[i])) < k: perm[i] = gen.choice(n_prev, k, replace=False)
        self.register_buffer("src", torch.from_numpy(perm))
        self.W = nn.Parameter(torch.empty(n, 1 << k).uniform_(-1, 1))
        A = np.arange(1 << k); bits = (A[:, None] >> np.arange(k)) & 1                 # [64,k]
        H = (bits[:, None, :] != bits[None, :, :]).sum(-1)                              # hamming [64,64]
        M = np.zeros((1 << k, k, 1 << k))                                               # M[a,j,a'] = (a'_j - a_j)/H^2
        for a in range(1 << k):
            for a2 in range(1 << k):
                if a != a2: M[a, :, a2] = (bits[a2] - bits[a]) / H[a, a2] ** 2
        self.register_buffer("M", torch.tensor(M, dtype=torch.float32))
        self.register_buffer("pw", torch.tensor(1 << np.arange(k), dtype=torch.long))

    def forward(self, x):                                                               # x [B,n_prev] in {0,1}
        return LUTFn.apply(x[:, self.src], self.W, self.M, self.pw)

    def table(self): return (self.W > 0).long().cpu().numpy()


class LUTFn(torch.autograd.Function):
    @staticmethod
    def forward(ctx, xs, W, M, pw):                                                     # xs [B,n,k]
        a = (xs.long() * pw).sum(-1)                                                    # [B,n]
        T = (W > 0).float()
        y = T.gather(1, a.T).T                                                          # [B,n]
        ctx.save_for_backward(a, T, M); ctx.shape = W.shape
        return y
    @staticmethod
    def backward(ctx, g):
        a, T, M = ctx.saved_tensors
        n, K = ctx.shape
        # table gradient: dL/dy at the accessed address
        gW = torch.zeros(n, K, device=g.device).scatter_add_(1, a.T, g.T)
        # input gradient (EFD): sum_a' (T[a']-T[a]) (a'_j-a_j)/H^2
        P = torch.einsum("ajc,nc->naj", M, T) - T[:, :, None] * M.sum(-1)[None]         # [n,64,k]
        gx = g[:, :, None] * P[torch.arange(n, device=g.device)[None, :], a]            # [B,n,k]
        return gx, gW, None, None


class DWNNet(nn.Module):
    def __init__(self, T, layers, seed):
        super().__init__()
        g = np.random.RandomState(seed); self.T = T
        sizes = [16 * T] + list(layers); self.ls = nn.ModuleList(LUTLayer(sizes[i], sizes[i + 1], g) for i in range(len(layers)))
        self.g = layers[-1] // 5
    def forward(self, x):
        for L in self.ls: x = L(x)
        return x.view(len(x), 5, self.g).sum(-1)
    def to_ir(self):
        layers = [dict(src=L.src.cpu().numpy().astype(np.int64), tab=L.table(), nb=1) for L in self.ls]
        return dict(nin=16 * self.T, layers=layers, popcount=self.g)


def thermo(X, th):                                   # th [16,T] thresholds -> bits [N, 16*T], feature f threshold t at f*T+t
    return (X[:, :, None] > th[None]).reshape(len(X), -1).astype(np.uint8)


# ---------------------------------------------------------------- driver
def acc(ir, bits, y):
    return float((IR.predict(ir, bits) == y).mean())


def main():
    fam, name = sys.argv[1], sys.argv[2]
    kv = dict(a.split("=") for a in sys.argv[3:])
    seed = int(kv.get("seed", 1)); epochs = int(kv.get("epochs", 30)); torch.manual_seed(seed); np.random.seed(seed)
    Xtr, ytr, Xva, yva, Xte, yte = jsc.load()
    t0 = time.time()
    if fam == "dwn":
        T = int(kv.get("T", 3)); layers = [int(v) for v in kv["layers"].split(",")]
        q = (np.arange(T) + 1) / (T + 1)
        th = np.quantile(Xtr, q, axis=0).T.astype(np.float32)                 # [16,T], fitted on the training split
        B = {s: torch.from_numpy(thermo(X, th)).float().to(dev) for s, X in (("tr", Xtr), ("va", Xva), ("te", Xte))}
        Btr_np = {s: thermo(X, th) for s, X in (("va", Xva), ("te", Xte))}
        net = DWNNet(T, layers, seed).to(dev); tau = float(kv.get("tau", 2.0)); g = net.g
        fwd = lambda x: (net(x) - g / 2) / tau
        lr = float(kv.get("lr", 0.02))
        info = dict(T=T, layers=layers, tau=tau)
    else:
        F, beta = int(kv["F"]), int(kv["beta"]); hidden = [int(v) for v in kv.get("hidden", "64,32").split(",")]
        obits = int(kv.get("obits", 4)); deg = int(kv.get("deg", 2)); N = int(kv.get("N", 8))
        Ctr, th = jsc.quantile_codes(Xtr, Xtr, beta)
        enc = lambda X: np.stack([np.searchsorted(th[f], X[:, f], side="right") for f in range(16)], 1)
        C = {"tr": Ctr, "va": enc(Xva), "te": enc(Xte)}
        B = {s: torch.from_numpy(c).float().to(dev) for s, c in C.items()}
        net = TableNet("poly" if fam == "poly" else "neura", F, beta, hidden, obits, deg, N, seed).to(dev)
        fwd = net; lr = float(kv.get("lr", 3e-3))
        info = dict(F=F, beta=beta, hidden=hidden, obits=obits, deg=deg, N=N if fam == "neura" else None, width=F * beta)
    ytr_t = torch.from_numpy(ytr).to(dev); yva_t = torch.from_numpy(yva).to(dev)
    opt = torch.optim.Adam(net.parameters(), lr=lr)
    bs = int(kv.get("bs", 1024)); steps = epochs * (len(ytr) // bs)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=lr, total_steps=steps, pct_start=0.1)
    best = (-1, None, -1)
    for ep in range(epochs):
        net.train(); perm = torch.randperm(len(ytr), device=dev); tl = 0
        for s in range(0, len(ytr) - bs + 1, bs):
            idx = perm[s:s + bs]
            loss = Fn.cross_entropy(fwd(B["tr"][idx]), ytr_t[idx])
            opt.zero_grad(); loss.backward(); opt.step(); sched.step()
            if fam == "dwn":
                with torch.no_grad():
                    for L in net.ls: L.W.clamp_(-1, 1)
            tl += loss.item()
        net.eval()
        with torch.no_grad():
            va = float((torch.cat([fwd(B["va"][s:s + 8192]).argmax(1) for s in range(0, len(yva), 8192)]) == yva_t).float().mean())
        if va > best[0]:
            best = (va, {k: v.clone() for k, v in net.state_dict().items()}, ep)
        print(f"ep {ep} loss {tl/(len(ytr)//bs):.4f} val {va:.4f} ({time.time()-t0:.0f}s)", flush=True)
    net.load_state_dict(best[1]); net.eval()
    ir_ = net.to_ir()
    if fam == "dwn": bits_va, bits_te = Btr_np["va"], Btr_np["te"]
    else: bits_va, bits_te = IR.bits_of(C["va"], beta), IR.bits_of(C["te"], beta)
    gva, gte = acc(ir_, bits_va, yva), acc(ir_, bits_te, yte)
    with torch.no_grad():                                    # float-model vs integer-golden agreement on val
        pf = torch.cat([fwd(B["va"][s:s + 8192]).argmax(1) for s in range(0, len(yva), 8192)]).cpu().numpy()
    agree = float((pf == IR.predict(ir_, bits_va)).mean())
    res = dict(name=name, fam=fam, seed=seed, epochs=epochs, best_epoch=best[2], val_acc_float=best[0], val_acc_int=gva,
               test_acc_int=gte, float_int_agreement_val=agree, train_seconds=time.time() - t0, **info)
    print(json.dumps(res))
    real_idx = np.random.RandomState(2026).choice(len(yte), 5000, replace=False)       # real test inputs for the netlist simulation
    np.savez_compressed(f"{OUT}/{name}.npz", real_bits=bits_te[real_idx], nin=ir_["nin"], popcount=-1 if ir_["popcount"] is None else ir_["popcount"],
                        **{f"src{l}": L["src"] for l, L in enumerate(ir_["layers"])}, **{f"tab{l}": L["tab"] for l, L in enumerate(ir_["layers"])},
                        nb=np.array([L["nb"] for L in ir_["layers"]]))
    json.dump(res, open(f"{OUT}/{name}.json", "w"), indent=1)


if __name__ == "__main__":
    main()
