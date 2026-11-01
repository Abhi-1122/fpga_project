#!/usr/bin/env python3
"""B1 width sweep: one table (k addr bits, n=8 data bits) as template vs normal synthesis, 3 content kinds.
Also 'real' = actual KANELÉ tables for k=6/7/8 (10 tables each)."""
import os, sys, random, glob, re
from tmpl import *
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
rng = random.Random(5)
jobs = []
def emit(name, k, n, table):
    open(f"{out}/{name}_plain.v", "w").write(plain_module("top", k, n, table))
    open(f"{out}/{name}_tmpl.v", "w").write(table_module("top", k, n, table))
    jobs.append(name)
for k in range(4, 13):
    emit(f"rand_k{k}", k, 8, rand_table(k, 8, rng))
    emit(f"smooth_k{k}", k, 8, smooth_table(k, 8, rng))
base = "/tmp/claude-1000/-home-abhishekg-Documents-FPGA-Proj/cf6b47f1-32df-4e85-8f23-5b6c2b7557c2/scratchpad/kanele/benchmarks"
real = [("JSC_OpenML/models/official", 0, 6, 7), ("JSC_OpenML/models/official", 1, 7, 6), ("JSC_CERNBox/models/20250920_175126", 0, 8, 8)]
for d, L, k, n in real:
    fs = sorted(glob.glob(f"{base}/{d}/firmware/mem/lut_{L}_*.mem"))[:10]
    for idx, p in enumerate(fs):
        vals = [int(x, 16) & ((1 << n) - 1) for x in open(p).read().split()]
        assert len(vals) == 1 << k
        emit(f"real_k{k}_{idx}", k, n, vals)
open(f"{out}/jobs.txt", "w").write("\n".join(jobs) + "\n")
print(len(jobs), "table jobs ->", 2 * len(jobs), "synth runs")
