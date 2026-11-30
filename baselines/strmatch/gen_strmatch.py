#!/usr/bin/env python3
"""gen_strmatch.py <variant> <P> <outdir> [V] : fixed-string signature matcher (N=64 signatures of 16 bytes, P bytes per cycle), RTL + testbench + golden files.
variant: const (plain window == SIG compare), constbs (same bit-sliced pipeline as the others, chunk == constant), tmpl (explicit LUT6 per chunk and
signature, INIT = table, built with dense random contents), lutram (RAM64M8 tables, writable), bram (xpm_memory_sdpram tables, writable).

Structure (identical for all variants except where the 6-bit (9-bit for bram) chunk tables live):
  stream bytes x[i], din byte j of cycle t = x[t*P+j]; ext = {din, hist}, hist = the 15 previous bytes (kept across cycles, zero at start).
  position p (0..P-1) checks the 16-byte window ext[p .. p+15] = x[t*P+p-15 .. t*P+p] (byte 0 oldest), registered in its own copy w_p (stage 1).
  stage 2: tb[p][s][c] = T_c[chunk c of w_p][s] (chunks: 22 x 6 bits, the last one bits 122..127; bram: 15 x 9 bits, the last one bits 119..127).
  stage 3: m[p][s] = AND_c tb[p][s][c].   stage 4: dout[s] = OR_p m[p][s]   (P > 8: one more register level, groups of 8 positions).
const has no stage 2 (latency one lower). Tables are identical for every position (write ports broadcast to all positions)."""
import sys, os, json, random
import numpy as np

N, SB = 64, 16
OFF6 = [min(6 * c, 122) for c in range(22)]
OFF9 = [min(9 * c, 119) for c in range(15)]
NG = -(-N * 22 // 7)        # RAM64M8 groups per position (slice f = s*22 + c, group f // 7, lane f % 7)


def sigset(seed, avoid=()):
    r = random.Random(seed); out = []
    while len(out) < N:
        s = bytes(r.randrange(256) for _ in range(SB))
        if s not in out and s not in avoid and any(s): out.append(s)
    return out


def chunkval(sig, off, nb):
    return (int.from_bytes(sig, "little") >> off) & ((1 << nb) - 1)


def tables(sigs, offs, nb):
    """T[c][v] = uint64 mask over signatures (bit s set iff signature s matches chunk value v), equality tables"""
    T = np.zeros((len(offs), 1 << nb), dtype=np.uint64)
    for s, g in enumerate(sigs):
        for c, o in enumerate(offs): T[c, chunkval(g, o, nb)] |= np.uint64(1 << s)
    return T


def random_tables(seed):
    r = np.random.RandomState(seed)
    return r.randint(0, 1 << 32, size=(22, 64), dtype=np.uint64) << np.uint64(32) | r.randint(0, 1 << 32, size=(22, 64), dtype=np.uint64)


def init_of(T, s, c):
    """64-bit LUT INIT of signature s, chunk c (6-bit tables): bit v = T[c][v] bit s"""
    return sum(((int(T[c, v]) >> s) & 1) << v for v in range(64))


def golden(T, offs, nb, stream, P):
    """stream: uint8 array of V*P bytes -> uint64 per cycle: bit s = any position p of the cycle with all chunk tables of s set (window zero-padded before the start)"""
    L = len(stream); x = np.concatenate([np.zeros(15, np.uint8), stream, np.zeros(SB, np.uint8)])
    bits = np.unpackbits(x, bitorder="little"); m = np.full(L, ~np.uint64(0), dtype=np.uint64)
    for c, o in enumerate(offs):
        v = np.zeros(L, dtype=np.int64)
        for t in range(nb): v |= bits[o + t::8][:L].astype(np.int64) << t
        m &= T[c][v]
    return np.bitwise_or.reduce(m.reshape(-1, P), axis=1)


def traffic(P, V, A, B, seed=5):
    """random bytes with planted signatures (sets A and B); plant end positions cover every alignment e % P, back-to-back and across cycle boundaries"""
    rng = random.Random(seed); L = V * P
    x = bytearray(rng.randrange(256) for _ in range(L)); combos = {a: [] for a in range(P)}
    cur, plants, seen = 0, 0, set()
    def pick(a):
        if not combos[a]:
            combos[a] = [(st, s) for st in (0, 1) for s in range(N)]; rng.shuffle(combos[a])
        return combos[a].pop()
    while True:
        a = rng.randrange(P); e = cur + 15; e += (a - e) % P
        if e >= L: break
        st, s = pick(a); x[e - 15:e + 1] = (A, B)[st][s]; cur = e + 1; plants += 1; seen.add((st, s, a))
    return np.frombuffer(bytes(x), np.uint8), plants, len(seen)


def hexw(v, w): return format(v, "0%dx" % (-(-w // 4)))


# ---------------------------------------------------------------- RTL
AND_STAGE = "  integer i; always @(posedge clk) for (i = 0; i < 64; i = i + 1) m[i] <= &tb[i*{n} +: {n}];"


def pos_module(variant, sigs, R):
    if variant == "const":
        body = "\n".join(f"    m[{s}] <= (w == 128'h{int.from_bytes(g, 'little'):032X});" for s, g in enumerate(sigs))
        return f"module pos(input clk, input [127:0] w, output reg [63:0] m);\n  always @(posedge clk) begin\n{body}\n  end\nendmodule\n"
    v = ["module pos(input clk, input [127:0] w" + {"constbs": "", "tmpl": "", "lutram": ", input [%d:0] gwe, input [5:0] row, input [6:0] d" % (NG - 1),
                                                    "bram": ", input [14:0] we, input [8:0] wa, input [63:0] wd"}[variant] + ", output reg [63:0] m);"]
    if variant == "bram":
        v.append("  wire [959:0] tb;")
        for c in range(15):
            v.append(f"  xpm_memory_sdpram #(.ADDR_WIDTH_A(9), .ADDR_WIDTH_B(9), .BYTE_WRITE_WIDTH_A(64), .WRITE_DATA_WIDTH_A(64), .READ_DATA_WIDTH_B(64), .MEMORY_SIZE(32768),"
                     f" .MEMORY_PRIMITIVE(\"block\"), .READ_LATENCY_B(1), .CLOCKING_MODE(\"common_clock\"), .WRITE_MODE_B(\"read_first\"), .MEMORY_OPTIMIZATION(\"false\"), .USE_MEM_INIT(0))"
                     f" mem{c} (.clka(clk), .ena(1'b1), .wea(we[{c}]), .addra(wa), .dina(wd), .clkb(clk), .enb(1'b1), .addrb(w[{OFF9[c]} +: 9]), .doutb(tb[{c*64} +: 64]),"
                     " .regceb(1'b1), .rstb(1'b0), .sleep(1'b0), .injectsbiterra(1'b0), .injectdbiterra(1'b0), .sbiterrb(), .dbiterrb());")
        v.append("  always @(posedge clk) begin")
        for s in range(N): v.append(f"    m[{s}] <= &{{{', '.join(f'tb[{c*64+s}]' for c in range(15))}}};")
        v += ["  end", "endmodule"]
        return "\n".join(v) + "\n"
    v.append("  wire [1407:0] o; reg [1407:0] tb;")
    if variant == "constbs":
        for s, g in enumerate(sigs):
            for c in range(22): v.append(f"  assign o[{s*22+c}] = (w[{OFF6[c]} +: 6] == 6'd{chunkval(g, OFF6[c], 6)});")
    elif variant == "tmpl":
        for s in range(N):
            for c in range(22):
                pins = ", ".join(f".I{k}(w[{OFF6[c] + k}])" for k in range(6))
                v.append(f"  (* DONT_TOUCH = \"true\" *) LUT6 #(.INIT(64'h{init_of(R, s, c):016X})) tbl_s{s}_c{c} (.O(o[{s*22+c}]), {pins});")
    else:   # lutram
        for g in range(NG):
            pm = []
            for l in range(7):
                f = g * 7 + l; pin = "ABCDEFG"[l]
                if f < N * 22: pm.append(f".ADDR{pin}(w[{OFF6[f % 22]} +: 6]), .DI{pin}(d[{l}]), .DO{pin}(o[{f}])")
                else: pm.append(f".ADDR{pin}(6'd0), .DI{pin}(1'b0), .DO{pin}()")
            v.append(f"  RAM64M8 ram{g} ({', '.join(pm)}, .ADDRH(row), .DIH(1'b0), .DOH(), .WCLK(clk), .WE(gwe[{g}]));")
    v += ["  always @(posedge clk) tb <= o;", AND_STAGE.format(n=22), "endmodule"]
    return "\n".join(v) + "\n"


def top_module(variant, P):
    wr = {"lutram": ", input wr_en, input [7:0] wr_grp, input [5:0] wr_row, input [6:0] wr_data",
          "bram": ", input wr_en, input [3:0] wr_sel, input [8:0] wr_addr, input [63:0] wr_data"}.get(variant, "")
    v = [f"module top(input clk, input [{8*P-1}:0] din, output reg [63:0] dout{wr});",
         "  reg [119:0] hist = 120'd0;", f"  wire [{8*(P+15)-1}:0] ext = {{din, hist}};",
         f"  always @(posedge clk) hist <= ext[{8*P} +: 120];"]
    if variant == "lutram":
        v += [f"  reg we_r = 0; reg [7:0] wg_r = 0; reg [5:0] wr_r = 0; reg [6:0] wd_r = 0; reg [{NG-1}:0] gwe = 0; reg [5:0] row2 = 0; reg [6:0] d2 = 0; integer g;",
              "  always @(posedge clk) begin we_r <= wr_en; wg_r <= wr_grp; wr_r <= wr_row; wd_r <= wr_data;",
              f"    for (g = 0; g < {NG}; g = g + 1) gwe[g] <= we_r && wg_r == g; row2 <= wr_r; d2 <= wd_r; end"]
        wp = ".gwe(gwe), .row(row2), .d(d2)"
    elif variant == "bram":
        v += ["  reg we_r = 0; reg [3:0] ws_r = 0; reg [8:0] wa_r = 0; reg [63:0] wd_r = 0; reg [14:0] we2 = 0; reg [8:0] wa2 = 0; reg [63:0] wd2 = 0; integer g;",
              "  always @(posedge clk) begin we_r <= wr_en; ws_r <= wr_sel; wa_r <= wr_addr; wd_r <= wr_data;",
              "    for (g = 0; g < 15; g = g + 1) we2[g] <= we_r && ws_r == g; wa2 <= wa_r; wd2 <= wd_r; end"]
        wp = ".we(we2), .wa(wa2), .wd(wd2)"
    else: wp = ""
    for p in range(P):
        v.append(f"  reg [127:0] w{p} = 128'd0; always @(posedge clk) w{p} <= ext[{8*p} +: 128]; wire [63:0] m{p};")
        v.append(f"  pos u_p{p} (.clk(clk), .w(w{p}), .m(m{p}){', ' + wp if wp else ''});")
    if P <= 8:
        v.append("  always @(posedge clk) dout <= " + " | ".join(f"m{p}" for p in range(P)) + ";")
    else:
        Q = -(-P // 8); v.append("  " + " ".join(f"reg [63:0] g{q};" for q in range(Q)))
        for q in range(Q): v.append(f"  always @(posedge clk) g{q} <= " + " | ".join(f"m{p}" for p in range(8 * q, min(P, 8 * q + 8))) + ";")
        v.append("  always @(posedge clk) dout <= " + " | ".join(f"g{q}" for q in range(Q)) + ";")
    v.append("endmodule")
    return "\n".join(v) + "\n"


def latency(variant, P): return (3 if variant == "const" else 4) + (1 if P > 8 else 0)


# ---------------------------------------------------------------- write streams (lutram, bram)
def write_words(variant, T6, T9):
    """one int per cycle. lutram {data[7], row[6], grp[8], en}; bram {data[64], addr[9], sel[4], en}. A write goes to the same entry of every position."""
    out = []
    if variant == "lutram":
        for g in range(NG):
            for r in range(64):
                d = 0
                for l in range(7):
                    f = g * 7 + l
                    if f < N * 22: s, c = divmod(f, 22); d |= ((int(T6[c, r]) >> s) & 1) << l
                out.append(1 | g << 1 | r << 9 | d << 15)
        return out, 22
    for c in range(15):
        for a in range(512): out.append(1 | c << 1 | a << 5 | int(T9[c, a]) << 14)
    return out, 78


def tb_text(P, V, lat, nw, ww, apply, decl, pm):
    ld = f"""  task load(input b); integer j; begin
    for (j = 0; j < {nw}; j = j + 1) begin @(negedge clk); w = b ? wb[j] : wa[j];
{apply}
    end
    @(negedge clk); w = 0; {apply.replace(chr(10), ' ')} repeat (8) @(negedge clk);
  end endtask""" if nw else ""
    seq = ('load(0); run(0, "A_loaded_vs_goldenA"); run(1, "A_loaded_vs_goldenB_negctl"); load(1); run(1, "B_loaded_vs_goldenB"); run(0, "B_loaded_vs_goldenA_negctl");'
           if nw else 'run(0, "netlist_vs_E1"); run(1, "netlist_vs_E2_negctl");')
    wdecl = f"reg [{ww-1}:0] wa [0:{nw-1}]; reg [{ww-1}:0] wb [0:{nw-1}]; reg [{ww-1}:0] w;" if nw else ""
    wrd = '$readmemh("wA.hex", wa); $readmemh("wB.hex", wb);' if nw else ""
    return f"""`timescale 1ns/1ps
module tb;
  reg clk = 0; always #1.5 clk = ~clk;
  reg [{8*P-1}:0] din = 0; wire [63:0] dout;
{decl}
  reg [{8*P-1}:0] vin [0:{V-1}]; reg [63:0] e1 [0:{V-1}]; reg [63:0] e2 [0:{V-1}];
  {wdecl}
  top dut (.clk(clk), .din(din), .dout(dout){pm});
{ld}
  task run(input b, input [255:0] label); integer j, mism, cmp; reg [63:0] e; begin
    mism = 0; cmp = 0;
    for (j = 0; j < {V + lat}; j = j + 1) begin
      @(negedge clk);
      if (j >= {lat}) begin cmp = cmp + 1; e = b ? e2[j-{lat}] : e1[j-{lat}]; if (dout !== e) mism = mism + 1; end
      din = (j < {V}) ? vin[j] : 0;
    end
    $display("RESULT %0s compared=%0d mismatches=%0d", label, cmp, mism);
  end endtask
  initial begin
    $readmemh("in.hex", vin); $readmemh("e1.hex", e1); $readmemh("e2.hex", e2); {wrd}
    {'w = 0; ' + apply.replace(chr(10), ' ') if nw else ''}
    #300;
    {seq}
    $finish;
  end
endmodule
"""


def emit(variant, P, out, V=None):
    V = V or {8: 6000, 16: 4000, 32: 3000, 64: 2500}.get(P, 3000)
    os.makedirs(out, exist_ok=True)
    A = sigset(1); B = sigset(2, A)
    R = random_tables(3)
    T6 = {k: tables(S, OFF6, 6) for k, S in (("A", A), ("B", B))}; T9 = {k: tables(S, OFF9, 9) for k, S in (("A", A), ("B", B))}
    x, plants, covered = traffic(P, V, A, B)
    gold = {"A": golden(T6["A"], OFF6, 6, x, P), "B": golden(T6["B"], OFF6, 6, x, P), "R": golden(R, OFF6, 6, x, P)}
    gold9 = {k: golden(T9[k], OFF9, 9, x, P) for k in "AB"}
    assert all((gold[k] == gold9[k]).all() for k in "AB"), "6-bit and 9-bit chunk goldens differ"
    open(f"{out}/in.hex", "w").write("\n".join(hexw(int.from_bytes(bytes(x[i * P:(i + 1) * P]), "little"), 8 * P) for i in range(V)) + "\n")
    for k in "ABR": open(f"{out}/exp{k}.hex", "w").write("\n".join(format(int(v), "016x") for v in gold[k]) + "\n")
    lat = latency(variant, P)
    open(f"{out}/top.v", "w").write(pos_module(variant, A, R) + top_module(variant, P))
    meta = dict(variant=variant, P=P, V=V, latency=lat, plants=plants, combos_covered=covered, combos_total=2 * N * P, cycles_A_nonzero=int((gold["A"] != 0).sum()), cycles_AB_differ=int((gold["A"] != gold["B"]).sum()),
                N=N, sig_bytes=SB, chunks=15 if variant == "bram" else 22)
    nw = 0; ww = 0
    if variant == "tmpl":
        for k in "AB":
            ini = {(s, c): init_of(T6[k], s, c) for s in range(N) for c in range(22)}
            open(f"{out}/patch_{k}.txt", "w").write("".join(f"u_p{p}/tbl_s{s}_c{c} 64'h{ini[s, c]:016X}\n" for p in range(P) for s in range(N) for c in range(22)))
        meta.update(table_luts=P * N * 22, inits_per_signature=22 * P, inits_full=P * N * 22)
    if variant in ("lutram", "bram"):
        wa, ww = write_words(variant, T6["A"], T9["A"]); wb, _ = write_words(variant, T6["B"], T9["B"]); nw = len(wa)
        for fn, ws in (("wA.hex", wa), ("wB.hex", wb)): open(f"{out}/{fn}", "w").write("\n".join(hexw(v, ww) for v in ws) + "\n")
        if variant == "lutram":
            decl = "  reg wr_en = 0; reg [7:0] wr_grp = 0; reg [5:0] wr_row = 0; reg [6:0] wr_data = 0;"
            apply = "      wr_en = w[0]; wr_grp = w[8:1]; wr_row = w[14:9]; wr_data = w[21:15];"
            pm = ", .wr_en(wr_en), .wr_grp(wr_grp), .wr_row(wr_row), .wr_data(wr_data)"
            gs = [sorted({(s * 22 + c) // 7 for c in range(22)}) for s in range(N)]
            meta.update(load_cycles=NG * 64, groups=NG, groups_per_signature_max=max(map(len, gs)), groups_per_signature_mean=round(sum(map(len, gs)) / N, 2),
                        cycles_per_signature_max=64 * max(map(len, gs)), write_bus_bits=22)
        else:
            decl = "  reg wr_en = 0; reg [3:0] wr_sel = 0; reg [8:0] wr_addr = 0; reg [63:0] wr_data = 0;"
            apply = "      wr_en = w[0]; wr_sel = w[4:1]; wr_addr = w[13:5]; wr_data = w[77:14];"
            pm = ", .wr_en(wr_en), .wr_sel(wr_sel), .wr_addr(wr_addr), .wr_data(wr_data)"
            meta.update(load_cycles=15 * 512, cycles_per_signature_max=15 * 512, write_bus_bits=78)
        meta.update(write_words=nw)
    else: decl, apply, pm = "", "", ""
    open(f"{out}/tb.v", "w").write(tb_text(P, V, lat, nw, ww, apply, decl, pm))
    json.dump(meta, open(f"{out}/meta.json", "w")); print(meta)


def selftest():
    A = sigset(1); B = sigset(2, A); assert not set(A) & set(B) and len(set(A)) == N
    for P in (8, 16, 64):
        V = 200; x, pl, _ = traffic(P, V, A, B)
        for S in (A, B):
            for offs, nb in ((OFF6, 6), (OFF9, 9)):
                g = golden(tables(S, offs, nb), offs, nb, x, P)
                ref = np.zeros(V, np.uint64); xb = bytes(15) + bytes(x)
                for e in range(len(x)):
                    for s, sg in enumerate(S):
                        if xb[e:e + 16] == sg: ref[e // P] |= np.uint64(1 << s)
                assert (g == ref).all(), (P, nb)
        assert pl > 10
        ea = golden(tables(A, OFF6, 6), OFF6, 6, x, P); eb = golden(tables(B, OFF6, 6), OFF6, 6, x, P)
        assert (ea != 0).sum() > 10 and (ea != eb).sum() >= (ea != 0).sum()
    # INIT round trip: init_of rebuilds the table bit
    T = tables(A, OFF6, 6)
    for s, c in ((0, 0), (5, 21), (63, 10)):
        assert init_of(T, s, c) == 1 << chunkval(A[s], OFF6[c], 6)
    assert OFF6[21] == 122 and OFF9[14] == 119 and NG == 202
    print("selftest OK")


if __name__ == "__main__":
    if sys.argv[1] == "--selftest": selftest()
    else: emit(sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else None)
