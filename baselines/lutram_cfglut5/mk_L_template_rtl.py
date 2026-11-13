#!/usr/bin/env python3
"""mk_L_template_rtl.py <outdir>: R2 template RTL (ir.emit_rtl mode tmpl, explicit LUT6/MUXF, dense random contents seed 101) of architecture L, for the template reference build."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rtwlib as W, ir as IR
A, _, _ = W.load_model("L")
IR.emit_rtl(A, sys.argv[1] + "/tmpl", "tmpl")
print("L template RTL written;", sum(L["tab"].shape[0] * L["nb"] * (1 << (L["src"].shape[1] - 6)) for L in A["layers"]), "table LUT6")
