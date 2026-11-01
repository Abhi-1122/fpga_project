"""KANELE (pretrained JSC-OpenML, 16-8-5, 6/7/6 bit) integer golden model from the generated mem tables, input quantiser, accuracy.
Tables come from the gen_kanele.py output (orig/mem<tag>/lut_<layer>_<in>_<out>.mem), i.e. the same files the hardware tables are built from."""
import glob, os, re, sys, numpy as np, torch
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jsc

CK = os.path.expanduser("~/jsc_data/kanele_official/JSC_OpenML_acc0.7596_epoch977_remaining0.4940.pt")
# per-model constants from PkgLUT.vhd / PkgKAN.vhd of the generated firmware
SPEC = {"openml": dict(layers={0: dict(k=6, n=7, signed=False), 1: dict(k=7, n=6, signed=True)}, hidden=8, IW=6, OW=6),
        "cernbox": dict(layers={0: dict(k=8, n=8, signed=False), 1: dict(k=8, n=6, signed=True)}, hidden=12, IW=8, OW=6)}
NI, NO = 16, 5


def input_quant(X, ck=CK, divisor=32):
    c = torch.load(ck, map_location="cpu", weights_only=True)["model_state_dict"]
    p = "input_layer.pre_transforms.0."
    w, b, m, v = (c[p + s].numpy() for s in ("weight", "bias", "running_mean", "running_var"))
    bias = c["input_layer.pre_transforms.1.bias"].numpy()
    s = float(c["input_layer.brevitas_module.act_quant.fused_activation_quant_proxy.tensor_quant.scaling_impl.value"])
    y = (X - m) / np.sqrt(v + 1e-5) * w + b + bias
    scale = s / divisor
    q = np.clip(np.round(y / scale), -32, 31).astype(np.int64)
    return q + 32                                           # unsigned 6-bit code


def load_tables(memdir, spec="openml"):
    LAYERS = SPEC[spec]["layers"]
    T = {}
    for p in glob.glob(f"{memdir}/lut_*.mem"):
        L, i, j = map(int, re.match(r"lut_(\d+)_(\d+)_(\d+)\.mem", os.path.basename(p)).groups())
        n = LAYERS[L]["n"]
        t = np.array([int(x, 16) & ((1 << n) - 1) for x in open(p).read().split()], dtype=np.int64)
        assert len(t) == 1 << LAYERS[L]["k"]
        T[(L, i, j)] = np.where(t >> (n - 1), t - (1 << n), t)           # signed words
    return T


def golden_codes(T, codes, spec="openml"):
    """codes [N,16] unsigned ints -> signed outputs [N,5]; layer sums are exact, then saturated to the layer's signed width"""
    S = SPEC[spec]; n0, n1 = S["layers"][0]["n"], S["layers"][1]["n"]
    N = len(codes)
    h = np.zeros((N, S["hidden"]), dtype=np.int64)
    for (L, i, j), t in T.items():
        if L == 0: h[:, j] += t[codes[:, i]]
    h = np.clip(h, -(1 << (n0 - 1)), (1 << (n0 - 1)) - 1)
    o = np.zeros((N, 5), dtype=np.int64)
    for (L, i, j), t in T.items():
        if L == 1: o[:, j] += t[h[:, i] + (1 << (n0 - 1))]          # signed layer: index = value + 2^(k-1) (k == n0)
    return np.clip(o, -(1 << (n1 - 1)), (1 << (n1 - 1)) - 1)


def pack_in(codes, iw=6):     # [N,16] -> ints, feature i at bits iw*i+iw-1..iw*i
    return jsc_pack(codes, iw)

def jsc_pack(codes, w):
    out = []
    for r in codes:
        v = 0
        for i, c in enumerate(r): v |= int(c) << (w * i)
        out.append(v)
    return out

def pack_out(o):
    return [sum((int(c) & 63) << (6 * i) for i, c in enumerate(r)) for r in o]


if __name__ == "__main__":
    memdir = sys.argv[1]
    Xtr, ytr, Xva, yva, Xte, yte = jsc.load()
    T = load_tables(memdir)
    for div in (32,):
        q = input_quant(Xte, divisor=div)
        o = golden_codes(T, q)
        print("divisor", div, "test acc", (o.argmax(1) == yte).mean(), "val acc", (golden_codes(T, input_quant(Xva, divisor=div)).argmax(1) == yva).mean())
