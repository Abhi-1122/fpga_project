#!/usr/bin/env python3
"""gen_card.py <model> <outdir> : files for the D6 card kernel (LUTRAM, P=1, write stream) of an R2 IR model.
outdir/: top.v, rtw_axis.v (wrapper), tb_rtw.v + wrA/wrB/in/outA/outB .hex (behavioural test), and the card inputs
in.bin (65536 random vectors, 16 B each), expected_A.bin, expected_B.bin (uint32 LE), wr_A.bin, wr_B.bin (16 B per table entry)."""
import sys, os, struct, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rtwlib as W, gen_lutram as GL, ir as IR

name, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
GL.emit(name, out + "/_m", 1, 100)               # top.v (P=1); the model dir's own tb/vectors are not used here
A, B, _ = W.load_model(name)
ns, sw, aw, dw, pw = GL.layout(A, 1)
nin, nout = IR.n_in_out(A); lat = IR.latency(A)
assert nin <= 128 and nout <= 32 and sw <= 16 and aw <= 16 and dw <= 16
os.replace(out + "/_m/top.v", out + "/top.v")
import shutil; shutil.rmtree(out + "/_m")
N = 65536; rng = np.random.RandomState(1)
bits = rng.randint(0, 2, size=(N, nin)).astype(np.uint8)
val = lambda m: [int(h, 16) for h in IR.pack_hex(m)]
vin, oa, ob = val(bits), val(IR.golden_bits(A, bits)), val(IR.golden_bits(B, bits))
open(out + "/in.bin", "wb").write(b"".join(v.to_bytes(16, "little") for v in vin))
open(out + "/expected_A.bin", "wb").write(struct.pack(f"<{N}I", *oa)); open(out + "/expected_B.bin", "wb").write(struct.pack(f"<{N}I", *ob))
def beats(ir):
    return [(a | g << 16 | int(ir["layers"][l]["tab"][i][a]) << 32) for g, (l, i, k, nb) in enumerate(ns) for a in range(1 << k)]
bA, bB = beats(A), beats(B)
open(out + "/wr_A.bin", "wb").write(b"".join(v.to_bytes(16, "little") for v in bA)); open(out + "/wr_B.bin", "wb").write(b"".join(v.to_bytes(16, "little") for v in bB))
NV = 2000
for fn, arr, w in (("wrA.hex", bA, 32), ("wrB.hex", bB, 32), ("in.hex", vin[:NV], 32), ("outA.hex", oa[:NV], 8), ("outB.hex", ob[:NV], 8)):
    open(f"{out}/{fn}", "w").write("\n".join(("%0" + str(w) + "x") % v for v in arr) + "\n")
sub = dict(MODEL=name, D=lat, NIN=nin, NOUT=nout, SW=sw, AW=aw, DW=dw, PAD=32 - nout, NW=len(bA), NWMAX=len(bA))
for tpl, dst in (("hw/rtw_axis.v.in", "rtw_axis.v"), ("hw/tb_rtw.v", "tb_rtw.v")):
    s = open(os.path.join(W.HERE, tpl)).read()
    for k, v in sub.items(): s = s.replace(f"@{k}@", str(v))
    open(f"{out}/{dst}", "w").write(s)
print(dict(sub, entries=len(bA), A_ne_B_outputs=int(sum(x != y for x, y in zip(oa, ob)))))
