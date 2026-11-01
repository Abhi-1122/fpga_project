#!/usr/bin/env python3
"""mk_kanele.py <gen_kanele_dir> <model_dir> <nrand> <nreal>: build the model dir for the KANELE row.
trained/ = original KANELE RTL (xpm ROMs from memA) ; tmpl/ = template RTL with dense random (Brand) contents ; patch.txt -> A.
Both get the same wrapper: top = input register + kan_core (so I/O registering = Checkpoint-1 wrapper)."""
import sys, os, shutil, glob, re, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jsc, kanele as K, ir
g, out, nrand, nreal = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
spec = sys.argv[5] if len(sys.argv) > 5 else "openml"; IWd = K.SPEC[spec]["IW"]; NIN = 16 * IWd
if os.path.exists(out): shutil.rmtree(out)
os.makedirs(out + "/trained"); os.makedirs(out + "/tmpl")
wrap = """module top (input clk, input [%d:0] din, output [29:0] dout);
  reg [%d:0] r; always @(posedge clk) r <= din;
  kan_core c (.clk(clk), .din_flat(r), .dout_flat(dout));
endmodule
""" % (NIN - 1, NIN - 1)
def rename(src, dst):
    s = open(src).read()
    s = s.replace("entity top is", "entity kan_core is").replace("architecture rtl of top is", "architecture rtl of kan_core is")
    open(dst, "w").write(s)
for f in glob.glob(f"{g}/orig/*.vhd"):
    b = os.path.basename(f)
    if b == "top.vhd": rename(f, f"{out}/trained/kan_core.vhd")
    else: shutil.copy(f, f"{out}/trained/{b}")
for f in glob.glob(f"{g}/orig/memA/*.mem"): shutil.copy(f, f"{out}/trained/")
open(f"{out}/trained/wrap.v", "w").write(wrap)
# template: dense random contents (Brand) -> retarget script semantics
os.system(f"cd {os.path.dirname(os.path.abspath(__file__))} && /usr/bin/python3.12 ../../template/retarget.py {g} Brand > /dev/null")
for f in glob.glob(f"{g}/tmpl_Brand/*.vhd"):
    b = os.path.basename(f)
    if b == "top.vhd": rename(f, f"{out}/tmpl/kan_core.vhd")
    else: shutil.copy(f, f"{out}/tmpl/{b}")
open(f"{out}/tmpl/wrap.v", "w").write(wrap)
shutil.copy(f"{g}/patch_A.txt", f"{out}/patch.txt")
# vectors + golden
_, _, _, _, Xte, yte = jsc.load()
rng = np.random.RandomState(2026)
rnd = rng.randint(0, 1 << IWd, size=(nrand, 16))
codes = rnd
if spec == "openml":     # real OpenML test inputs (CERNBox model: different dataset, random vectors only)
    codes = np.concatenate([rnd, K.input_quant(Xte[rng.choice(len(Xte), nreal, replace=False)])])
TA, TB = K.load_tables(f"{g}/orig/memA", spec), K.load_tables(f"{g}/orig/memBrand", spec)
oA, oB = K.golden_codes(TA, codes, spec), K.golden_codes(TB, codes, spec)
hx = lambda ws, nh: "\n".join(("%0" + str(nh) + "x") % w for w in ws) + "\n"
open(f"{out}/in.hex", "w").write(hx(K.pack_in(codes, IWd), NIN // 4))
open(f"{out}/exp.hex", "w").write(hx(K.pack_out(oA), 8))
open(f"{out}/exp_tmpl.hex", "w").write(hx(K.pack_out(oB), 8))
LAT = 8   # input register + 7-stage KANELE core (R1 latency confirmation)
open(f"{out}/tb.v", "w").write(ir.tb_text(NIN, 30, LAT, len(codes)))
print("vectors", len(codes), "distinct outputs A", len({tuple(r) for r in oA}), "B", len({tuple(r) for r in oB}),
      "A!=B on", int((oA != oB).any(1).sum()))
