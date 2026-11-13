#!/usr/bin/env python3
"""table_stats.py <ir name>...: content statistics of the table output bits (why synthesis can shrink trained tables): constant bits, support size.
Writes results/table_stats.csv"""
import sys, os, csv, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mk_model, ir as IR
def support(f, k):
    t = f.reshape((2,) * k)                       # axis k-1-j = address bit j
    s = 0
    for ax in range(k):
        a = np.take(t, 0, axis=ax); b = np.take(t, 1, axis=ax)
        if not np.array_equal(a, b): s += 1
    return s
rows = []
for name in sys.argv[1:]:
    m, _ = mk_model.load_ir(os.path.expanduser(f"~/rq1_work/ir/{name}.npz")); m = IR.prune(m)
    sup = []; k0 = 0
    for L in m["layers"]:
        n, k = L["src"].shape; k0 = max(k0, k)
        for i in range(n):
            for b in range(L["nb"]):
                sup.append((support(((L["tab"][i] >> b) & 1).astype(np.uint8), k), k))
    s = np.array([x[0] for x in sup]); K = np.array([x[1] for x in sup])
    rows.append(dict(model=name, k=k0, table_bits=len(s), const_frac=round(float((s == 0).mean()), 3), support_le5_frac=round(float((s <= 5).mean()), 3),
                     full_support_frac=round(float((s == K).mean()), 3), mean_support=round(float(s.mean()), 2)))
    print(rows[-1])
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results/table_stats.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
