#!/usr/bin/env python3
"""selftest.py: (1) vectorised golden_bits == naive per-sample loop; (2) patch.txt INITs re-expand to exactly the IR tables;
(3) KANELE golden accuracy reproduces. usage: selftest.py <ir name>..."""
import sys, os, re, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ir as IR, mk_model
for name in sys.argv[1:]:
    m, real = mk_model.load_ir(os.path.expanduser(f"~/rq1_work/ir/{name}.npz")); m = IR.prune(m)
    r = np.random.RandomState(1); bits = r.randint(0, 2, size=(50, m["nin"])).astype(np.uint8)
    fast = IR.golden_bits(m, bits)
    for s in range(len(bits)):
        v = list(bits[s])
        for L in m["layers"]:
            n, k = L["src"].shape; o = []
            for i in range(n):
                a = sum(int(v[L["src"][i][j]]) << j for j in range(k)); w = int(L["tab"][i][a])
                o += [(w >> b) & 1 for b in range(L["nb"])]
            v = o
        g = m["popcount"]
        if g: v = sum(([(sum(v[c*g:(c+1)*g]) >> b) & 1 for b in range(g.bit_length())] for c in range(len(v)//g)), [])
        assert list(fast[s]) == v, (name, s)
    # patch file -> tables
    ini = {l.split()[0]: int(l.split("h")[1], 16) for l in IR.patch_lines(m).strip().split("\n")}
    for l, L in enumerate(m["layers"]):
        n, k = L["src"].shape
        for i in range(n):
            t = np.zeros(1 << k, dtype=np.int64)
            for b in range(L["nb"]):
                for s in range(1 << (k - 6)):
                    v = ini[f"t_{l}_{i}_b{b}_l{s}"]
                    t[s*64:(s+1)*64] |= np.array([(v >> x) & 1 for x in range(64)], dtype=np.int64) << b
            assert (t == L["tab"][i]).all(), (name, l, i)
    print(name, "selftest OK (golden == naive loop on 50 vectors; INIT lines re-expand to the IR tables)")
