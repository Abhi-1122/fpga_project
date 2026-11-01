"""B4: the R1 LUT network (frozen connectivity + quantisers, per-edge 64-entry tables, 6-bit hidden activations), written so that
M independent models (seeds) train in one batched module. Only table contents / biases ever change after the connectivity is drawn,
so every update maps to a template INIT patch. Same architecture as drift/pilot_trades/walk.py: F=17 inputs, 48 hidden units of fan-in 6,
3 outputs of fan-in 6, 64-node tables (6-bit), table smoothness penalty LAM=100 (value inherited from R1, not retuned)."""
import torch, torch.nn.functional as Fn
F, H1, FI, NB, LAM = 17, 48, 6, 64, 100.0

class Net(torch.nn.Module):
    def __init__(s, seeds, dev):
        super().__init__(); s.seeds, s.M, s.dev = list(seeds), len(seeds), dev
        g = [torch.Generator().manual_seed(int(x)) for x in s.seeds]
        pick = lambda gg, n, m: torch.stack([torch.randperm(m, generator=gg)[:FI] for _ in range(n)])
        s.register_buffer("in1", torch.stack([pick(gg, H1, F) for gg in g]))     # [M,H1,FI] frozen connectivity
        s.register_buffer("in2", torch.stack([pick(gg, 3, H1) for gg in g]))     # [M,3,FI]
        M = s.M; s.T1 = torch.nn.Parameter(torch.zeros(M, H1, FI, NB)); s.b1 = torch.nn.Parameter(torch.zeros(M, H1))
        s.T2 = torch.nn.Parameter(torch.zeros(M, 3, FI, NB)); s.b2 = torch.nn.Parameter(torch.zeros(M, 3))
        s.register_buffer("am", torch.arange(M)[:, None, None, None]); s.register_buffer("hi", torch.arange(H1)[None, None, :, None])
        s.register_buffer("ki", torch.arange(FI)[None, None, None, :]); s.register_buffer("oi", torch.arange(3)[None, None, :, None])
        s.to(dev); s.reinit()
    @torch.no_grad()
    def reinit(s):
        """random tables (seed-dependent, independent of connectivity draw), zero biases"""
        for m, sd in enumerate(s.seeds):
            g = torch.Generator().manual_seed(10_000 + int(sd))
            s.T1[m] = 0.1 * torch.randn(H1, FI, NB, generator=g).to(s.T1.device); s.T2[m] = 0.1 * torch.randn(3, FI, NB, generator=g).to(s.T1.device)
        s.b1.zero_(); s.b2.zero_()
    def forward(s, c):                                     # c: [M,B,F] long codes 0..63 -> logits [M,B,3]
        M, B, _ = c.shape; mi = s.am; bi = torch.arange(B, device=c.device)[None, :, None, None]
        cc = c[mi, bi, s.in1[:, None, :, :]]                                   # [M,B,H1,FI]
        a = s.T1[mi, s.hi, s.ki, cc].sum(3) + s.b1[:, None]                    # table lookups + sum  [M,B,H1]
        step = 8 / (NB - 1); ac = a.clamp(-4, 4)
        aq = ac + ((ac / step).round() * step - ac).detach()                   # 6-bit hidden activation (straight-through)
        u = ((aq + 4) / step).clamp(0, NB - 1); i0 = u.detach().floor().clamp(0, NB - 2).long(); fr = u - i0
        ix = s.in2[:, None, :, :].expand(M, B, 3, FI)
        i0, fr = i0.gather(2, ix.reshape(M, B, -1)).view(M, B, 3, FI), fr.gather(2, ix.reshape(M, B, -1)).view(M, B, 3, FI)
        # fr == 0 on grid points, so inference is an exact table lookup at the quantised hidden value
        return (s.T2[mi, s.oi, s.ki, i0] * (1 - fr) + s.T2[mi, s.oi, s.ki, i0 + 1] * fr).sum(3) + s.b2[:, None]
    def smooth(s):
        return sum(((T[..., 2:] - 2 * T[..., 1:-1] + T[..., :-2]) ** 2).mean((1, 2, 3)) for T in (s.T1, s.T2))   # [M]

def tables(m):
    return [p.detach().clone() for p in (m.T1, m.b1, m.T2, m.b2)]

def draw(win, M, n, dev):
    """n uniform indices (with replacement) for each of M models from win = (lo,hi) or a 1-D LongTensor pool"""
    if isinstance(win, tuple): lo, hi = win; return lo + (torch.rand(M, n, device=dev) * (hi - lo)).long().clamp(max=hi - lo - 1)
    return win[(torch.rand(M, n, device=dev) * len(win)).long().clamp(max=len(win) - 1)]

@torch.no_grad()
def predict(m, C, lo, hi, chunk=60000):
    """logits [M,hi-lo,3] for samples lo..hi-1"""
    out = []
    for a in range(lo, hi, chunk):
        c = C[a:min(a + chunk, hi)].long()[None].expand(m.M, -1, -1); out.append(m(c))
    return torch.cat(out, 1) if out else torch.zeros(m.M, 0, 3, device=C.device)

@torch.no_grad()
def val_ce(m, C, Y, lo, hi):
    lg = predict(m, C, lo, hi); return Fn.cross_entropy(lg.reshape(-1, 3), Y[lo:hi].repeat(m.M).long(), reduction="none").view(m.M, -1).mean(1)

def fit_initial(m, S, C, Y, tr, va, lr=2e-3, ev=500, pat=8, maxsteps=40000):
    """initial training (Stepper S) with per-model early stopping on the validation range; restores each model's best tables."""
    best = torch.full((m.M,), 1e9, device=C.device); bst = tables(m); since = 0; bstep = [0] * m.M; done = 0
    while done < maxsteps and since < pat:
        S.run(ev, lr, tr); done += ev; v = val_ce(m, C, Y, *va); imp = v < best; since = 0 if imp.any() else since + 1
        with torch.no_grad():
            for p, q in zip((m.T1, m.b1, m.T2, m.b2), bst): q[imp] = p.detach()[imp]
        best = torch.where(imp, v, best); bstep = [done if bool(i) else b for i, b in zip(imp, bstep)]
    with torch.no_grad():
        for p, q in zip((m.T1, m.b1, m.T2, m.b2), bst): p.copy_(q)
    return best, bstep, done

class Stepper:
    """CUDA-graphed AdamW step for a model (python launch overhead dominates otherwise). One instance per (model, batch size).
    run(): fresh optimiser state (zeroed in place), then `steps` replays, each on a batch of bs samples drawn with replacement from the window
    (share rho from the replay range). Returns mean CE of the last min(steps,4) steps, [M] (no host sync).
    On CPU (selftest) it falls back to the plain eager path."""
    def __init__(s, m, C, Y, bs, wd=1e-3):
        s.m, s.C, s.Y, s.bs, s.M, s.dev = m, C, Y, bs, m.M, C.device; s.graph = None
        cu = s.dev.type == "cuda"; s.lr = torch.tensor(1e-3, device=s.dev) if cu else 1e-3
        s.opt = torch.optim.AdamW(m.parameters(), lr=s.lr, weight_decay=wd, capturable=cu, foreach=True)
        s.xi = torch.zeros(s.M, bs, dtype=torch.long, device=s.dev); s.yi = torch.zeros_like(s.xi); s.ce = torch.zeros(s.M, device=s.dev)
        s.use_graph = s.dev.type == "cuda"
    def _step(s):
        lg = s.m(s.C[s.xi].long()); y = s.Y[s.yi].long()
        ce = Fn.cross_entropy(lg.reshape(-1, 3), y.reshape(-1), reduction="none").view(s.M, s.bs).mean(1)
        loss = (ce + LAM * s.m.smooth()).sum(); s.opt.zero_grad(set_to_none=True); loss.backward(); s.opt.step(); s.ce = ce.detach()
        return ce.detach()
    def _reset(s):
        for st in s.opt.state.values():
            for v in st.values(): v.zero_()
    def run(s, steps, lr, win, rep=None, rho=0.0, shuffle_labels=False):
        dev, M, bs = s.dev, s.M, s.bs
        if steps == 0: return torch.zeros(M, device=dev)
        nr = int(round(rho * bs)) if rep is not None else 0
        idx = draw(win, M, bs * steps, dev).view(M, steps, bs).transpose(0, 1).contiguous()
        if nr: idx[:, :, :nr] = draw(rep, M, nr * steps, dev).view(M, steps, nr).transpose(0, 1)
        yidx = draw(win, M, bs * steps, dev).view(M, steps, bs).transpose(0, 1).contiguous() if shuffle_labels else idx
        if s.use_graph or s.dev.type == 'cuda': s.lr.fill_(lr)
        else: s.opt.param_groups[0]['lr'] = lr
        if s.use_graph and s.graph is None:                                # warm up eagerly, then capture
            snap = [p.detach().clone() for p in s.m.parameters()]
            s.xi.copy_(idx[0]); s.yi.copy_(yidx[0]); st = torch.cuda.Stream(); st.wait_stream(torch.cuda.current_stream())
            with torch.cuda.stream(st):
                for _ in range(3): s._step()
            torch.cuda.current_stream().wait_stream(st); s.graph = torch.cuda.CUDAGraph()
            with torch.cuda.graph(s.graph): s._ce = s._step()
            with torch.no_grad():
                for p, q in zip(s.m.parameters(), snap): p.copy_(q)         # undo the warm-up / capture-time updates
        if s.opt.state: s._reset()
        ly = torch.zeros(M, device=dev)
        for t in range(steps):
            s.xi.copy_(idx[t]); s.yi.copy_(yidx[t])
            if s.use_graph: s.graph.replay(); c = s._ce
            else: c = s._step()
            if t >= steps - 4: ly += c / min(steps, 4)
        return ly
