#!/usr/bin/env python3
"""Synthetic KAN-like networks of growing size to test how update time scales.
Layers x width neurons; each neuron sums S tables (k=8 addr, n=8 data, 32 LUT6 each); table address = fixed
pseudo-random pick of the previous layer's neuron outputs. Pipelined (reg in/out of every table, reg after sum)."""
import os, random, sys
from tmpl import *
name, LY, WD, S = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
out = f"gen_scale_{name}"; os.makedirs(f"{out}/tmpl", exist_ok=True); os.makedirs(f"{out}/tmpl_Brand", exist_ok=True); os.makedirs(f"{out}/orig", exist_ok=True)
K, N = 8, 8
rngA, rngB, rngC = random.Random(11), random.Random(22), random.Random(33)
ids = [(l, j, s) for l in range(LY) for j in range(WD) for s in range(S)]
A = {i: rand_table(K, N, rngA) for i in ids}
B = {i: rand_table(K, N, rngB) for i in ids}
def nm(i): return "t_%d_%d_%d" % i
def net(mode, T):
    v = ["module top (input clk, input [%d:0] din_flat, output [%d:0] dout_flat);" % (WD * 8 - 1, WD * 8 - 1)]
    for l in range(LY):
        v.append("  wire [7:0] y%d [0:%d];" % (l, WD - 1))
    for j in range(WD): v.append("  assign y0_in_%d = din_flat[%d:%d];" % (j, j * 8 + 7, j * 8)) if False else None
    v.append("  wire [7:0] x0 [0:%d];" % (WD - 1))
    for j in range(WD): v.append("  assign x0[%d] = din_flat[%d:%d];" % (j, j * 8 + 7, j * 8))
    for l in range(LY):
        src = "x0" if l == 0 else "y%d" % (l - 1)
        for j in range(WD):
            tw = []
            for s in range(S):
                src_j = (j * 7 + s * 13 + l * 5 + 3) % WD
                v.append("  wire [7:0] q_%d_%d_%d;" % (l, j, s))
                v.append("  %s u_%d_%d_%d (.clk(clk), .a(%s[%d]), .q(q_%d_%d_%d));" % (nm((l, j, s)), l, j, s, src, src_j, l, j, s))
                tw.append("q_%d_%d_%d" % (l, j, s))
            v.append("  reg [%d:0] sum_%d_%d; always @(posedge clk) sum_%d_%d <= %s;" % (10 + (S.bit_length() - 3 if S > 8 else 0), l, j, l, j, " + ".join(tw)))
            v.append("  assign y%d[%d] = sum_%d_%d[%d:%d];" % (l, j, l, j, 10 + (S.bit_length() - 3 if S > 8 else 0), 3 + (S.bit_length() - 3 if S > 8 else 0)))
    v.append("  genvar g; generate for (g = 0; g < %d; g = g + 1) begin : o assign dout_flat[g*8 +: 8] = y%d[g]; end endgenerate" % (WD, LY - 1))
    v.append("endmodule")
    mods = []
    for i in ids:
        mods.append(table_module(nm(i), K, N, T[i]) if mode == "tmpl" else plain_module(nm(i), K, N, T[i]))
    return "\n".join(mods) + "\n" + "\n".join(v) + "\n"
open(f"{out}/tmpl/net.v", "w").write(net("tmpl", A))
open(f"{out}/tmpl_Brand/net.v", "w").write(net("tmpl", B))
open(f"{out}/orig/net.v", "w").write(net("plain", B))     # traditional flow recompiles model B from plain tables
open(f"{out}/patch_Brand.txt", "w").write("".join(
    "%s 64'h%016X\n" % ("%s_b%d_l%d" % (nm(i), b, s), v) for i in ids for (b, s), v in sorted(lut_inits(B[i], K, N).items())))
print(name, "tables", len(ids), "LUT6 cells", len(ids) * 32, "din/dout width", WD * 8)
