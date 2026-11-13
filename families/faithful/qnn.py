"""Pure-torch ports of the official PolyLUT and NeuraLUT JSC models (no brevitas, no pyverilator).

Sources (read-only clones, see REPORT.md section 2):
  PL  = MartaAndronic/PolyLUT   @22fdfb8  (datasets/jet_substructure/models.py, src/polylut/nn.py)
  NL  = MartaAndronic/NeuraLUT  @v1.0.0   (datasets/jet_substructure/models.py, src/neuralut/nn.py)
  BR  = Xilinx/brevitas         @67be9b5  (the commit both READMEs pin; only read, never run)
Every block names the source lines it was ported from.

Fast PolyLUT path (not in the official code): the inputs of a neuron lie on a lattice (F quantised inputs of beta bits), so the polynomial is
evaluated once on all 2^(F*beta) lattice points and each sample gathers from that table; the backward pass returns the analytic derivative of
the polynomial at the lattice point. Forward and gradients equal the literal port (checked in selftest.py)."""
import itertools, numpy as np, torch, torch.nn as nn

# ------------------------------------------------------------------ quantiser (BR)
def round_ste(x): return x + (torch.round(x) - x).detach()                      # BR core/function_wrapper.py:55-61 (RoundSte)


class BiasScale(nn.Module):
    """PL nn.py:517-553 ScalarScaleBias/ScalarBiasScale: y = (x + bias) * weight (weight only if scale=True)"""
    def __init__(self, scale=True, bias_init=0.0):
        super().__init__()
        self.weight = nn.Parameter(torch.ones(1)) if scale else None
        self.bias = nn.Parameter(torch.full((1,), float(bias_init)))
    def forward(self, x):
        x = x + self.bias
        return x * self.weight if self.weight is not None else x


class Quant(nn.Module):
    """QuantHardTanh (signed) / QuantReLU (unsigned) with quant_type INT, scaling PARAMETER, LOG_FP, const bit width, narrow_range False.
    BR nn/quant_activation.py (defaults :234-257), core/scaling.py:67-108 (scale = 2**learned_value, init log2(max_val)),
    core/scaling.py:254-276 (int_scale: signed 2^(b-1), unsigned 2^b-1), core/quant.py:425-541 (RescalingIntQuant),
    core/quant.py:655-690 (IntQuant: clamp then round_ste on x/scale*int_scale, then /int_scale*scale), function/ops.py:118-170 (min/max int)."""
    def __init__(self, bits, signed, max_val, pre=(), post=()):
        super().__init__()
        self.bits, self.signed = bits, signed
        self.learned_value = nn.Parameter(torch.log2(torch.full((1,), float(max_val))))
        self.int_scale = float(2 ** (bits - 1) if signed else 2 ** bits - 1)
        self.lo, self.hi = (-(2 ** (bits - 1)), 2 ** (bits - 1) - 1) if signed else (0, 2 ** bits - 1)
        self.off = 2 ** (bits - 1) if signed else 0                 # code = int + off   (PL quant.py:69-79 get_bin_str)
        self.pre, self.post = nn.ModuleList(pre), nn.ModuleList(post)
    def scale(self): return 2.0 ** self.learned_value
    def unit(self): return self.scale() / self.int_scale          # value of one integer step (RescalingIntQuant output_scale)
    def forward(self, x, ints=False):
        for m in self.pre: x = m(x)
        s = self.scale()
        yi = round_ste(torch.clamp(x / s * self.int_scale, self.lo, self.hi))
        y = yi / self.int_scale * s
        for m in self.post: y = m(y)                                # PL quant.py:163-166 apply_post_transforms
        return (y, yi.detach()) if ints else y


# ------------------------------------------------------------------ PolyLUT neuron function
def poly_terms(F, deg):      # PL nn.py:451-459 InputTerms
    return list(itertools.chain(*[list(itertools.combinations_with_replacement(range(F), d + 1)) for d in range(deg)]))


def poly_mask(F, terms):     # PL nn.py:462-468 PolyMask (exponent matrix [T,F])
    m = torch.zeros(len(terms), F)
    for t, ks in enumerate(terms):
        for k in ks: m[t, k] += 1
    return m


class GatherFn(torch.autograd.Function):
    """out[b,n] = Tab[n, a[b,n]]; d out / d xs[b,n,f] = DT[n, a[b,n], f]  (analytic polynomial derivative at the lattice point)"""
    @staticmethod
    def forward(ctx, Tab, DT, a, xs):
        ctx.save_for_backward(DT, a); ctx.K = Tab.shape
        return Tab.gather(1, a.T).T
    @staticmethod
    def backward(ctx, g):
        DT, a = ctx.saved_tensors
        gTab = torch.zeros(ctx.K, device=g.device, dtype=g.dtype).scatter_add_(1, a.T, g.T)
        gxs = g.unsqueeze(-1) * DT[torch.arange(a.shape[1], device=g.device)[None, :], a]
        return gTab, None, None, gxs


class PolyCore(nn.Module):
    """SparseLinear over monomials: PL nn.py:125-143 (weight [n,T] ~ U(-1/sqrt(T),1/sqrt(T)); bias = nn.Linear default U(+-1/sqrt(in_features)))"""
    def __init__(self, n_prev, n, F, deg, bits_in, signed_in):
        super().__init__()
        terms = poly_terms(F, deg); T = len(terms)
        self.register_buffer("mask", poly_mask(F, terms))
        self.W = nn.Parameter(torch.empty(n, T).uniform_(-1 / np.sqrt(T), 1 / np.sqrt(T)))
        self.b = nn.Parameter(torch.empty(n).uniform_(-1 / np.sqrt(n_prev), 1 / np.sqrt(n_prev)))
        self.F, self.bi = F, bits_in
        K = 1 << (F * bits_in); a = torch.arange(K)
        off = 2 ** (bits_in - 1) if signed_in else 0
        iv = torch.stack([((a >> (bits_in * f)) & ((1 << bits_in) - 1)) - off for f in range(F)], 1).double()      # [K,F] integer values
        e = self.mask.double()                                                                                       # [T,F]
        M = torch.pow(iv[:, None, :], e[None]).prod(-1)                                                              # [K,T] monomials of the integers
        D = torch.stack([e[None, :, f] * torch.pow(iv[:, None, :], (e - torch.eye(F, dtype=torch.float64)[f]).clamp(min=0)[None]).prod(-1)
                         for f in range(F)], 1)                                                                      # [K,F,T] d monomial / d x_f
        self.register_buffer("Mint", M.float(), persistent=False); self.register_buffer("Dint", D.float(), persistent=False)
        self.register_buffer("deg", e.sum(1).float(), persistent=False)
    def literal(self, xs):                  # PL nn.py:349-350 ; xs [...,n,F] values
        mono = xs.unsqueeze(-2).pow(self.mask).prod(-1)
        return (mono * self.W).sum(-1) + self.b
    def fast(self, xs, iv, src_off, unit, shifts):
        a = ((iv + src_off).long() << shifts).sum(-1)
        unit = unit.detach()
        Tab = (self.W * unit ** self.deg) @ self.Mint.T + self.b[:, None]                      # [n,K]
        with torch.no_grad():
            DT = torch.einsum("nt,kft->nkf", self.W * unit ** (self.deg - 1), self.Dint)       # [n,K,F]
        return GatherFn.apply(Tab, DT, a, xs)


class NeuraCore(nn.Module):
    """NL nn.py:141-175 (layers), :348-374 forward; sub-network per neuron: F -> N -> N -> N -> 1 with skips res0 (F->N, added before the 2nd ReLU)
    and res1 (N->1, added at the output). Every nn.Linear: U(+-1/sqrt(in_features)) for weight and bias."""
    def __init__(self, n_prev, n, F, N):
        super().__init__()
        u = lambda *s, i: nn.Parameter(torch.empty(*s).uniform_(-1 / np.sqrt(i), 1 / np.sqrt(i)))
        self.W1, self.b1, self.R0, self.rb0 = u(n, N, F, i=F), u(n, N, i=F), u(n, N, F, i=F), u(n, N, i=F)
        self.W2, self.b2, self.R1, self.rb1 = u(n, N, N, i=N), u(n, N, i=N), u(n, N, i=N), u(n, i=N)
        self.W3, self.b3, self.W4, self.b4 = u(n, N, N, i=N), u(n, N, i=N), u(n, N, i=N), u(n, i=N)
    def literal(self, xs):
        r = torch.relu
        h = r(torch.einsum("...nf,nhf->...nh", xs, self.W1) + self.b1)
        r0 = torch.einsum("...nf,nhf->...nh", xs, self.R0) + self.rb0
        h2 = r(torch.einsum("...nh,ngh->...ng", h, self.W2) + self.b2 + r0)
        r1 = torch.einsum("...nh,nh->...n", h2, self.R1) + self.rb1
        h3 = r(torch.einsum("...nh,ngh->...ng", h2, self.W3) + self.b3)
        return torch.einsum("...nh,nh->...n", h3, self.W4) + self.b4 + r1


# ------------------------------------------------------------------ network
class Layer(nn.Module):
    def __init__(self, core, src, in_q, quant):
        super().__init__()
        self.core, self.in_q, self.quant = core, [in_q], quant      # in_q kept in a list: it is owned (registered) by the previous layer
        self.register_buffer("src", torch.as_tensor(src, dtype=torch.long))
        self.F = self.src.shape[1]
        self.register_buffer("shifts", torch.arange(self.F) * in_q.bits, persistent=False)
    def forward(self, v, iv, fast):
        xs = v[:, self.src]
        if fast and isinstance(self.core, PolyCore):
            q = self.in_q[0]
            y = self.core.fast(xs, iv[:, self.src], q.off, q.unit(), self.shifts)
        else:
            y = self.core.literal(xs)
        return self.quant(y, ints=True)
    @torch.no_grad()
    def truth(self):
        """integer table [n, 2^(F*bi)] of codes (int + off): literal path on every lattice point (PL nn.py:367-448 calculate_truth_tables)"""
        q = self.in_q[0]; bi, F = q.bits, self.F; K = 1 << (F * bi); n = self.src.shape[0]
        a = torch.arange(K, device=self.src.device)
        ints = torch.stack([((a >> (bi * f)) & ((1 << bi) - 1)) - q.off for f in range(F)], 1)
        dt = self.core.W.dtype if isinstance(self.core, PolyCore) else self.core.W1.dtype
        vals = ints.to(dt) * q.unit().to(dt)                                           # state space = scale/int_scale * int
        out = []
        for s in range(0, K, 512):
            x = vals[s:s + 512, None, :].expand(-1, n, -1)
            _, yi = self.quant(self.core.literal(x), ints=True)
            out.append(yi.long() + self.quant.off)
        return torch.cat(out).T.contiguous().cpu().numpy()


class LUTNet(nn.Module):
    """kind 'poly' or 'neura'. hidden: neurons per hidden layer; the output layer has nout (default 5) neurons.
    Layer widths/bitwidths as PL models.py:46-143 / NL models.py:46-148: layer 1 input quantiser = BN(nfeat, default 16), bias -0.25, QuantHardTanh(bits_in, max 1.0);
    hidden outputs BN + QuantReLU(bits_hid, max 1.61); last: BN + QuantHardTanh(bits_out, max 1.33) + ScalarBiasScale(bias 0.33)."""
    def __init__(self, kind, hidden, bits_in, bits_hid, bits_out, fan, deg=None, N=None, wiring=None, fast=True, nfeat=16, nout=5):
        super().__init__()
        self.fast, self.bits_in, self.nfeat = fast, bits_in, nfeat
        self.in_quant = Quant(bits_in, True, 1.0, pre=[nn.BatchNorm1d(nfeat), BiasScale(scale=False, bias_init=-0.25)])
        sizes = [nfeat] + list(hidden) + [nout]; fans = fan if isinstance(fan, (list, tuple)) else [fan] * (len(sizes) - 1)
        self.layers = nn.ModuleList(); prev_q = self.in_quant
        for l in range(len(sizes) - 1):
            last = l == len(sizes) - 2; n, n_prev, F = sizes[l + 1], sizes[l], fans[l]
            src = wiring[l] if wiring is not None else np.sort(np.stack([torch.randperm(n_prev)[:F].numpy() for _ in range(n)]), 1)   # PL nn.py:471-476
            bn = nn.BatchNorm1d(n)
            q = (Quant(bits_out, True, 1.33, pre=[bn], post=[BiasScale(scale=True, bias_init=0.33)]) if last else Quant(bits_hid, False, 1.61, pre=[bn]))
            core = PolyCore(n_prev, n, F, deg, prev_q.bits, prev_q.signed) if kind == "poly" else NeuraCore(n_prev, n, F, N)
            self.layers.append(Layer(core, src, prev_q, q)); prev_q = q
    def forward(self, x, fast=None):
        v, iv = self.in_quant(x, ints=True)
        for L in self.layers: v, iv = L(v, iv, self.fast if fast is None else fast)
        return v
    @torch.no_grad()
    def input_codes(self, x):
        _, yi = self.in_quant(x, ints=True)
        return (yi.long() + self.in_quant.off).cpu().numpy()
    @torch.no_grad()
    def to_ir(self):
        """IR as families/simplified/ir.py: src[i, f*bi+b] = bit b of previous neuron src[i,f] (previous neuron k bit b is bit k*bits+b of the previous output vector)"""
        layers, pb = [], self.in_quant.bits
        for L in self.layers:
            s = L.src.cpu().numpy(); n, F = s.shape
            src = (s[:, :, None] * pb + np.arange(pb)[None, None, :]).reshape(n, F * pb)
            layers.append(dict(src=src.astype(np.int64), tab=L.truth().astype(np.int64), nb=L.quant.bits)); pb = L.quant.bits
        return dict(nin=self.nfeat * self.bits_in, layers=layers, popcount=None)
