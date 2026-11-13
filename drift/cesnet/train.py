"""Train one model of the CESNET check (CESNET-QUIC22 or CESNET-TLS-Year22) on one day and score it on every prepared day of the same dataset.
usage: python3.12 train.py VARIANT DAY MODEL [--epochs 100] [--seed 1697] [--device cuda] [--work ~/cesnet_work]
  VARIANT early10 | Lcompat    DAY 20221101 ...    MODEL poly_s | poly_L | mlp
Recipe of families/faithful/train.py (AdamW lr 1e-3 betas (0.5, 0.999), cosine warm restarts stepped per batch, batch 1024, checkpoint = best
validation accuracy). The official T_0 is 100 of 1000 epochs, so T_0 = epochs/10 here (recorded in the json).
poly_s = polylut_mlite recipe (hidden 64/32, 3/3/3 bits, fan 4, degree 6); poly_L = polylut_L with wiring_seed 11 (check_arch must pass);
mlp = float ReLU 256/128. LUT models are scored through the integer golden model (ir.py), not the float network.
Writes <work>/models/<variant>_<model>_<day>.{json,pt,npz} and .preds.npz (predictions on the whole of every prepared day)."""
import argparse, glob, importlib.util, json, os, sys, time, numpy as np, torch, torch.nn as nn, torch.nn.functional as Fn
H = os.path.dirname(os.path.abspath(__file__)); FAITH = H + "/../../families/faithful"
sys.path.insert(0, FAITH); sys.path.insert(0, H + "/../../families/simplified")
import qnn, ir as IR
spec = importlib.util.spec_from_file_location("ftrain", FAITH + "/train.py"); ftrain = importlib.util.module_from_spec(spec); spec.loader.exec_module(ftrain)

CFG = {
    "poly_s": dict(kind="poly", hidden=[64, 32], bits_in=3, bits_hid=3, bits_out=3, fan=4, deg=6),
    "poly_L": dict(kind="poly", hidden=[256, 128, 64], bits_in=3, bits_hid=3, bits_out=4, fan=4, deg=6, wiring_seed=11),
    "mlp": dict(kind="mlp", hidden=[256, 128]),
}


def scores(net, X, fast=None):
    return net(X, fast=fast) if isinstance(net, qnn.LUTNet) else net(X)


@torch.no_grad()
def predict(net, X, fast=None, bs=8192):
    return torch.cat([scores(net, X[s:s + bs], fast).argmax(1) for s in range(0, len(X), bs)])


def golden(net, ir_, X, bits_in, dev, chunk=20000):
    """integer golden model on raw features: input quantiser codes -> bits -> table lookups"""
    return np.concatenate([IR.predict(ir_, IR.bits_of(net.input_codes(torch.as_tensor(X[s:s + chunk], dtype=torch.float64, device=dev)), bits_in))
                           for s in range(0, len(X), chunk)])


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("variant"); ap.add_argument("day"); ap.add_argument("model", choices=list(CFG))
    ap.add_argument("--epochs", type=int, default=100); ap.add_argument("--seed", type=int, default=1697); ap.add_argument("--device", default="cuda")
    ap.add_argument("--work", default="~/cesnet_work"); a = ap.parse_args()
    W = os.path.expanduser(a.work); dev = a.device; c = dict(CFG[a.model]); name = f"{a.variant}_{a.model}_{a.day}"
    os.makedirs(W + "/models", exist_ok=True)
    days = sorted(f.split("_")[-1][:-4] for f in glob.glob(f"{W}/{a.variant}_2*.npz"))
    D = {d: np.load(f"{W}/{a.variant}_{d}.npz") for d in days}
    X, y, sp = D[a.day]["X"], D[a.day]["y"], D[a.day]["split"]; K = len(D[a.day]["classes"]); nfeat = X.shape[1]
    torch.manual_seed(a.seed); np.random.seed(a.seed)
    g = lambda v, t=torch.float32: torch.as_tensor(v).to(dev, t)
    Xtr, ytr, Xva, yva = g(X[sp == 0]), g(y[sp == 0], torch.long), g(X[sp == 1]), g(y[sp == 1], torch.long)
    if a.model == "mlp":
        net = nn.Sequential(nn.Linear(nfeat, 256), nn.ReLU(), nn.Linear(256, 128), nn.ReLU(), nn.Linear(128, K)).to(dev)
    else:
        wiring = ftrain.tablenet_wiring(c["hidden"], c["fan"], c["wiring_seed"], nfeat, K) if "wiring_seed" in c else None
        net = qnn.LUTNet("poly", c["hidden"], c["bits_in"], c["bits_hid"], c["bits_out"], c["fan"], deg=c["deg"], wiring=wiring, nfeat=nfeat, nout=K).to(dev)
        if a.model == "poly_L":
            assert (nfeat, K) == (16, 5), "poly_L is the 16 input x 5 output template"
            net.eval(); ftrain.check_arch(net.to_ir()); net.train()
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, betas=(0.5, 0.999), weight_decay=0.0)      # official wd is 0.0 for every recipe used here
    bs = 1024; steps = (len(ytr) + bs - 1) // bs; T0 = max(1, a.epochs // 10)
    sched = torch.optim.lr_scheduler.CosineAnnealingWarmRestarts(opt, T_0=steps * T0, T_mult=1)
    best = (-1.0, None, -1); t0 = time.time()
    for ep in range(a.epochs):
        net.train(); perm = torch.randperm(len(ytr), device=dev); tl = 0.0
        for s in range(0, len(ytr), bs):
            idx = perm[s:s + bs]; loss = Fn.cross_entropy(scores(net, Xtr[idx]), ytr[idx])
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step(); sched.step(); tl += loss.detach()
        net.eval(); va = float((predict(net, Xva) == yva).float().mean())
        if va > best[0]: best = (va, {k: v.clone() for k, v in net.state_dict().items()}, ep)
        print(f"ep {ep} loss {float(tl)/steps:.4f} val {va:.4f} best {best[0]:.4f}@{best[2]} ({time.time()-t0:.0f}s)", flush=True)
    secs = time.time() - t0
    net.load_state_dict(best[1]); net.eval()
    res = dict(name=name, variant=a.variant, day=a.day, model=a.model, **c, epochs=a.epochs, T0_epochs=T0, seed=a.seed, device=dev, n_train=len(ytr), n_classes=K,
               best_epoch=best[2], train_seconds=secs, val_acc_float32=best[0])
    if a.model == "mlp":
        te = sp == 2
        pr = {d: predict(net, g(D[d]["X"])).cpu().numpy().astype(np.int8) for d in days}
        res.update(val_acc=best[0], test_acc=float((pr[a.day][te] == y[te]).mean()))
    else:
        net.double(); ir_ = net.to_ir()
        pr = {d: golden(net, ir_, D[d]["X"], c["bits_in"], dev).astype(np.int8) for d in days}
        va_, te = sp == 1, sp == 2
        pf = torch.cat([predict(net, g(X[va_][s:s + 256], torch.float64), False, 256) for s in range(0, int(va_.sum()), 256)]).cpu().numpy()   # literal float model
        w = net.layers[-1].quant.post[0].weight.item()
        assert w > 0, "output ScalarBiasScale weight must stay positive for argmax equivalence"
        pg = pr[a.day][va_]
        res.update(val_acc=float((pg == y[va_]).mean()), test_acc=float((pr[a.day][te] == y[te]).mean()), val_acc_float64=float((pf == y[va_]).mean()),
                   float_int_agreement_val=float((pf == pg).mean()), out_scale_weight=w, ir_neurons=[L["src"].shape[0] for L in IR.prune(ir_)["layers"]])
        np.savez_compressed(f"{W}/models/{name}.npz", nin=ir_["nin"], nb=np.array([L["nb"] for L in ir_["layers"]]),
                            **{f"src{l}": L["src"] for l, L in enumerate(ir_["layers"])}, **{f"tab{l}": L["tab"] for l, L in enumerate(ir_["layers"])})
    np.savez_compressed(f"{W}/models/{name}.preds.npz", **{f"pred_{d}": p for d, p in pr.items()})
    torch.save(best[1], f"{W}/models/{name}.pt")
    json.dump(res, open(f"{W}/models/{name}.json", "w"), indent=1); print(json.dumps(res))


if __name__ == "__main__":
    main()
