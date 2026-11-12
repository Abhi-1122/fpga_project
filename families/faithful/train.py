#!/usr/bin/env python3
"""train.py <poly|neura> <name> [key=value ...]   faithful PolyLUT / NeuraLUT training on JSC (ports in qnn.py).
Recipe = official train.py: AdamW(lr, betas (0.5,0.999), weight_decay on non-bn/bias/learned_value params), CosineAnnealingWarmRestarts(T_0=100 epochs, T_mult=1)
stepped per batch, CrossEntropy, batch 1024, shuffle. (PolyLUT datasets/jet_substructure/train.py:105-201; NeuraLUT v1.0.0 train.py:101-203.)
Differences: checkpoint = best VALIDATION accuracy (official: best TEST accuracy, train.py:199); validation = held-out 10% of train (official:
validation = the training set, train.py:414); no wandb. Test is evaluated once, through the integer golden model, after the checkpoint is fixed."""
import sys, os, json, time, numpy as np, torch, torch.nn as nn, torch.nn.functional as Fn
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); sys.path.insert(0, H + "/../simplified")
import data, qnn, ir as IR

dev = "cuda"
OUT = os.path.expanduser("~/fam_work/ir"); os.makedirs(OUT, exist_ok=True)
# configs: PolyLUT train.py:38-53 (jsc-m-lite), NeuraLUT v1.0.0 train.py:38-52 (jsc-2l); L = the large architecture L of REPORT.md (bits 3/3/4 as families/simplified TableNet obits=4)
CFG = {
    "polylut_mlite": dict(kind="poly", hidden=[64, 32], bits_in=3, bits_hid=3, bits_out=3, fan=4, deg=6, epochs=1000, lr=1e-3, wd=0.0, seed=1697, bs=1024),
    "neuralut_2l": dict(kind="neura", hidden=[32], bits_in=4, bits_hid=4, bits_out=4, fan=3, N=8, epochs=1000, lr=1e-3, wd=0.0, seed=8766, bs=1024),
    "polylut_L": dict(kind="poly", hidden=[256, 128, 64], bits_in=3, bits_hid=3, bits_out=4, fan=4, deg=6, epochs=1000, lr=1e-3, wd=0.0, seed=1697, bs=1024, wiring_seed=11),
}


def tablenet_wiring(hidden, F, seed, nfeat=16, nout=5):
    """wiring drawn exactly as families/simplified/train_fams.py TableNet.__init__ (RandomState(seed), choice(n_prev, F, replace=False) per neuron, layer by layer)"""
    g = np.random.RandomState(seed); sizes = [nfeat] + list(hidden) + [nout]
    return [np.stack([g.choice(sizes[l], size=F, replace=False) for _ in range(sizes[l + 1])]) for l in range(len(sizes) - 1)]


@torch.no_grad()
def predict(net, X, fast, bs=8192):
    return torch.cat([net(X[s:s + bs], fast=fast).argmax(1) for s in range(0, len(X), bs)])


def arch_sha(ir_):
    """sha256 of the pruned source lists, definition in bitpatch/mkarch.py (src_sha)"""
    import hashlib
    h = hashlib.sha256()
    for l, L in enumerate(IR.prune(ir_)["layers"]):
        n, k = L["src"].shape
        h.update(b"layer %d %d %d %d\n" % (l, n, k, L["nb"])); h.update(np.ascontiguousarray(L["src"], dtype="<i4").tobytes())
    return h.hexdigest()


def check_arch(ir_):
    want = json.load(open(H + "/../../bitpatch/L/arch.json"))["src_sha256"]; got = arch_sha(ir_)
    print("arch sha256", got, "== bitpatch/L/arch.json" if got == want else f"!= {want}", flush=True)
    assert got == want, "L wiring differs from bitpatch/L/arch.json: stop and report"
    return got


def main():
    arch, name = sys.argv[1], sys.argv[2]
    c = dict(CFG[arch]); kv = dict(a.split("=") for a in sys.argv[3:])
    src = kv.pop("data", "r2")
    for k, v in kv.items(): c[k] = type(c.get(k, ""))(v) if not isinstance(c.get(k), list) else [int(t) for t in v.split(",")]
    torch.manual_seed(c["seed"]); np.random.seed(c["seed"])
    Xtr, ytr, Xva, yva, Xte, yte = data.load(src)
    wiring = tablenet_wiring(c["hidden"], c["fan"], c["wiring_seed"]) if "wiring_seed" in c else None
    net = qnn.LUTNet(c["kind"], c["hidden"], c["bits_in"], c["bits_hid"], c["bits_out"], c["fan"], deg=c.get("deg"), N=c.get("N"), wiring=wiring,
                     fast=(c["kind"] == "poly")).to(dev)
    if arch == "polylut_L": net.eval(); check_arch(net.to_ir()); net.train()
    g = lambda a, t=torch.float32: torch.as_tensor(a).to(dev, t)
    Xtr_t, ytr_t, Xva_t, yva_t = g(Xtr), g(ytr, torch.long), g(Xva), g(yva, torch.long)
    nodecay = ("bn", "bias", "learned_value")
    pd = [(n, p) for n, p in net.named_parameters()]
    opt = torch.optim.AdamW([dict(params=[p for n, p in pd if not any(s in n for s in nodecay)], weight_decay=c["wd"]),
                             dict(params=[p for n, p in pd if any(s in n for s in nodecay)], weight_decay=0.0)], lr=c["lr"], betas=(0.5, 0.999))
    bs, E = c["bs"], c["epochs"]; steps = (len(ytr) + bs - 1) // bs
    sched = torch.optim.lr_scheduler.CosineAnnealingWarmRestarts(opt, T_0=steps * 100, T_mult=1)
    ck = f"{OUT}/{name}.ckpt"; best = (-1.0, None, -1); ep0 = 0; t_prev = 0.0
    if os.path.exists(ck):
        z = torch.load(ck, map_location=dev); net.load_state_dict(z["net"]); opt.load_state_dict(z["opt"]); sched.load_state_dict(z["sched"])
        best, ep0, t_prev = z["best"], z["ep"] + 1, z["t"]; print(f"resumed at epoch {ep0}", flush=True)
    t0 = time.time() - t_prev
    for ep in range(ep0, E):
        net.train(); perm = torch.randperm(len(ytr), device=dev); tl = 0.0
        for s in range(0, len(ytr), bs):
            idx = perm[s:s + bs]
            loss = Fn.cross_entropy(net(Xtr_t[idx]), ytr_t[idx])
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step(); sched.step(); tl += loss.detach()
        net.eval(); va = float((predict(net, Xva_t, net.fast) == yva_t).float().mean())
        if va > best[0]: best = (va, {k: v.clone() for k, v in net.state_dict().items()}, ep)
        print(f"ep {ep} loss {float(tl)/steps:.4f} val {va:.4f} best {best[0]:.4f}@{best[2]} ({time.time()-t0:.0f}s)", flush=True)
        if ep % 25 == 24: torch.save(dict(net=net.state_dict(), opt=opt.state_dict(), sched=sched.state_dict(), best=best, ep=ep, t=time.time() - t0), ck)
    train_seconds = time.time() - t0
    net.load_state_dict(best[1]); net.eval().double()
    Xva_d, Xte_d = g(Xva, torch.float64), g(Xte, torch.float64)
    ir_ = net.to_ir()
    cva, cte = net.input_codes(Xva_d), net.input_codes(Xte_d)
    bva, bte = IR.bits_of(cva, c["bits_in"]), IR.bits_of(cte, c["bits_in"])
    gva = IR.predict(ir_, bva)
    pf = torch.cat([predict(net, Xva_d[s:s + 256], False, 256) for s in range(0, len(Xva_d), 256)]).cpu().numpy()      # literal float model, double
    gte = IR.predict(ir_, bte)
    w = net.layers[-1].quant.post[0].weight.item()
    sha = check_arch(ir_) if arch == "polylut_L" else None
    res = dict(name=name, arch=arch, data=src, src_sha256=sha, **{k: v for k, v in c.items()}, best_epoch=best[2], val_acc_float32_fast=best[0],
               val_acc_int=float((gva == yva).mean()), val_acc_float64=float((pf == yva).mean()), float_int_agreement_val=float((pf == gva).mean()),
               test_acc_int=float((gte == yte).mean()), out_scale_weight=w, train_seconds=train_seconds)
    print(json.dumps(res))
    assert w > 0, "output ScalarBiasScale weight must stay positive for argmax equivalence"
    real_idx = np.random.RandomState(2026).choice(len(yte), 5000, replace=False)
    np.savez_compressed(f"{OUT}/{name}.npz", real_bits=bte[real_idx], nin=ir_["nin"], popcount=-1,
                        **{f"src{l}": L["src"] for l, L in enumerate(ir_["layers"])}, **{f"tab{l}": L["tab"] for l, L in enumerate(ir_["layers"])},
                        nb=np.array([L["nb"] for L in ir_["layers"]]))
    json.dump(res, open(f"{OUT}/{name}.json", "w"), indent=1)
    torch.save(best[1], f"{OUT}/{name}.best.pt")


if __name__ == "__main__":
    main()
