#!/usr/bin/env python3
"""selftest.py: (1) LUTRAM write words, replayed into per-neuron memories (P = 1, 3, 7), rebuild exactly the IR tables;
(2) CFGLUT5 load words, replayed into a Python model of the documented shift chain (data <= {data[30:0], CDI}, one chain per neuron,
shared CE, zero front padding), rebuild exactly the IR tables incl. the shorter last-layer chains; (3) generated modules contain the expected
primitive counts. usage: selftest.py [model ...]   (default poly_w6 dwn_md1 L)"""
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_ram64m8 as GR, rtwlib as W, gen_lutram as GL, gen_cfglut as GC, ir as IR, numpy as np

for name in (sys.argv[1:] or ["poly_w6", "dwn_md1", "L"]):
    A, B, _ = W.load_model(name); ns = W.neurons(A)
    for P in (1, 3, 7):
        words, ww = GL.write_words(A, P); _, sw, aw, dw, pw = GL.layout(A, P)
        mem = {}
        for w in words:
            for p in range(P):
                f = (w >> (p * pw)) & ((1 << pw) - 1)
                if f & 1:
                    sel, addr, dat = (f >> 1) & ((1 << sw) - 1), (f >> (1 + sw)) & ((1 << aw) - 1), f >> (1 + sw + aw)
                    key = (sel * P + p, addr); assert key not in mem; mem[key] = dat       # neuron g = sel*P + p
        for g, (l, i, k, nb) in enumerate(ns):
            assert all(mem[(g, a)] == A["layers"][l]["tab"][i][a] for a in range(1 << k)), (name, P, g)
        assert len(mem) == sum(1 << k for *_, k, nb in ns)
    words, ww = GR.write_words(A); gw = GR.gwidth(A); G = GR.groups(A); mem = {}
    for w in words:
        assert w & 1
        g, r, d = (w >> 1) & ((1 << gw) - 1), (w >> (1 + gw)) & 63, w >> (7 + gw)
        assert (g, r) not in mem; mem[(g, r)] = d
    assert len(mem) == 64 * len(G)
    tabs = {(l, i): np.zeros(1 << L["src"].shape[1], dtype=np.int64) for l, L in enumerate(A["layers"]) for i in range(L["src"].shape[0])}
    seen = set()
    for gi, grp in enumerate(G):             # slice (l,i,c): c = b*2^(k-6)+j holds entries 64j..64j+63 of bit b, row r = entry[5:0]; slot p of the group = data bit p
        assert len(grp) <= 7
        for p, (l, i, c) in enumerate(grp):
            assert (l, i, c) not in seen; seen.add((l, i, c))
            k = A["layers"][l]["src"].shape[1]; b, j = divmod(c, 1 << (k - 6))
            for r in range(64): tabs[(l, i)][64 * j + r] |= ((mem[(gi, r)] >> p) & 1) << b
    assert len(seen) == sum(nb << (k - 6) for *_, k, nb in ns)
    for (l, i), t in tabs.items(): assert (t == A["layers"][l]["tab"][i]).all(), (name, "ram64m8", l, i)
    full = sum(len(g) for g in G) / (7 * len(G)); assert full > 0.9 or name == "poly_w6", (name, full)
    top = GR.top_text(A); assert top.count("RAM64M8 ram_") == len(G) and top.count(".DIH(1'b0)") == len(G)
    words, ww = GC.load_words(A)
    sr = [[0] * (32 * (nb << (k - 5))) for *_, k, nb in ns]            # chain g: list of bits, index 0 = head leaf bit0 ... model as a 32L-bit register
    reg = [0] * len(ns)                                                  # python ints, bit (32c + x) = INIT bit x of leaf c
    for w in words:
        assert w & 1
        for g, (l, i, k, nb) in enumerate(ns):
            L32 = 32 * (nb << (k - 5))
            reg[g] = ((reg[g] << 1) | ((w >> (1 + g)) & 1)) & ((1 << L32) - 1)    # leaves concatenated: leaf c = bits [32c..32c+31] with the tail at the top
    for g, (l, i, k, nb) in enumerate(ns):
        nl = nb << (k - 5)
        # chain order: head = leaf 0 shifts into leaf 1 ...; in the concatenation the head is the LOW word, so leaf c sits at bits [32c, 32c+32)
        got = [(reg[g] >> (32 * c)) & 0xFFFFFFFF for c in range(nl)]
        assert got == GC.leaf_inits(A["layers"][l]["tab"][i], k, nb), (name, "cfglut chain", g)
        # and the leaf INITs decode back to the table
        t = np.zeros(1 << k, dtype=np.int64)
        for b in range(nb):
            for j in range(1 << (k - 5)):
                for x in range(32): t[j * 32 + x] |= ((got[b * (1 << (k - 5)) + j] >> x) & 1) << b
        assert (t == A["layers"][l]["tab"][i]).all()
    # primitive counts in the generated text
    for (k, nb) in {(k, nb) for *_, k, nb in ns}:
        txt = GC.neuron_module(k, nb)
        assert txt.count("CFGLUT5 ") == nb << (k - 5), (k, nb)
    top = GC.top_text(A)
    assert len(re.findall(r"CF_\d+_\d+ u_", top)) == len(ns) and top.count(".cdi(cdi_r[") == len(ns)
    top = GL.top_text(A, 3)
    assert len(re.findall(r"RW_\d+_\d+ #\(\.ID\(\d+\)\) u_", top)) == len(ns)
    print(name, "selftest OK:", len(ns), "neurons; LUTRAM replay P=1,3,7, RAM64M8 cross-neuron group replay and CFGLUT5 chain replay rebuild the IR tables")
