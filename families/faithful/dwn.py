#!/usr/bin/env python3
"""Faithful pure-torch DWN (alanbacellar/DWN @9f887a0, src/torch_dwn) on JSC. usage: dwn.py <name> layers=360 tau=0.1 [data=cernbox|r2] [z=200] [seed=1]
Ports (file:line in the official repository):
  DistributiveThermometer   binarization.py:41-52 (+ Thermometer.fit/binarize :23-39)
  LearnableMapping          mapping.py:12-36  (argmax forward, (2x-1)^T g weight gradient, softmax(w/tau) input gradient; tau 0.001 default)
  EFD forward / backward    custom_operators/cuda/efd_cuda_kernel.cu:8-29, 61-98 (CUDA kernel -> batched torch); alpha=0.5*0.75^(n-1), beta=0.25/0.75: lut_layer.py:46-53
  LUTLayer + STE + clamp    lut_layer.py:25-89, utils.py:20-27 (output (x>0), straight-through gradient; LUTs clamped to [-1,1] while training)
  GroupSum                  utils.py:8-18 (sum over k groups / tau)
Recipe: DWN paper arXiv 2410.11112 Table 14, JSC rows (z=200 thermometer bits, 1 LUT layer, learnable mapping, batch 100, Adam, lr 1e-2 (14 ep), 1e-3 (14), 1e-4 (4)):
  sm 1x10 tau 1/0.7, sm 1x50 tau 1/0.3, md 1x360 tau 1/0.1, lg 1x2400 tau 1/0.03. The official repo has no JSC script (only examples/mnist.py:28-36 for the layer stack and optimiser).
Differences from the official run: validation = held-out 10% of train, checkpoint = best-validation epoch; thermometer fitted on the 90% train part."""
import sys, os, json, time, numpy as np, torch, torch.nn as nn
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); sys.path.insert(0, H + "/../simplified")
import data, ir as IR
dev = "cuda"
OUT = os.path.expanduser("~/fam_work/ir")


def thermo_fit(x, T):                          # binarization.py:41-47 (feature_wise=True); returns thresholds [16,T]
    d = torch.sort(x, dim=0)[0]
    idx = torch.tensor([int(d.shape[0] * i / (T + 1)) for i in range(1, T + 1)])
    return d[idx].T.contiguous()


def thermo(x, th): return (x.unsqueeze(-1) > th).flatten(1).float()           # binarization.py:35-39 ; bit (f,t) at f*T+t


class LMFn(torch.autograd.Function):          # mapping.py:12-23
    @staticmethod
    def forward(ctx, x, w, tau):
        ctx.save_for_backward(x, w); ctx.tau = tau
        return x[:, w.argmax(0)]
    @staticmethod
    def backward(ctx, g):
        x, w = ctx.saved_tensors
        return g @ torch.softmax(w / ctx.tau, dim=0).T, (2 * x - 1).T @ g, None


_C = {}
def efd_coeff(n, alpha, beta, device):
    """C[a,l,a2] = alpha*beta^popcount((a^a2) & ~(1<<l)) * (+1 if bit l of a2 else -1)   (efd_cuda_kernel.cu:85-90)"""
    k = (n, alpha, beta, str(device))
    if k not in _C:
        K = 2 ** n; a = np.arange(K)
        d = np.array([[[bin((i ^ j) & ~(1 << l)).count("1") for j in a] for l in range(n)] for i in a])
        sg = (((a[None, None, :] >> np.arange(n)[None, :, None]) & 1) * 2 - 1)
        _C[k] = torch.tensor(alpha * beta ** d * sg, dtype=torch.float32, device=device)
    return _C[k]


class EFD(torch.autograd.Function):           # efd_cuda_kernel.cu forward :17-27, backward :72-96
    @staticmethod
    def forward(ctx, x, mapping, luts, alpha, beta):
        n = mapping.shape[1]
        addr = ((x[:, mapping] > 0).long() << torch.arange(n, device=x.device)).sum(-1)       # [B,N]
        ctx.save_for_backward(x, mapping, luts, addr); ctx.ab = (alpha, beta)
        return luts.gather(1, addr.T).T
    @staticmethod
    def backward(ctx, g):
        x, mapping, luts, addr = ctx.saved_tensors; alpha, beta = ctx.ab
        N, K = luts.shape; n = mapping.shape[1]
        gl = torch.zeros_like(luts).scatter_add_(1, addr.T, g.T)                                 # :80
        C = efd_coeff(n, alpha, beta, x.device)                                                   # [a,l,a2]  :86-90
        w = torch.einsum("jk,alk->jal", luts, C)                                                  # [N,a,l]
        gin = w[torch.arange(N, device=x.device)[None, :], addr] * g.unsqueeze(-1)                # [B,N,n]
        gx = torch.zeros_like(x).index_add_(1, mapping.reshape(-1), gin.reshape(len(x), -1))      # atomicAdd :92
        return gx, None, gl, None, None


class STE(torch.autograd.Function):           # utils.py:20-27
    @staticmethod
    def forward(ctx, x): return (x > 0).float()
    @staticmethod
    def backward(ctx, g): return g


class DWN(nn.Module):
    def __init__(self, nin, N, tau, n=6, lm_tau=0.001):
        super().__init__()
        self.N, self.n, self.tau, self.lm_tau = N, n, tau, lm_tau
        self.lm_w = nn.Parameter(torch.rand(nin, N * n))                          # mapping.py:30
        self.luts = nn.Parameter(torch.rand(N, 2 ** n) * 2 - 1)                    # lut_layer.py:65-66
        self.register_buffer("ident", torch.arange(N * n).reshape(N, n))           # lut_layer.py:60
        self.alpha, self.beta = 0.5 * 0.75 ** (n - 1), 0.25 / 0.75
    def forward(self, x):
        if self.training:
            with torch.no_grad(): self.luts.clamp_(-1, 1)                           # lut_layer.py:70-73
        x = LMFn.apply(x, self.lm_w, self.lm_tau)
        x = STE.apply(EFD.apply(x, self.ident, self.luts, self.alpha, self.beta))
        return x.view(len(x), 5, -1).sum(-1) / self.tau                            # GroupSum(5, tau)  utils.py:16-18
    def to_ir(self, nin):
        src = self.lm_w.argmax(0).reshape(self.N, self.n).cpu().numpy().astype(np.int64)
        return dict(nin=nin, layers=[dict(src=src, tab=(self.luts > 0).long().cpu().numpy(), nb=1)], popcount=self.N // 5)


def main():
    name = sys.argv[1]; kv = dict(a.split("=") for a in sys.argv[2:])
    N, tau, T, seed, src = int(kv["layers"]), float(kv["tau"]), int(kv.get("z", 200)), int(kv.get("seed", 1)), kv.get("data", "r2")
    epochs, bs = int(kv.get("epochs", 32)), int(kv.get("bs", 100))
    torch.manual_seed(seed); np.random.seed(seed)
    Xtr, ytr, Xva, yva, Xte, yte = data.load(src)
    g = lambda a, t=torch.float32: torch.as_tensor(a).to(dev, t)
    Xtr_t, ytr_t, Xva_t, yva_t = g(Xtr), g(ytr, torch.long), g(Xva), g(yva, torch.long)
    th = thermo_fit(Xtr_t, T)
    net = DWN(16 * T, N, tau).to(dev)
    opt = torch.optim.Adam(net.parameters(), lr=1e-2)
    sched = torch.optim.lr_scheduler.StepLR(opt, gamma=0.1, step_size=14)            # examples/mnist.py:35 ; 14/14/4 epochs as Table 14
    ce = nn.functional.cross_entropy
    best = (-1.0, None, -1); t0 = time.time()
    for ep in range(epochs):
        net.train(); perm = torch.randperm(len(ytr), device=dev); tl = 0.0; nb = 0
        for s in range(0, len(ytr), bs):
            idx = perm[s:s + bs]
            loss = ce(net(thermo(Xtr_t[idx], th)), ytr_t[idx]); opt.zero_grad(); loss.backward(); opt.step(); tl += loss.detach(); nb += 1
        sched.step(); net.eval()
        with torch.no_grad(): va = float(torch.cat([net(thermo(Xva_t[s:s + 4096], th)).argmax(1) for s in range(0, len(yva), 4096)]).eq(yva_t).float().mean())
        if va > best[0]: best = (va, {k: v.clone() for k, v in net.state_dict().items()}, ep)
        print(f"ep {ep} loss {float(tl)/nb:.4f} val {va:.4f} best {best[0]:.4f}@{best[2]} ({time.time()-t0:.0f}s)", flush=True)
    train_seconds = time.time() - t0
    net.load_state_dict(best[1]); net.eval()
    ir_ = net.to_ir(16 * T)
    bva = thermo(Xva_t, th).cpu().numpy().astype(np.uint8); bte = thermo(g(Xte), th).cpu().numpy().astype(np.uint8)
    with torch.no_grad(): pf = torch.cat([net(thermo(Xva_t[s:s + 4096], th)).argmax(1) for s in range(0, len(yva), 4096)]).cpu().numpy()
    gva = IR.predict(ir_, bva); gte = IR.predict(ir_, bte)
    res = dict(name=name, arch="dwn", data=src, z=T, layers=N, tau=tau, seed=seed, epochs=epochs, bs=bs, best_epoch=best[2], val_acc_float=best[0],
               val_acc_int=float((gva == yva).mean()), float_int_agreement_val=float((pf == gva).mean()), test_acc_int=float((gte == yte).mean()),
               train_seconds=train_seconds)
    print(json.dumps(res))
    real_idx = np.random.RandomState(2026).choice(len(yte), 5000, replace=False)
    np.savez_compressed(f"{OUT}/{name}.npz", real_bits=bte[real_idx], nin=ir_["nin"], popcount=ir_["popcount"], src0=ir_["layers"][0]["src"],
                        tab0=ir_["layers"][0]["tab"], nb=np.array([1]))
    json.dump(res, open(f"{OUT}/{name}.json", "w"), indent=1)


if __name__ == "__main__":
    main()
