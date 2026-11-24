#!/usr/bin/env python3
"""gen_lutram.py <model> <outdir> [P=1] [nrand=10000]: LUTRAM (distributed RAM) version of an IR model + D4 testbench and load files.
Every neuron table is a 2^k x nb RAM with asynchronous read at the neuron's input bits (then the same output register as R2) and a
synchronous write port. Write interface (P independent ports, P=1 is the plan's single shared bus):
  wr_en[p], wr_sel[p] (which neuron of port p), wr_addr[p] (entry), wr_data[p] (one entry); neuron g sits on port g%P with select g//P.
Inputs are registered once inside `top` (write latency 1; not on the read path)."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rtwlib as W, ir as IR, numpy as np
SP = bool(int(os.environ.get("SP", "0")))      # SP=1: single-port variant (impl name lutramsp)
BRAM = int(os.environ.get("BRAM", "0"))        # BRAM=1: block RAM, read register = neuron output register (impl bram, same cycles as the LUT network)
                                               # BRAM=2: block RAM plus its output register (impl bram2, one extra cycle per layer)


def neuron_module(k, nb, sw):
    if BRAM:
        if BRAM == 1:   # inference rejects ram_style=block here (Synth 8-6849, falls back to LUTRAM), so the XPM macro forces a block RAM with read latency 1
            return f"""module RW_{k}_{nb} #(parameter ID = 0) (input clk, input [{k-1}:0] a, output [{nb-1}:0] q,
  input we, input [{sw-1}:0] ws, input [{k-1}:0] wa, input [{nb-1}:0] wd);
  xpm_memory_sdpram #(.ADDR_WIDTH_A({k}), .ADDR_WIDTH_B({k}), .BYTE_WRITE_WIDTH_A({nb}), .WRITE_DATA_WIDTH_A({nb}), .READ_DATA_WIDTH_B({nb}),
    .MEMORY_SIZE({(1 << k) * nb}), .MEMORY_PRIMITIVE("block"), .READ_LATENCY_B(1), .CLOCKING_MODE("common_clock"), .WRITE_MODE_B("read_first"),
    .MEMORY_OPTIMIZATION("false"), .USE_MEM_INIT(0)) m (.clka(clk), .ena(1'b1), .wea(we && ws == ID), .addra(wa), .dina(wd),
    .clkb(clk), .enb(1'b1), .addrb(a), .doutb(q), .regceb(1'b1), .rstb(1'b0), .sleep(1'b0), .injectsbiterra(1'b0), .injectdbiterra(1'b0),
    .sbiterrb(), .dbiterrb());
endmodule
"""
        rd = f"reg [{nb-1}:0] q1; always @(posedge clk) begin q1 <= m[a]; q <= q1; end"
        return f"""module RW_{k}_{nb} #(parameter ID = 0) (input clk, input [{k-1}:0] a, output reg [{nb-1}:0] q,
  input we, input [{sw-1}:0] ws, input [{k-1}:0] wa, input [{nb-1}:0] wd);
  (* ram_style = "block" *) reg [{nb-1}:0] m [0:{(1 << k) - 1}];
  always @(posedge clk) if (we && ws == ID) m[wa] <= wd;
  {rd}
endmodule
"""
    if SP:   # single-port variant: the address mux selects the write address while this neuron is being written (1 LUT per 64x1 instead of 2); output is undefined during a write
        return f"""module RW_{k}_{nb} #(parameter ID = 0) (input clk, input [{k-1}:0] a, output reg [{nb-1}:0] q,
  input we, input [{sw-1}:0] ws, input [{k-1}:0] wa, input [{nb-1}:0] wd);
  (* ram_style = "distributed" *) reg [{nb-1}:0] m [0:{(1 << k) - 1}];
  wire hit = we && ws == ID; wire [{k-1}:0] ad = hit ? wa : a;
  always @(posedge clk) if (hit) m[ad] <= wd;
  wire [{nb-1}:0] t = m[ad];
  always @(posedge clk) q <= t;
endmodule
"""
    return f"""module RW_{k}_{nb} #(parameter ID = 0) (input clk, input [{k-1}:0] a, output reg [{nb-1}:0] q,
  input we, input [{sw-1}:0] ws, input [{k-1}:0] wa, input [{nb-1}:0] wd);
  (* ram_style = "distributed" *) reg [{nb-1}:0] m [0:{(1 << k) - 1}];
  always @(posedge clk) if (we && ws == ID) m[wa] <= wd;
  wire [{nb-1}:0] t = m[a];
  always @(posedge clk) q <= t;
endmodule
"""


def layout(ir, P):
    ns = W.neurons(ir)
    sw = W.clog2(-(-len(ns) // P)); aw = max(k for *_, k, nb in ns); dw = max(nb for *_, k, nb in ns)
    return ns, sw, aw, dw, 1 + sw + aw + dw


def top_text(ir, P):
    ns, sw, aw, dw, pw = layout(ir, P)
    ports = f"input [{P-1}:0] wr_en, input [{P*sw-1}:0] wr_sel, input [{P*aw-1}:0] wr_addr, input [{P*dw-1}:0] wr_data"
    decl = (f"  reg [{P-1}:0] we_r; reg [{P*sw-1}:0] ws_r; reg [{P*aw-1}:0] wa_r; reg [{P*dw-1}:0] wd_r;\n"
            "  always @(posedge clk) begin we_r <= wr_en; ws_r <= wr_sel; wa_r <= wr_addr; wd_r <= wr_data; end")
    def inst(g, l, i, k, nb):
        p, s = g % P, g // P
        return (f"RW_{k}_{nb} #(.ID({s}))",
                f".we(we_r[{p}]), .ws(ws_r[{p*sw} +: {sw}]), .wa(wa_r[{p*aw} +: {k}]), .wd(wd_r[{p*dw} +: {nb}])")
    return W.rewrite_top(ir, ports, decl, inst)


def write_words(ir, P):
    """list of ints, one per cycle; port p word at bits [p*pw +: pw] = {data, addr, sel, en}"""
    ns, sw, aw, dw, pw = layout(ir, P)
    seq = [[] for _ in range(P)]
    for g, (l, i, k, nb) in enumerate(ns):
        tab = ir["layers"][l]["tab"][i]
        seq[g % P] += [(1 | (g // P) << 1 | a << (1 + sw) | int(tab[a]) << (1 + sw + aw)) for a in range(1 << k)]
    n = max(len(s) for s in seq)
    return [sum((s[j] if j < len(s) else 0) << (p * pw) for p, s in enumerate(seq)) for j in range(n)], pw * P


def emit(name, out, P=1, nrand=10000):
    A, B, real = W.load_model(name)
    os.makedirs(out, exist_ok=True)
    ns, sw, aw, dw, pw = layout(A, P)
    ks = sorted({(k, nb) for *_, k, nb in ns})
    open(f"{out}/top.v", "w").write("\n".join(neuron_module(k, nb, sw) for k, nb in ks) + "\n" + top_text(A, P))
    nin, nout, nv = W.write_common(A, B, real, out, nrand)
    wa, ww = write_words(A, P); wb, _ = write_words(B, P)
    for fn, ws in (("wA.hex", wa), ("wB.hex", wb)):
        open(f"{out}/{fn}", "w").write("\n".join(W.hexw(v, ww) for v in ws) + "\n")
    apply = "\n".join(f"      wr_en[{p}] = w[{p*pw}]; wr_sel[{p*sw} +: {sw}] = w[{p*pw+1} +: {sw}]; "
                      f"wr_addr[{p*aw} +: {aw}] = w[{p*pw+1+sw} +: {aw}]; wr_data[{p*dw} +: {dw}] = w[{p*pw+1+sw+aw} +: {dw}];" for p in range(P))
    decl = f"  reg [{P-1}:0] wr_en = 0; reg [{P*sw-1}:0] wr_sel = 0; reg [{P*aw-1}:0] wr_addr = 0; reg [{P*dw-1}:0] wr_data = 0;"
    pm = ".wr_en(wr_en), .wr_sel(wr_sel), .wr_addr(wr_addr), .wr_data(wr_data)"
    lat = IR.latency(A) + (len(A["layers"]) if BRAM == 2 else 0)
    open(f"{out}/tb.v", "w").write(W.tb_text(nin, nout, lat, nv, decl, pm, apply, ww, len(wa)))
    meta = dict(model=name, impl=("bram", "bram2")[BRAM - 1] if BRAM else "lutramsp" if SP else "lutram", P=P, neurons=len(ns), table_bits=sum((1 << k) * nb for *_, k, nb in ns),
                entries=sum(1 << k for *_, k, nb in ns), load_cycles=len(wa), vectors=nv, latency=lat, nin=nin, nout=nout,
                sel_bits=sw, addr_bits=aw, data_bits=dw)
    open(f"{out}/meta.json", "w").write(json.dumps(meta))
    print(meta)


if __name__ == "__main__":
    emit(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1, int(sys.argv[4]) if len(sys.argv) > 4 else 10000)
