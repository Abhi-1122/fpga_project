#!/usr/bin/env python3
"""mk_model.py <ir.npz> <model_dir> [nrand=10000]: trained/ and tmpl/ RTL, patch.txt, test vectors and golden outputs for one IR model.
template = same wiring with dense random table contents (seeded), patched to the trained contents."""
import sys, os, shutil, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ir as IR

def load_ir(p):
    z = np.load(p); nl = len(z["nb"])
    return dict(nin=int(z["nin"]), popcount=(None if int(z["popcount"]) < 0 else int(z["popcount"])),
                layers=[dict(src=z[f"src{l}"], tab=z[f"tab{l}"].astype(np.int64), nb=int(z["nb"][l])) for l in range(nl)]), z["real_bits"]

def main():
    p, out = sys.argv[1], sys.argv[2]; nrand = int(sys.argv[3]) if len(sys.argv) > 3 else 10000
    m, real = load_ir(p)
    full = m
    m = IR.prune(m)             # same outputs; dead neurons removed in BOTH netlists
    rnd_ir = IR.random_like(m, seed=7)
    if os.path.exists(out): shutil.rmtree(out)
    IR.emit_rtl(m, out + "/trained", "trained"); IR.emit_rtl(rnd_ir, out + "/tmpl", "tmpl")
    open(out + "/patch.txt", "w").write(IR.patch_lines(m))
    nin, nout = IR.n_in_out(m)
    rng = np.random.RandomState(2026)
    bits = np.concatenate([rng.randint(0, 2, size=(nrand, nin)).astype(np.uint8), real.astype(np.uint8)])
    oA, oB = IR.golden_bits(m, bits), IR.golden_bits(rnd_ir, bits)
    assert (IR.golden_bits(full, bits) == oA).all(), 'pruning changed the function'
    for fn, arr in (("in.hex", bits), ("exp.hex", oA), ("exp_tmpl.hex", oB)):
        open(f"{out}/{fn}", "w").write("\n".join(IR.pack_hex(arr)) + "\n")
    lat = IR.latency(m)
    open(out + "/tb.v", "w").write(IR.tb_text(nin, nout, lat, len(bits)))
    ncells = sum(L["tab"].shape[0] * L["nb"] * (1 << (L["src"].shape[1] - 6)) for L in m["layers"])
    print(f"{out}: nin={nin} nout={nout} lat={lat} vectors={len(bits)} distinct_out trained={len({r.tobytes() for r in oA})} "
          f"tmpl={len({r.tobytes() for r in oB})} differ={int((oA != oB).any(1).sum())} table_LUT6={ncells} neurons {sum(L['src'].shape[0] for L in full['layers'])}->{sum(L['src'].shape[0] for L in m['layers'])}")

if __name__ == "__main__":
    main()
