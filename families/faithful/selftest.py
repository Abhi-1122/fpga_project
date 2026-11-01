#!/usr/bin/env python3
"""selftest.py: (1) PolyLUT fast (lattice-table) path == literal port: forward and all parameter/input gradients, train and eval mode;
(2) IR golden == float model on random inputs for a poly and a neura net; (3) DWN EFD port == brute-force finite-difference formula."""
import sys, os, numpy as np, torch
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../simplified"))
import qnn, ir as IR
dev = "cuda"
torch.manual_seed(0)
for name, kw in (("poly", dict(kind="poly", hidden=[16, 8], bits_in=3, bits_hid=3, bits_out=3, fan=4, deg=6)),
                 ("neura", dict(kind="neura", hidden=[16], bits_in=4, bits_hid=4, bits_out=4, fan=3, N=8))):
    net = qnn.LUTNet(**kw).double().to(dev); x = torch.randn(512, 16, dtype=torch.double, device=dev) * 1.5
    # (1) fast vs literal
    if name == "poly":
        for mode in ("train", "eval"):
            getattr(net, mode)()
            res = {}
            for fast in (False, True):
                net.zero_grad(); xx = x.clone().requires_grad_(True)
                out = net(xx, fast=fast); (out * torch.linspace(-1, 1, out.numel(), device=dev).view_as(out)).sum().backward()
                res[fast] = (out.detach(), {k: p.grad.clone() for k, p in net.named_parameters() if p.grad is not None}, xx.grad.clone())
            d_out = (res[True][0] - res[False][0]).abs().max().item()
            gmax = max(v.abs().max().item() for v in res[False][1].values())   # bias grads before BN are ~0, so normalise by the largest gradient
            d_g = max((res[True][1][k] - res[False][1][k]).abs().max().item() for k in res[False][1]) / gmax
            d_x = (res[True][2] - res[False][2]).abs().max().item() / res[False][2].abs().max().item()
            print(f"{name} {mode}: fast-vs-literal max|dout| {d_out:.2e}, max rel param-grad diff {d_g:.2e}, input-grad {d_x:.2e}")
            assert d_out < 1e-8 and d_g < 1e-8 and d_x < 1e-8, (d_out, d_g, d_x)
    # (2) IR golden == float model (eval, double); several training steps first so BN stats / scales move
    net.train()
    opt = torch.optim.Adam(net.parameters(), 1e-2)
    for _ in range(30):
        loss = net(x[torch.randint(0, 512, (128,))]).square().mean(); opt.zero_grad(); loss.backward(); opt.step()
    net.eval(); m = net.to_ir()
    xt = torch.randn(4000, 16, dtype=torch.double, device=dev) * 1.5
    with torch.no_grad(): pf = net(xt, fast=False).argmax(1).cpu().numpy()
    bits = IR.bits_of(net.input_codes(xt), net.bits_in)
    pg = IR.predict(m, bits)
    print(f"{name}: float-vs-golden agreement {(pf == pg).mean():.5f}, layer sizes {[l['tab'].shape for l in m['layers']]}")
    assert (pf == pg).all()
print("selftest part 1-2 OK")

# (3) DWN EFD / learnable mapping vs brute-force definition (efd_cuda_kernel.cu:72-96, mapping.py:12-23)
import dwn
torch.manual_seed(1)
Bn, Nin, N, n = 7, 20, 5, 4
x = (torch.rand(Bn, Nin, device=dev) > 0.5).float().requires_grad_(True)
mapping = torch.randint(0, Nin, (N, n), device=dev); luts = (torch.rand(N, 2 ** n, device=dev) * 2 - 1).requires_grad_(True)
alpha, beta = 0.5 * 0.75 ** (n - 1), 0.25 / 0.75
out = dwn.EFD.apply(x, mapping, luts, alpha, beta); g = torch.randn_like(out); out.backward(g)
gx, gl = torch.zeros(Bn, Nin, device=dev), torch.zeros(N, 2 ** n, device=dev)
for i in range(Bn):
    for j in range(N):
        addr = sum(int(x[i, mapping[j, l]] > 0) << l for l in range(n))
        assert out[i, j] == luts[j, addr]
        gl[j, addr] += g[i, j]
        for l in range(n):
            w = 0.0
            for a2 in range(2 ** n):
                dist = bin((addr & ~(1 << l)) ^ (a2 & ~(1 << l))).count("1")
                fd = luts[j, a2].item() * alpha * beta ** dist
                w += fd if (a2 >> l) & 1 else -fd
            gx[i, mapping[j, l]] += w * g[i, j].item()
assert torch.allclose(gx, x.grad, atol=1e-5) and torch.allclose(gl, luts.grad, atol=1e-5)
print("DWN EFD torch port == brute-force kernel semantics")
