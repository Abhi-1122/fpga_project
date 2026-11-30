"""Partial update after drift: fine-tune only a subset of the tables of the January poly_L model on the December training split.
usage: python3.12 finetune.py [--work ~/cesnet_work/tls] [--out ~/cesnet_work/tls/partial] [--base 20220111] [--target 20221206]
                              [--epochs 30] [--seed 1697] [--strategies random,layer,importance,frame] [--fracs 0,0.01,...]
Model: Lcompat poly_L (the architecture of the routed L template, 231 live table neurons = 45,632 LUT6 cells), start point = the stored
January model (<work>/models/Lcompat_poly_L_<base>.pt), data = <work>/Lcompat_<target>.npz (train split 0, validation split 1, test split 2).
Only the weights and biases of the polynomial and the BatchNorm affine parameters of the CHOSEN neurons train. Everything else is frozen
and the whole network runs in eval mode (BatchNorm running statistics fixed), so that the table of an unchosen neuron cannot change:
the per-layer quantiser scales, the output scale/bias, the input quantiser and all parameters of unchosen neurons stay as in January.
After export the set of LUT cells whose INIT differs from the January patch file is asserted to lie inside the chosen neurons' cells.
Recipe of drift/cesnet/train.py (AdamW lr 1e-3 betas (0.5, 0.999), cosine warm restarts per batch with T_0 = epochs/10, batch 1024,
checkpoint = best validation accuracy), fixed budget --epochs. Accuracy = balanced accuracy of the integer golden model on the target test split.
Writes <out>/patches/<name>.patch.txt (patch file for the L template, cell order of the template) and <out>/rows.csv.
Strategies (neurons added in this order, nested sets): random (RandomState(--order-seed) order), layer (output layer first, then backwards, random inside a layer),
importance (L2 norm of the December training-loss gradient w.r.t. the neuron's parameters at the January model, largest first),
frame (needs maps/L.npz: greedy, importance divided by the number of frames the neuron adds to the set of frames already touched)."""
import argparse, csv, json, os, sys, time, numpy as np, torch, torch.nn.functional as Fn
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H + "/../cesnet"); sys.path.insert(0, H + "/../../bitpatch")
import train as T                      # CFG, qnn, IR (ir.py), golden, predict
from evaluate import bal
import mkarch
IR, qnn = T.IR, T.qnn
FRACS = [0, 0.01, 0.02, 0.05, 0.10, 0.20, 0.35, 0.50, 0.75, 1.0]
NB = 1000


def build(work, day, dev):
    c = T.CFG["poly_L"]; wiring = T.ftrain.tablenet_wiring(c["hidden"], c["fan"], c["wiring_seed"], 16, 5)
    net = qnn.LUTNet("poly", c["hidden"], c["bits_in"], c["bits_hid"], c["bits_out"], c["fan"], deg=c["deg"], wiring=wiring, nfeat=16, nout=5).to(dev)
    net.load_state_dict(torch.load(f"{work}/models/Lcompat_poly_L_{day}.pt", map_location=dev, weights_only=True)); net.eval()
    return net


def ir_from_npz(path):
    z = np.load(path)
    return dict(nin=int(z["nin"]), popcount=None, layers=[dict(src=z[f"src{l}"], tab=z[f"tab{l}"].astype(np.int64), nb=int(z["nb"][l])) for l in range(len(z["nb"]))])


def kept_of(ir_):
    """original neuron index of every neuron kept by IR.prune, per layer (tables replaced by their index)"""
    t = dict(ir_); t["layers"] = []
    for L in ir_["layers"]:
        tab = np.zeros_like(L["tab"]); tab[:, 0] = np.arange(L["tab"].shape[0]); t["layers"].append(dict(src=L["src"], tab=tab, nb=L["nb"]))
    return [L["tab"][:, 0].copy() for L in IR.prune(t)["layers"]]


def patch_dict(ir_):
    """cell name -> INIT, in patch-file order (pruned IR)"""
    return {l.split()[0]: int(l.split("'h")[1], 16) for l in IR.patch_lines(IR.prune(ir_)).splitlines()}


def write_patch(path, d):
    open(path, "w").write("".join(f"{k} 64'h{v:016X}\n" for k, v in d.items()))


def cell_neuron(name, kept):
    p = name.split("_"); l, i = int(p[1]), int(p[2]); return l, int(kept[l][i])


def scores(net, Xtr, ytr):
    """importance of every neuron: L2 norm of the gradient of the mean training loss w.r.t. its W row, b, BN weight, BN bias (January model)"""
    for p in net.parameters(): p.requires_grad = False
    ps = []
    for L in net.layers:
        bn = L.quant.pre[0]; ps.append((L.core.W, L.core.b, bn.weight, bn.bias))
        for p in ps[-1]: p.requires_grad = True; p.grad = None
    n = len(ytr)
    for s in range(0, n, 4096):
        (Fn.cross_entropy(net(Xtr[s:s + 4096]), ytr[s:s + 4096]) * (len(ytr[s:s + 4096]) / n)).backward()
    return [torch.sqrt(sum((p.grad ** 2).reshape(p.shape[0], -1).sum(1) for p in q)).cpu().numpy() for q in ps]


def neuron_frames(mp, kept, patch_names):
    """frames touched by the LUT cells of every kept neuron: {(l, orig i): set of map frame indices} (all 64 INIT bits of every cell)"""
    out = {}
    for name in patch_names:
        l, i = cell_neuron(name, kept); ci = mp.cellidx[name]
        fr = out.setdefault((l, i), set())
        for fi in np.unique(np.concatenate([mp.fi_of[ci * 64:ci * 64 + 64], mp.fi2_of[ci * 64:ci * 64 + 64]])):
            if fi >= 0: fr.add(int(fi))
    return out


def orders(live, imp, nfr, oseed=0):
    rs = np.random.RandomState(oseed); ro = [live[j] for j in rs.permutation(len(live))]
    rl = np.random.RandomState(oseed + 100); lay = []
    for l in range(3, -1, -1):
        c = [x for x in live if x[0] == l]; lay += [c[j] for j in rl.permutation(len(c))]
    byimp = sorted(live, key=lambda x: -imp[x[0]][x[1]])
    out = dict(random=ro, layer=lay, importance=byimp)
    if nfr is not None:
        left = list(byimp); seen = set(); fa = []
        while left:
            best = max(left, key=lambda x: imp[x[0]][x[1]] / (1 + len(nfr[x] - seen)))
            left.remove(best); fa.append(best); seen |= nfr[best]
        out["frame"] = fa
    return out


def finetune(net, chosen, Xtr, ytr, Xva, yva, epochs, seed, unrestricted=False):
    """chosen: set of (layer, neuron). Returns best state dict, best epoch, seconds."""
    dev = Xtr.device; ps = []
    if not unrestricted:
        for p in net.parameters(): p.requires_grad = False
        for l, L in enumerate(net.layers):
            m = torch.tensor([(l, i) in chosen for i in range(L.src.shape[0])], device=dev, dtype=torch.float32)
            bn = L.quant.pre[0]
            for p, mm in ((L.core.W, m[:, None]), (L.core.b, m), (bn.weight, m), (bn.bias, m)):
                p.requires_grad = True; p.register_hook(lambda g, mm=mm: g * mm); ps.append(p)    # frozen rows get exactly zero gradient: AdamW leaves them unchanged (wd 0)
    else:
        ps = list(net.parameters())
    opt = torch.optim.AdamW(ps, lr=1e-3, betas=(0.5, 0.999), weight_decay=0.0)
    bs = 1024; steps = (len(ytr) + bs - 1) // bs; T0 = max(1, epochs // 10)
    sched = torch.optim.lr_scheduler.CosineAnnealingWarmRestarts(opt, T_0=steps * T0, T_mult=1)
    gen = torch.Generator(device=dev); gen.manual_seed(seed); best = (-1.0, None, -1); t0 = time.time()
    for ep in range(epochs):
        net.train() if unrestricted else net.eval()
        perm = torch.randperm(len(ytr), device=dev, generator=gen)
        for s in range(0, len(ytr), bs):
            idx = perm[s:s + bs]; loss = Fn.cross_entropy(net(Xtr[idx]), ytr[idx])
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step(); sched.step()
        net.eval(); va = float((T.predict(net, Xva) == yva).float().mean())
        if va > best[0]: best = (va, {k: v.clone() for k, v in net.state_dict().items()}, ep)
    return best[1], best[2], time.time() - t0, best[0]


def boot(c, y, rng):
    ks = np.unique(y); d = np.mean([rng.binomial((y == k).sum(), c[y == k].mean(), NB) / (y == k).sum() for k in ks], 0)
    return float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))


def score_model(net, X, y, sp):
    """net (float64 after this call): integer golden model on the test split -> (balanced acc, acc, ci lo, ci hi, val acc, IR)"""
    net.double(); ir_ = net.to_ir(); dev = next(net.parameters()).device
    pv = T.golden(net, ir_, X[sp == 1], 3, dev); pt = T.golden(net, ir_, X[sp == 2], 3, dev); yt = y[sp == 2]
    c = (pt == yt); lo, hi = boot(c, yt, np.random.RandomState(0))
    return bal(c, yt), float(c.mean()), lo, hi, float((pv == y[sp == 1]).mean()), ir_


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="~/cesnet_work/tls"); ap.add_argument("--out", default=None); ap.add_argument("--base", default="20220111"); ap.add_argument("--target", default="20221206")
    ap.add_argument("--order-seed", type=int, default=0, help="seed of the random and layer-wise orders"); ap.add_argument("--epochs", type=int, default=30); ap.add_argument("--seed", type=int, default=1697); ap.add_argument("--device", default="cuda")
    ap.add_argument("--strategies", default="random,layer,importance,frame"); ap.add_argument("--fracs", default=",".join(map(str, FRACS)))
    ap.add_argument("--map", default=H + "/../../bitpatch/maps/L.npz"); ap.add_argument("--template-cells", default=None, help="patch_Brand.txt of the L template (cell order check)")
    ap.add_argument("--only", default=None, help="comma list of run names to (re)do"); a = ap.parse_args()
    W = os.path.expanduser(a.work); O = os.path.expanduser(a.out or W + "/partial"); dev = a.device; os.makedirs(O + "/patches", exist_ok=True)
    D = np.load(f"{W}/Lcompat_{a.target}.npz"); X, y, sp = D["X"], D["y"], D["split"]
    g = lambda v, t=torch.float32: torch.as_tensor(v).to(dev, t)
    Xtr, ytr, Xva, yva = g(X[sp == 0]), g(y[sp == 0], torch.long), g(X[sp == 1]), g(y[sp == 1], torch.long)
    jan_ir = ir_from_npz(f"{W}/models/Lcompat_poly_L_{a.base}.npz"); kept = kept_of(jan_ir); jan = patch_dict(jan_ir)
    assert mkarch.src_sha(IR.prune(jan_ir)["layers"]) == json.load(open(H + "/../../bitpatch/L/arch.json"))["src_sha256"], "wiring differs from arch.json"
    if a.template_cells:
        assert list(jan) == [l.split()[0] for l in open(a.template_cells)], "cell order differs from the template"
    live = [(l, int(i)) for l in range(4) for i in kept[l]]; NL = len(live); print("live neurons", NL, "cells", len(jan), flush=True)
    net0 = build(W, a.base, dev)                                              # January model: check it reproduces the stored tables
    net0.double(); assert patch_dict(net0.to_ir()) == jan, "re-exported January tables differ from the stored model"; net0.float()
    imp = scores(build(W, a.base, dev), Xtr, ytr)
    nfr = None
    if os.path.exists(a.map):
        sys.path.insert(0, H + "/../../bitpatch"); import bitpatch; nfr = neuron_frames(bitpatch.Map(a.map), kept, list(jan))
    np.savez(O + "/importance.npz", **{f"l{l}": imp[l] for l in range(4)})
    od = orders(live, imp, nfr, a.order_seed); fr = [float(f) for f in a.fracs.split(",")]
    runs = [("none", 0.0)] + [(s, f) for s in a.strategies.split(",") for f in fr if f > 0 and s in od] + [("unrestricted", 1.0)]
    rowf = O + "/rows.csv"; rows = list(csv.DictReader(open(rowf))) if os.path.exists(rowf) else []
    done = {r["name"] for r in rows}; fields = ["name", "strategy", "fraction", "neurons", "cells_changed", "bal_acc", "bal_acc_lo", "bal_acc_hi", "acc", "val_acc", "best_epoch", "train_s", "cells_in_chosen"]
    for strat, f in runs:
        k = NL if strat == "unrestricted" else int(round(f * NL)); name = f"{strat}_{f:.2f}"
        if name in done and (a.only is None or name not in a.only.split(",")): continue
        chosen = set(od[strat][:k]) if strat in od else set()
        net = build(W, a.base, dev); be, bs_, secs, bv = 0, None, 0.0, 0.0
        if strat == "unrestricted" or chosen:
            st, be, secs, bv = finetune(net, chosen, Xtr, ytr, Xva, yva, a.epochs, a.seed, unrestricted=(strat == "unrestricted")); net.load_state_dict(st)
        ba, ac, lo, hi, va, ir_ = score_model(net, X, y, sp); new = patch_dict(ir_)
        assert list(new) == list(jan)
        ch = [c for c in new if new[c] != jan[c]]
        if strat != "unrestricted": assert all(cell_neuron(c, kept) in chosen for c in ch), "a cell outside the chosen neurons changed"
        inchosen = sum(1 for c in jan if cell_neuron(c, kept) in chosen)
        write_patch(f"{O}/patches/{name}.patch.txt", new)
        rows = [r for r in rows if r["name"] != name]
        rows.append(dict(name=name, strategy=strat, fraction=f, neurons=k, cells_changed=len(ch), bal_acc=ba, bal_acc_lo=lo, bal_acc_hi=hi, acc=ac, val_acc=va, best_epoch=be, train_s=round(secs, 1), cells_in_chosen=inchosen))
        w = csv.DictWriter(open(rowf, "w", newline=""), fields); w.writeheader(); w.writerows(rows)
        print(f"{name}: neurons {k} cells changed {len(ch)}/{inchosen} bal acc {ba:.4f} [{lo:.4f},{hi:.4f}] val {va:.4f} best ep {be} ({secs:.0f}s)", flush=True)
    write_patch(f"{O}/patches/january.patch.txt", jan)
    # from-scratch target model (reference)
    tr = ir_from_npz(f"{W}/models/Lcompat_poly_L_{a.target}.npz"); write_patch(f"{O}/patches/scratch.patch.txt", patch_dict(tr))
    net = build(W, a.target, dev); ba, ac, lo, hi, va, _ = score_model(net, X, y, sp); d = patch_dict(tr)
    rows = [r for r in rows if r["name"] != "scratch"]
    rows.append(dict(name="scratch", strategy="scratch", fraction=1.0, neurons=NL, cells_changed=sum(d[c] != jan[c] for c in d), bal_acc=ba, bal_acc_lo=lo, bal_acc_hi=hi, acc=ac, val_acc=va, best_epoch=-1, train_s=0, cells_in_chosen=len(jan)))
    w = csv.DictWriter(open(rowf, "w", newline=""), fields); w.writeheader(); w.writerows(rows)
    print("scratch", ba, lo, hi)


if __name__ == "__main__":
    main()
