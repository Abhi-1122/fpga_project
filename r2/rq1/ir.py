"""Common LUT-network IR, integer golden model and Verilog emitters (trained / template) for PolyLUT, NeuraLUT and DWN.

IR (dict):  nin       : number of input bits (inputs are already quantised integer codes, packed LSB-first)
            layers    : list of {src [n,k] int, tab [n,2^k] int, nb int}   address bit j of neuron i = prev_bit[src[i,j]];
                        output bit b of neuron i = bit (i*nb+b) of the layer output vector
            popcount  : None or g (last layer is grouped in classes of g one-bit neurons, popcount per class)
Hardware = golden: the emitted tables are exactly layers[*].tab; nothing is recomputed from floats.
"""
import numpy as np, random, os


def bits_of(codes, nbits_each):
    """codes [N,F] ints -> bit matrix [N, F*nbits_each] (feature f bit b at column f*nbits_each+b)"""
    N, F = codes.shape
    return ((codes[:, :, None] >> np.arange(nbits_each)) & 1).reshape(N, F * nbits_each).astype(np.uint8)


def golden_bits(ir, bits):
    """bit matrix [N,nin] -> final output bit matrix [N,nout] (what dout holds)."""
    v = bits
    for L in ir["layers"]:
        src, tab, nb = L["src"], L["tab"], L["nb"]
        n, k = src.shape
        a = np.zeros((v.shape[0], n), dtype=np.int64)
        for j in range(k):
            a |= v[:, src[:, j]].astype(np.int64) << j
        out = tab[np.arange(n)[None, :], a]                       # [N,n]
        v = ((out[:, :, None] >> np.arange(nb)) & 1).reshape(v.shape[0], n * nb).astype(np.uint8)
    g = ir.get("popcount")
    if g:
        cnt = v.reshape(v.shape[0], -1, g).sum(2).astype(np.int64)               # [N,classes]
        w = int(g).bit_length()
        v = ((cnt[:, :, None] >> np.arange(w)) & 1).reshape(v.shape[0], -1).astype(np.uint8)
    return v


def class_scores(ir, obits):
    """final output bits -> integer per-class scores (unsigned codes of the last layer or popcounts)"""
    g = ir.get("popcount")
    nb = int(g).bit_length() if g else ir["layers"][-1]["nb"]
    n = obits.shape[1] // nb
    return (obits.reshape(len(obits), n, nb).astype(np.int64) << np.arange(nb)).sum(2)


def predict(ir, bits):
    return class_scores(ir, golden_bits(ir, bits)).argmax(1)       # ties -> lowest class index


def pack_hex(bitmat):
    """bit matrix -> list of hex strings (bit 0 = LSB)"""
    N, W = bitmat.shape
    out = []
    nh = (W + 3) // 4
    pad = np.zeros((N, nh * 4), dtype=np.uint8); pad[:, :W] = bitmat
    nib = (pad.reshape(N, nh, 4) << np.arange(4)).sum(2)          # [N,nh]
    digs = np.array(list("0123456789abcdef"))[nib[:, ::-1]]
    return ["".join(r) for r in digs]


def n_in_out(ir):
    nout = ir["layers"][-1]["src"].shape[0] * ir["layers"][-1]["nb"]
    g = ir.get("popcount")
    if g: nout = (nout // g) * int(g).bit_length()
    return ir["nin"], nout


def latency(ir):
    return 1 + len(ir["layers"]) + (1 if ir.get("popcount") else 0)      # input reg + one reg per layer (+ popcount reg)


def random_like(ir, seed):
    r = np.random.RandomState(seed)
    new = dict(ir); new["layers"] = []
    for L in ir["layers"]:
        n, K = L["tab"].shape
        new["layers"].append(dict(src=L["src"], nb=L["nb"], tab=r.randint(0, 1 << L["nb"], size=(n, K)).astype(np.int64)))
    return new


# ---------------------------------------------------------------- Verilog emitters
def lut_inits(tab_row, k, nb):
    """{(bit,slice): 64-bit INIT}; identical to r0/lutnn/tmpl.py lut_inits for k>=6"""
    assert k >= 6
    ns = 1 << (k - 6)
    t = np.asarray(tab_row, dtype=np.int64)
    out = {}
    w = (1 << np.arange(64, dtype=object))
    for b in range(nb):
        bit = (t >> b) & 1
        for s in range(ns):
            seg = bit[s * 64:(s + 1) * 64]
            out[(b, s)] = int(sum(int(x) << i for i, x in enumerate(seg)))
    return out


def neuron_tmpl(name, l, i, k, nb, tab_row):
    init = lut_inits(tab_row, k, nb)
    ns = 1 << (k - 6)
    P = f"t_{l}_{i}"
    v = [f"module {name} (input clk, input [{k-1}:0] a, output reg [{nb-1}:0] q);", f"  wire [{nb-1}:0] t;"]
    for b in range(nb):
        for s in range(ns):
            v.append(f"  wire l{b}_{s};")
            v.append(f'  (* DONT_TOUCH = "true" *) LUT6 #(.INIT(64\'h{init[(b,s)]:016X})) {P}_b{b}_l{s} '
                     f'(.O(l{b}_{s}), .I0(a[0]), .I1(a[1]), .I2(a[2]), .I3(a[3]), .I4(a[4]), .I5(a[5]));')
        blocks, j = [], 0
        while j < ns:
            grp = min(4, ns - j)
            if grp == 1:
                blocks.append(f"l{b}_{j}")
            elif grp == 2:
                v.append(f"  wire m7_{b}_{j};")
                v.append(f'  (* DONT_TOUCH = "true" *) MUXF7 f7_{l}_{i}_b{b}_{j} (.O(m7_{b}_{j}), .I0(l{b}_{j}), .I1(l{b}_{j+1}), .S(a[6]));')
                blocks.append(f"m7_{b}_{j}")
            else:
                v.append(f"  wire m7_{b}_{j}, m7_{b}_{j+2}, m8_{b}_{j};")
                v.append(f'  (* DONT_TOUCH = "true" *) MUXF7 f7_{l}_{i}_b{b}_{j} (.O(m7_{b}_{j}), .I0(l{b}_{j}), .I1(l{b}_{j+1}), .S(a[6]));')
                v.append(f'  (* DONT_TOUCH = "true" *) MUXF7 f7_{l}_{i}_b{b}_{j+2} (.O(m7_{b}_{j+2}), .I0(l{b}_{j+2}), .I1(l{b}_{j+3}), .S(a[6]));')
                v.append(f'  (* DONT_TOUCH = "true" *) MUXF8 f8_{l}_{i}_b{b}_{j} (.O(m8_{b}_{j}), .I0(m7_{b}_{j}), .I1(m7_{b}_{j+2}), .S(a[7]));')
                blocks.append(f"m8_{b}_{j}")
            j += grp
        bit, lvl = 8, 0
        while len(blocks) > 1:
            nxt = []
            for j in range(0, len(blocks), 2):
                if j + 1 < len(blocks):
                    w = f"x{b}_{lvl}_{j//2}"
                    v.append(f"  wire {w}; assign {w} = a[{bit}] ? {blocks[j+1]} : {blocks[j]};")
                    nxt.append(w)
                else:
                    nxt.append(blocks[j])
            blocks = nxt; bit += 1; lvl += 1
        v.append(f"  assign t[{b}] = {blocks[0]};")
    v.append("  always @(posedge clk) q <= t;")
    v.append("endmodule")
    return "\n".join(v) + "\n"


def neuron_rom(name, k, nb, tab_row):
    v = [f"module {name} (input clk, input [{k-1}:0] a, output reg [{nb-1}:0] q);",
         f'  (* rom_style = "distributed" *) reg [{nb-1}:0] t;',
         "  always @* case (a)"]
    for x, val in enumerate(tab_row):
        v.append(f"    {k}'d{x}: t = {nb}'d{int(val)};")
    v += ["    default: t = 0;", "  endcase", "  always @(posedge clk) q <= t;", "endmodule"]
    return "\n".join(v) + "\n"


def top_module(ir):
    nin, nout = n_in_out(ir)
    v = [f"module top (input clk, input [{nin-1}:0] din, output [{nout-1}:0] dout);",
         f"  reg [{nin-1}:0] v0; always @(posedge clk) v0 <= din;"]
    prev = "v0"
    for l, L in enumerate(ir["layers"]):
        n, k = L["src"].shape; nb = L["nb"]
        v.append(f"  wire [{n*nb-1}:0] v{l+1};")
        for i in range(n):
            ad = ", ".join(f"{prev}[{int(s)}]" for s in L["src"][i][::-1])
            v.append(f"  N_{l}_{i} u_{l}_{i} (.clk(clk), .a({{{ad}}}), .q(v{l+1}[{i*nb+nb-1}:{i*nb}]));")
        prev = f"v{l+1}"
    g = ir.get("popcount")
    if g:
        ncls = ir["layers"][-1]["src"].shape[0] // g; w = int(g).bit_length()
        v.append(f"  reg [{ncls*w-1}:0] pc;")
        v.append("  always @(posedge clk) begin")
        for c in range(ncls):
            s = " + ".join(f"{w}'d0 + {prev}[{c*g+j}]" if j == 0 else f"{prev}[{c*g+j}]" for j in range(g))
            v.append(f"    pc[{c*w+w-1}:{c*w}] <= {s};")
        v.append("  end")
        v.append("  assign dout = pc;")
    else:
        v.append(f"  assign dout = {prev};")
    v.append("endmodule")
    return "\n".join(v) + "\n"


def emit_rtl(ir, outdir, mode):
    """mode 'tmpl' or 'trained'. Writes outdir/{top.v,neurons.v}"""
    os.makedirs(outdir, exist_ok=True)
    parts = []
    for l, L in enumerate(ir["layers"]):
        n, k = L["src"].shape
        for i in range(n):
            f = neuron_tmpl if mode == "tmpl" else None
            if mode == "tmpl":
                parts.append(neuron_tmpl(f"N_{l}_{i}", l, i, k, L["nb"], L["tab"][i]))
            else:
                parts.append(neuron_rom(f"N_{l}_{i}", k, L["nb"], L["tab"][i]))
    open(f"{outdir}/neurons.v", "w").write("\n".join(parts))
    open(f"{outdir}/top.v", "w").write(top_module(ir))


def patch_lines(ir):
    out = []
    for l, L in enumerate(ir["layers"]):
        n, k = L["src"].shape
        for i in range(n):
            for (b, s), val in sorted(lut_inits(L["tab"][i], k, L["nb"]).items()):
                out.append(f"t_{l}_{i}_b{b}_l{s} 64'h{val:016X}")
    return "\n".join(out) + "\n"


def tb_text(nin, nout, lat, nvec):
    return f"""`timescale 1ns/1ps
module tb;
  reg clk = 0; always #1.5 clk = ~clk;
  reg [{nin-1}:0] din = 0; wire [{nout-1}:0] dout;
  reg [{nin-1}:0] vin [0:{nvec-1}]; reg [{nout-1}:0] vexp [0:{nvec-1}];
  integer j, mism = 0, cmp = 0; reg [1023:0] fe;
  top dut (.clk(clk), .din(din), .dout(dout));
  initial begin
    $readmemh("in.hex", vin);
    if (!$value$plusargs("EXP=%s", fe)) fe = "exp.hex";
    $readmemh(fe, vexp);
    #300;
    for (j = 0; j < {nvec + lat}; j = j + 1) begin
      @(negedge clk);
      if (j >= {lat}) begin
        cmp = cmp + 1;
        if (dout !== vexp[j-{lat}]) begin mism = mism + 1; if (mism <= 5) $display("MISMATCH vec=%0d got=%h want=%h", j-{lat}, dout, vexp[j-{lat}]); end
      end
      din = (j < {nvec}) ? vin[j] : 0;
    end
    $display("RESULT compared=%0d mismatches=%0d", cmp, mism);
    $finish;
  end
endmodule
"""


def prune(m):
    """Remove neurons that cannot reach the outputs (connectivity is fixed at template time, so a template would not instantiate them either).
    Returns a new IR with identical outputs; remaps src indices of the following layer."""
    L = m["layers"]; live = [None] * len(L)
    live[-1] = np.ones(L[-1]["src"].shape[0], dtype=bool)
    for l in range(len(L) - 1, 0, -1):
        nbp = L[l - 1]["nb"]; n_prev = L[l - 1]["src"].shape[0]
        used = np.zeros(n_prev, dtype=bool)
        used[np.unique(L[l]["src"][live[l]] // nbp)] = True
        live[l - 1] = used
    new = dict(m); new["layers"] = []
    for l, X in enumerate(L):
        src = X["src"][live[l]]
        if l > 0:
            nbp = L[l - 1]["nb"]; pos = np.cumsum(live[l - 1]) - 1          # old neuron -> new position
            src = pos[src // nbp] * nbp + src % nbp
        new["layers"].append(dict(src=src, tab=X["tab"][live[l]], nb=X["nb"]))
    return new
