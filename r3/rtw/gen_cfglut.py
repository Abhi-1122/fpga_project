#!/usr/bin/env python3
"""gen_cfglut.py <model> <outdir> [nrand=10000]: CFGLUT5 version of an IR model + D4 testbench and load files.
One 32-entry x 1-bit leaf = one CFGLUT5 (O6 = INIT[{I4..I0}]). A 64-entry slice is therefore 2 CFGLUT5 + MUXF7 (select a[5]); MUXF8 (a[6]) and a LUT mux
tree (a[7..]) above, as in the R2 template. One daisy chain per neuron: cdi[g] -> leaf 0 -> CDO -> leaf 1 -> ... (bit-major, then 32-entry block j).

CFGLUT5 semantics. UG974 (Vivado UltraScale Libraries Guide), "CFGLUT5" page, https://docs.amd.com/r/en-US/ug974-vivado-ultrascale-libraries/CFGLUT5
(Document ID UG974 v2026.1 as fetched on 1 Nov 2026): CDI = serial reconfiguration input, CDO = cascaded output "optionally connected to the CDI
input of a subsequent LUT", CE = active-high reconfiguration clock enable, O6 = 5-LUT output, O5 = 4-LUT output. That page does NOT state the shift
direction. The direction comes from the Xilinx unified simulation library model shipped with the tool, data/verilog/src/unisims/CFGLUT5.v (Vivado 2025.1):
    on posedge CLK with CE=1: data[31:0] <= {data[30:0], CDI};   O6 = data[{I4,I3,I2,I1,I0}];   CDO = data[31]
so the first bit shifted in ends at INIT[31] after 32 shifts, INIT[0] is the last bit; a chain of L leaves needs 32*L clocks and the first 32 bits
land in the LAST leaf. CE is shared (all chains shift together); a chain shorter than the longest one gets zero padding in front of its stream."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rtwlib as W, ir as IR, numpy as np


def neuron_module(k, nb):
    ns = 1 << (k - 5); nl = nb * ns
    v = [f"module CF_{k}_{nb} (input clk, input [{k-1}:0] a, output reg [{nb-1}:0] q, input cdi, input ce);",
         f"  wire [{nb-1}:0] t; wire [{nl}:0] cd; assign cd[0] = cdi;"]
    for b in range(nb):
        for j in range(ns):
            c = b * ns + j
            v.append(f"  wire o{b}_{j};")
            v.append(f"  CFGLUT5 #(.INIT(32'h0)) cf_b{b}_{j} (.CDI(cd[{c}]), .CDO(cd[{c+1}]), .CE(ce), .CLK(clk), .I0(a[0]), .I1(a[1]), .I2(a[2]), .I3(a[3]), .I4(a[4]), .O5(), .O6(o{b}_{j}));")
        blocks = W.mux_tree(v, b, ns, 5, 'o')
        v.append(f"  assign t[{b}] = {blocks[0]};")
    v += ["  always @(posedge clk) q <= t;", "endmodule"]
    return "\n".join(v) + "\n"


def top_text(ir):
    ns = W.neurons(ir)
    ports = f"input [{len(ns)-1}:0] cdi, input ce"
    decl = f"  reg [{len(ns)-1}:0] cdi_r; reg ce_r; always @(posedge clk) begin cdi_r <= cdi; ce_r <= ce; end"
    return W.rewrite_top(ir, ports, decl, lambda g, l, i, k, nb: (f"CF_{k}_{nb}", f".cdi(cdi_r[{g}]), .ce(ce_r)"))


def leaf_inits(tab_row, k, nb):
    """chain order list of 32-bit INITs: leaf c = b*2^(k-5)+j covers entries 32j..32j+31 of output bit b; INIT bit x = entry 32j+x"""
    t = np.asarray(tab_row, dtype=np.int64); ns = 1 << (k - 5)
    return [int(sum(((int(t[j * 32 + x]) >> b) & 1) << x for x in range(32))) for b in range(nb) for j in range(ns)]


def chain_stream(inits):
    """bit sequence (first shifted first) that leaves inits[c] in leaf c (tail-first, INIT[31] first)"""
    return [(v >> x) & 1 for v in reversed(inits) for x in range(31, -1, -1)]


def load_words(ir):
    """one int per cycle: bit0 = ce, bit 1+g = cdi of chain g. Shorter chains: zero padding in front."""
    ns = W.neurons(ir)
    ss = [chain_stream(leaf_inits(ir["layers"][l]["tab"][i], k, nb)) for l, i, k, nb in ns]
    n = max(len(s) for s in ss)
    ss = [[0] * (n - len(s)) + s for s in ss]
    return [1 | sum(s[j] << (1 + g) for g, s in enumerate(ss)) for j in range(n)], 1 + len(ns)


def emit(name, out, nrand=10000):
    A, B, real = W.load_model(name)
    os.makedirs(out, exist_ok=True)
    ns = W.neurons(A)
    ks = sorted({(k, nb) for *_, k, nb in ns})
    open(f"{out}/top.v", "w").write("\n".join(neuron_module(k, nb) for k, nb in ks) + "\n" + top_text(A))
    nin, nout, nv = W.write_common(A, B, real, out, nrand)
    wa, ww = load_words(A); wb, _ = load_words(B)
    for fn, ws in (("wA.hex", wa), ("wB.hex", wb)):
        open(f"{out}/{fn}", "w").write("\n".join(W.hexw(v, ww) for v in ws) + "\n")
    apply = f"      ce = w[0]; cdi = w[{ww-1}:1];"
    decl = f"  reg ce = 0; reg [{len(ns)-1}:0] cdi = 0;"
    open(f"{out}/tb.v", "w").write(W.tb_text(nin, nout, IR.latency(A), nv, decl, ".cdi(cdi), .ce(ce)", apply, ww, len(wa)))
    meta = dict(model=name, impl="cfglut5", neurons=len(ns), table_bits=sum((1 << k) * nb for *_, k, nb in ns),
                cfglut5=sum(nb << (k - 5) for *_, k, nb in ns), longest_chain=max(nb << (k - 5) for *_, k, nb in ns),
                load_cycles=len(wa), vectors=nv, latency=IR.latency(A), nin=nin, nout=nout)
    open(f"{out}/meta.json", "w").write(json.dumps(meta))
    print(meta)


if __name__ == "__main__":
    emit(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 10000)
