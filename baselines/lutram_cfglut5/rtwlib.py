"""Shared pieces of the runtime-writable generators (gen_lutram.py, gen_cfglut.py).
The top level is families/simplified/ir.py top_module(ir) with its instance lines rewritten, so wiring, input register, per-neuron output
register, popcount and output format are the R2 ones by construction; only the table implementation differs."""
import sys, os, re, json, hashlib, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "families", "simplified"))
import ir as IR, mk_model

IRDIR = os.path.expanduser("~/rq1_work/ir")          # R2 trained IR files (regenerable with families/simplified/train_fams.py)
ARCH = os.path.join(HERE, "..", "..", "bitpatch", "L", "arch.json")


def clog2(n): return max(1, (int(n) - 1).bit_length())


def load_model(name):
    """-> (ir A pruned, ir B, real_bits or None, tag). Content sets: A, B.
    R2 models: A = trained tables (pruned), B = ir.random_like(A, 7) (the R2 template contents).
    L: A, B = random_like(arch, 101 / 102) (content-independent netlist, no trained L yet)."""
    if name == "L":
        a = json.load(open(ARCH))
        arch = dict(nin=a["nin_bits"], popcount=None, layers=[
            dict(src=np.array(s, dtype=np.int64), tab=np.zeros((len(s), 1 << len(s[0])), dtype=np.int64), nb=nb) for s, nb in zip(a["src"], a["layer_nb"])])
        return IR.random_like(arch, 101), IR.random_like(arch, 102), None
    m, real = mk_model.load_ir(f"{IRDIR}/{name}.npz")
    m = IR.prune(m)
    return m, IR.random_like(m, 7), real


def neurons(ir):
    """flat list (layer, index, k, nb) in top_module order"""
    return [(l, i, L["src"].shape[1], L["nb"]) for l, L in enumerate(ir["layers"]) for i in range(L["src"].shape[0])]


def rewrite_top(ir, extra_ports, extra_decl, inst):
    """inst(g, l, i, k, nb) -> (module_name_with_params, extra_connections) for the g-th neuron."""
    out, g = [], 0
    ns = {(l, i): (g, k, nb) for g, (l, i, k, nb) in enumerate(neurons(ir))}
    for line in IR.top_module(ir).split("\n"):
        m = re.match(r"\s*N_(\d+)_(\d+) (u_\d+_\d+) \((.*)\);$", line)
        if m:
            l, i = int(m[1]), int(m[2]); g, k, nb = ns[(l, i)]
            mod, conn = inst(g, l, i, k, nb)
            line = f"  {mod} {m[3]} ({m[4]}, {conn});"
        elif line.startswith("module top"):
            line = line.replace(");", ", " + extra_ports + ");")
        elif line.startswith("  reg [") and "v0" in line:
            line = extra_decl + "\n" + line
        out.append(line)
    return "\n".join(out)


def mux_tree(v, b, ns, b0, leaf):
    """append to v the mux tree over ns leaf outputs `{leaf}{b}_{j}`: MUXF7 (a[b0]), MUXF8 (a[b0+1]) on groups of 4, then LUT muxes on a[b0+2..]; returns the final signal.
    Same structure as ir.neuron_tmpl (b0 = 6 for 64-entry leaves) and gen_cfglut (b0 = 5 for 32-entry leaves)."""
    blocks, j = [], 0
    while j < ns:
        grp = min(4, ns - j)
        if grp == 1: blocks.append(f"{leaf}{b}_{j}")
        elif grp == 2:
            v.append(f"  wire m7_{b}_{j}; MUXF7 f7_{b}_{j} (.O(m7_{b}_{j}), .I0({leaf}{b}_{j}), .I1({leaf}{b}_{j+1}), .S(a[{b0}]));"); blocks.append(f"m7_{b}_{j}")
        else:
            v.append(f"  wire m7_{b}_{j}, m7_{b}_{j+2}, m8_{b}_{j};")
            v.append(f"  MUXF7 f7_{b}_{j} (.O(m7_{b}_{j}), .I0({leaf}{b}_{j}), .I1({leaf}{b}_{j+1}), .S(a[{b0}]));")
            v.append(f"  MUXF7 f7_{b}_{j+2} (.O(m7_{b}_{j+2}), .I0({leaf}{b}_{j+2}), .I1({leaf}{b}_{j+3}), .S(a[{b0}]));")
            v.append(f"  MUXF8 f8_{b}_{j} (.O(m8_{b}_{j}), .I0(m7_{b}_{j}), .I1(m7_{b}_{j+2}), .S(a[{b0+1}]));"); blocks.append(f"m8_{b}_{j}")
        j += grp
    bit, lvl = b0 + 2, 0
    while len(blocks) > 1:
        nxt = []
        for j in range(0, len(blocks), 2):
            if j + 1 < len(blocks):
                x = f"x{b}_{lvl}_{j//2}"; v.append(f"  wire {x}; assign {x} = a[{bit}] ? {blocks[j+1]} : {blocks[j]};"); nxt.append(x)
            else: nxt.append(blocks[j])
        blocks = nxt; bit += 1; lvl += 1
    return blocks

def hexw(v, bits): return ("%0" + str((bits + 3) // 4) + "x") % v


def write_common(ir_a, ir_b, real, out, nrand):
    """in.hex / expA.hex / expB.hex (same vector recipe as families/simplified/mk_model.py: seed 2026, nrand random + real test codes)"""
    nin, nout = IR.n_in_out(ir_a)
    rng = np.random.RandomState(2026)
    bits = rng.randint(0, 2, size=(nrand, nin)).astype(np.uint8)
    if real is not None: bits = np.concatenate([bits, real.astype(np.uint8)])
    for fn, arr in (("in.hex", bits), ("expA.hex", IR.golden_bits(ir_a, bits)), ("expB.hex", IR.golden_bits(ir_b, bits))):
        open(f"{out}/{fn}", "w").write("\n".join(IR.pack_hex(arr)) + "\n")
    return nin, nout, len(bits)


def tb_text(nin, nout, lat, nv, ctl_decl, port_map, apply, ww, nw, label_note=""):
    """Testbench: load A, run vs golden A, run vs golden B (negative control), load B, run vs B, run vs A (second negative control).
    ctl_decl: declarations of the control regs; port_map: extra .port(sig) connections; apply: statements setting the control regs from `w`;
    ww: bits per load word; nw: words per load (the load file wA.hex / wB.hex)."""
    return f"""`timescale 1ns/1ps
module tb;
  reg clk = 0; always #1.5 clk = ~clk;
  reg [{nin-1}:0] din = 0; wire [{nout-1}:0] dout;
{ctl_decl}
  reg [{nin-1}:0] vin [0:{nv-1}]; reg [{nout-1}:0] ea [0:{nv-1}]; reg [{nout-1}:0] eb [0:{nv-1}];
  reg [{ww-1}:0] wa [0:{nw-1}]; reg [{ww-1}:0] wb [0:{nw-1}]; reg [{ww-1}:0] w;
  top dut (.clk(clk), .din(din), .dout(dout), {port_map});
  task load(input b); integer j; begin
    for (j = 0; j < {nw}; j = j + 1) begin
      @(negedge clk); w = b ? wb[j] : wa[j];
{apply}
    end
    @(negedge clk); w = 0; {apply.replace(chr(10), " ")} repeat (8) @(negedge clk);
  end endtask
  task run(input b, input [255:0] label); integer j, mism, cmp; reg [{nout-1}:0] e; begin
    mism = 0; cmp = 0;
    for (j = 0; j < {nv + lat}; j = j + 1) begin
      @(negedge clk);
      if (j >= {lat}) begin
        cmp = cmp + 1; e = b ? eb[j-{lat}] : ea[j-{lat}];
        if (dout !== e) mism = mism + 1;
      end
      din = (j < {nv}) ? vin[j] : 0;
    end
    $display("RESULT %0s compared=%0d mismatches=%0d", label, cmp, mism);
  end endtask
  initial begin
    $readmemh("in.hex", vin); $readmemh("expA.hex", ea); $readmemh("expB.hex", eb);
    $readmemh("wA.hex", wa); $readmemh("wB.hex", wb);
    w = 0; {apply.replace(chr(10), " ")}
    #300;
    load(0); run(0, "A_loaded_vs_goldenA");
    run(1, "A_loaded_vs_goldenB_negctl");
    load(1); run(1, "B_loaded_vs_goldenB");
    run(0, "B_loaded_vs_goldenA_negctl");
    $finish;
  end
endmodule
"""
