#!/usr/bin/env python3
"""Step 1: two tables (6-bit, 8-bit address, 4-bit data). A = initial contents, B = patched contents."""
import os, random, sys
from tmpl import *
out = sys.argv[1] if len(sys.argv) > 1 else "gen"
os.makedirs(out, exist_ok=True)
specs = [("t6", 6, 4), ("t8", 8, 4)]
rng = random.Random(1)
A = {nm: rand_table(k, n, rng) for nm, k, n in specs}
B = {nm: rand_table(k, n, rng) for nm, k, n in specs}
# edge cases in B: all-zero table would be optimised away by normal synthesis
B["t6"] = [0] * 64
open(f"{out}/template.v", "w").write("\n".join(table_module(nm, k, n, A[nm]) for nm, k, n in specs) + "\n" + top_module(specs))
open(f"{out}/plain_B.v", "w").write("\n".join(plain_module(nm, k, n, B[nm]) for nm, k, n in specs) + "\n" + top_module(specs))
open(f"{out}/tb.v", "w").write(testbench(specs))
for tag, T in (("A", A), ("B", B)):
    open(f"{out}/patch_{tag}.tcl", "w").write("".join(patch_tcl(nm, T[nm], k, n) for nm, k, n in specs))
    for nm, k, n in specs:
        open(f"{out}/ref_{tag}_{nm}.hex", "w").write(hexfile(T[nm], n))
print("ok", out)
