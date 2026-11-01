#!/usr/bin/env python3
"""gen_ram64m8.py <model> <outdir> [nrand=10000]: LUTRAM baseline built from explicit RAM64M8 primitives (impl name lutram8) + D4 testbench and load files.
RAM64M8 (UG974, UltraScale Libraries Guide, page https://docs.amd.com/r/en-US/ug974-vivado-ultrascale-libraries/RAM64M8, v2026.1 fetched 1 Nov 2026):
64-deep x 8-bit multi-port RAM in one SLICEM; DOA..DOG are asynchronous read outputs addressed by ADDRA..ADDRG; DIA..DIG are write data inputs; the single
write address of ALL eight data inputs is ADDRH; DOH/DIH is the H port whose read address is also ADDRH; WE and WCLK are shared (write on WCLK rising edge
when WE). Consequences used here:
  * 7 slices (64 x 1 each) per primitive have independent read addresses and are written together at the same row address (ADDRH) with their own DI bits.
  * Port H cannot be an 8th slice: its read address equals the write address, but a slice's read address is the neuron input `a`. DIH = 0, DOH unused.
Packing (cross-neuron): a neuron's tables are split into slices c = b*2^(k-6)+j (output bit b, 64-entry segment j). Within a layer all slices of all neurons
(neuron-major, then c) form one flat list, cut into groups of 7; a group may mix neurons (their read ports A..G have independent addresses). Only the last group of
a layer can be partly empty. Write: one cycle writes the same row r (entry[5:0]) of all 7 slices of one group (selector = global group id, 7 data bits):
  wr_en, wr_grp, wr_row (6 bits), wr_data (7 bits)  ->  64 cycles per group.
Group write enable = hi_dec[grp>>6] & lo_dec[grp&63] (shared decoders, one LUT2 per group). Reads mux the 64-entry slices of a neuron with MUXF7/MUXF8/LUT
tree as in the R2 template (a[6] first). (An earlier per-neuron packing, kept in results/old_perneuron, left 8-LUT primitives mostly empty at k = 6 and 8.)"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rtwlib as W, ir as IR, numpy as np

PINS = "ABCDEFG"


def neuron_module(k, nb):
    ns = 1 << (k - 6); R = nb * ns
    v = [f"module RM_{k}_{nb} (input clk, input [{k-1}:0] a, input [{R-1}:0] s, output reg [{nb-1}:0] q);", f"  wire [{nb-1}:0] t;"]
    for b in range(nb):
        for j in range(ns): v.append(f"  wire o{b}_{j} = s[{b * ns + j}];")
        v.append(f"  assign t[{b}] = {W.mux_tree(v, b, ns, 6, 'o')[0]};")
    v += ["  always @(posedge clk) q <= t;", "endmodule"]
    return "\n".join(v) + "\n"


def groups(ir):
    """list of groups; group = list of up to 7 slices (layer, neuron, c); global group id = list index"""
    out = []
    for l, L in enumerate(ir["layers"]):
        n, k = L["src"].shape; R = L["nb"] << (k - 6)
        flat = [(l, i, c) for i in range(n) for c in range(R)]
        out += [flat[x:x + 7] for x in range(0, len(flat), 7)]
    return out


def gwidth(ir): return max(7, W.clog2(len(groups(ir))))


def top_text(ir):
    G = groups(ir); gw = gwidth(ir); H = 1 << (gw - 6)
    ports = f"input wr_en, input [{gw-1}:0] wr_grp, input [5:0] wr_row, input [6:0] wr_data"
    decl = (f"  reg we_r; reg [{gw-1}:0] wg_r; reg [5:0] wr_r; reg [6:0] wd_r;\n"
            "  always @(posedge clk) begin we_r <= wr_en; wg_r <= wr_grp; wr_r <= wr_row; wd_r <= wr_data; end\n"
            f"  wire [63:0] lo_dec = 64'd1 << wg_r[5:0]; wire [{H-1}:0] hi_dec = {{{H}{{we_r}}}} & ({H}'d1 << wg_r[{gw-1}:6]);")
    ns = W.neurons(ir); sdecl = []
    for g, (l, i, k, nb) in enumerate(ns): sdecl.append(f"  wire [{nb << (k-6)}-1:0] s_{l}_{i};")
    decl += "\n" + "\n".join(sdecl)
    text = W.rewrite_top(ir, ports, decl, lambda g, l, i, k, nb: (f"RM_{k}_{nb}", f".s(s_{l}_{i})"))
    ram = []
    for gi, grp in enumerate(G):
        pm = []
        for p, (l, i, c) in enumerate(grp):
            src = ir["layers"][l]["src"][i]; prev = "v0" if l == 0 else f"v{l}"
            ad = ", ".join(f"{prev}[{int(x)}]" for x in src[:6][::-1])
            pm.append(f".ADDR{PINS[p]}({{{ad}}}), .DI{PINS[p]}(wd_r[{p}]), .DO{PINS[p]}(s_{l}_{i}[{c}])")
        for p in range(len(grp), 7): pm.append(f".ADDR{PINS[p]}(6'd0), .DI{PINS[p]}(1'b0), .DO{PINS[p]}()")
        ram.append(f"  RAM64M8 ram_{gi} ({', '.join(pm)}, .ADDRH(wr_r), .DIH(1'b0), .DOH(), .WCLK(clk), .WE(hi_dec[{gi >> 6}] & lo_dec[{gi & 63}]));")
    i = text.rindex("endmodule")
    return text[:i] + "\n".join(ram) + "\n" + text[i:]


def write_words(ir):
    """one int per cycle: {data[7], row[6], grp, en}; 64 rows per group"""
    G = groups(ir); gw = gwidth(ir); out = []
    for gi, grp in enumerate(G):
        for r in range(64):
            d = 0
            for p, (l, i, c) in enumerate(grp):
                k = ir["layers"][l]["src"].shape[1]; nsg = 1 << (k - 6); b, j = divmod(c, nsg)
                d |= ((int(ir["layers"][l]["tab"][i][64 * j + r]) >> b) & 1) << p
            out.append(1 | gi << 1 | r << (1 + gw) | d << (7 + gw))
    return out, 14 + gw


def emit(name, out, nrand=10000):
    A, B, real = W.load_model(name)
    os.makedirs(out, exist_ok=True)
    ns = W.neurons(A); gw = gwidth(A)
    open(f"{out}/top.v", "w").write("\n".join(neuron_module(k, nb) for k, nb in sorted({(k, nb) for *_, k, nb in ns})) + "\n" + top_text(A))
    nin, nout, nv = W.write_common(A, B, real, out, nrand)
    wa, ww = write_words(A); wb, _ = write_words(B)
    for fn, ws in (("wA.hex", wa), ("wB.hex", wb)):
        open(f"{out}/{fn}", "w").write("\n".join(W.hexw(v, ww) for v in ws) + "\n")
    apply = f"      wr_en = w[0]; wr_grp = w[{gw}:1]; wr_row = w[{gw+6}:{gw+1}]; wr_data = w[{gw+13}:{gw+7}];"
    decl = f"  reg wr_en = 0; reg [{gw-1}:0] wr_grp = 0; reg [5:0] wr_row = 0; reg [6:0] wr_data = 0;"
    open(f"{out}/tb.v", "w").write(W.tb_text(nin, nout, IR.latency(A), nv, decl, ".wr_en(wr_en), .wr_grp(wr_grp), .wr_row(wr_row), .wr_data(wr_data)", apply, ww, len(wa)))
    G = groups(A); slices = sum(nb << (k - 6) for *_, k, nb in ns)
    meta = dict(model=name, impl="lutram8", P=1, neurons=len(ns), table_bits=sum((1 << k) * nb for *_, k, nb in ns),
                ram64m8=len(G), slices=slices, slice_fill=round(slices / (7 * len(G)), 4),
                write_bus_bits=ww, load_cycles=len(wa), vectors=nv, latency=IR.latency(A), nin=nin, nout=nout)
    open(f"{out}/meta.json", "w").write(json.dumps(meta))
    print(meta)


if __name__ == "__main__":
    emit(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 10000)
