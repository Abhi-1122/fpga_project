#!/usr/bin/env python3
"""check_arch.py: regenerate L's wiring from families/simplified/train_fams.py TableNet("poly", F=4, beta=3, hidden=[256,128,64], obits=4, seed=11) + ir.prune,
hash it (sha256 definition as written in bitpatch/L/arch.json 'sha256_definition': per layer header b"layer %d %d %d %d\\n" % (l, n, k, nb) then the pruned
src matrix as little-endian int32, C order) and compare, entry by entry, with bitpatch/L/arch.json. Exit 1 on any difference."""
import sys, os, json, hashlib, numpy as np
import rtwlib as W, ir as IR
import torch, train_fams as tf
tf.dev = "cpu"; torch.manual_seed(0)
net = tf.TableNet("poly", 4, 3, [256, 128, 64], 4, 2, 8, 11).eval()
layers = []
for l, L in enumerate(net.layers):
    src = np.zeros((L.n, L.F * L.bi), dtype=np.int64); s = L.src.cpu().numpy()
    for i in range(L.n):
        for f in range(L.F):
            for b in range(L.bi): src[i, f * L.bi + b] = s[i, f] * L.bi + b
    layers.append(dict(src=src, tab=np.zeros((L.n, 1 << src.shape[1]), dtype=np.int64), nb=L.bo))
pr = IR.prune(dict(nin=16 * 3, popcount=None, layers=layers))
h = hashlib.sha256()
for l, L in enumerate(pr["layers"]):
    n, k = L["src"].shape
    h.update(b"layer %d %d %d %d\n" % (l, n, k, L["nb"])); h.update(np.ascontiguousarray(L["src"], dtype="<i4").tobytes())
a = json.load(open(W.ARCH))
same = all(np.array_equal(np.array(s), L["src"]) for s, L in zip(a["src"], pr["layers"])) and len(a["src"]) == len(pr["layers"])
print("own sha256 ", h.hexdigest()); print("E   sha256 ", a["src_sha256"]); print("src lists equal entry by entry:", same)
print("pruned neurons", [L["src"].shape[0] for L in pr["layers"]])
sys.exit(0 if same and h.hexdigest() == a["src_sha256"] else 1)
