#!/usr/bin/env python3
"""mk_L_inputs.py <outdir> : everything content-dependent for architecture L, from L/arch.json and families/simplified/ir.py.
 outdir/rtl/{top.v,neurons.v}   template RTL, dense random contents 'Brand' (seed BRAND_SEED)
 outdir/patch_<set>.txt         INIT patch files ("t_l_i_bB_lS 64'hXXXX", cell order = ir.patch_lines order)
 outdir/runs/                   Vivado run list (manifest.txt, run_<name>.txt) for learn.tcl: training sets and held-out sets
 outdir/in.hex in.bin           65,536 random 48-bit inputs (3-bit codes of 16 features), 128-bit words as in hw/gen_io.py
 outdir/expected_<Brand|A>.bin  golden outputs (uint32 LE, 20-bit result) from ir.golden_bits
Sets (INIT level, 64-bit value per cell):
  training (learn the map):  Z, C00..C21 (binary-code runs), O, S50, S90, Rnd3, S1  (as bitpatch/genruns.py)
  held-out (never read by learn.py): HA (random IR content set, seed 2002 = card 'A'), HB (random IR set, seed 2003), HC (random IR set, seed 2004),
      V1 (30% of cells all-ones, rest Brand), V2 (cell-wise pick from {0, ones, HA, Brand}), V3 (half-word patterns), V4 (HA with 40% Brand),
      H20 (20% of the cells zeroed)   [V1..V4 follow bitpatch/genvalid.py, H20 follows genruns.py]"""
import sys, os, json, random, hashlib
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'families', 'simplified'))
import ir as IR
BRAND_SEED = 1101; HELD_SEEDS = {'HA': 2002, 'HB': 2003, 'HC': 2004}
M = (1 << 64) - 1

def arch_ir():
    a = json.load(open(os.path.join(HERE, 'L', 'arch.json')))
    layers = [dict(src=np.array(s, dtype=np.int64), tab=np.zeros((len(s), 1 << len(s[0])), dtype=np.int64), nb=nb) for s, nb in zip(a['src'], a['layer_nb'])]
    return dict(nin=a['nin_bits'], layers=layers, popcount=None), a

def parse(text):
    r = [l.split() for l in text.splitlines() if l.strip()]
    return [x[0] for x in r], [int(x[1].split('h')[1], 16) for x in r]

def write_set(path, cells, vals):
    with open(path, 'w') as f:
        for c, x in zip(cells, vals): f.write("%s 64'h%016X\n" % (c, x))

def main(out):
    ir0, a = arch_ir()
    os.makedirs(out + '/runs', exist_ok=True)
    brand = IR.random_like(ir0, BRAND_SEED)
    IR.emit_rtl(brand, out + '/rtl', 'tmpl')
    cells, B = parse(IR.patch_lines(brand))
    sets = {'Brand': B}
    irs = {'Brand': brand}
    for n, sd in HELD_SEEDS.items():
        irs[n] = IR.random_like(ir0, sd); c2, v = parse(IR.patch_lines(irs[n])); assert c2 == cells; sets[n] = v
    A = sets['HA']; N = len(cells)
    def zeroed(base, frac, seed):
        r = random.Random(seed); return [0 if r.random() < frac else x for x in base]
    train = {}
    nb = (N * 64).bit_length()
    train['Z'] = [0] * N
    for k in range(nb):
        v = []
        for c in range(N):
            x = 0
            for b in range(64):
                if ((c * 64 + b + 1) >> k) & 1: x |= 1 << b
            v.append(x)
        train['C%02d' % k] = v
    train['O'] = [M] * N
    train['S50'] = zeroed(B, .5, 101); train['S90'] = zeroed(B, .9, 102)
    r = random.Random(103); train['Rnd3'] = [r.getrandbits(64) for _ in range(N)]
    train['S1'] = [0] + B[1:]
    rng = random.Random(20261031)
    held = {n: sets[n] for n in ('HA', 'HB', 'HC')}
    held['V1'] = [M if rng.random() < .3 else b for b in B]
    held['V2'] = [rng.choice([0, M, a_, b]) for a_, b in zip(A, B)]
    held['V3'] = [rng.choice([0xFFFF0000FFFF0000, 0x0000FFFF0000FFFF, 0xFFFFFFFF00000000, 0x00000000FFFFFFFF, 0xFFFFFFFFFFFF0000, 0x5555555555555555]) for _ in cells]
    held['V4'] = [b if rng.random() < .4 else a_ for a_, b in zip(A, B)]
    held['H20'] = zeroed(B, .2, 777)
    write_set(out + '/patch_Brand.txt', cells, B)
    write_set(out + '/patch_A.txt', cells, A)       # 'A' = HA, also the cell-order file learn.py reads
    for n, v in held.items(): write_set(out + '/patch_%s.txt' % n, cells, v)
    with open(out + '/runs/manifest_train.txt', 'w') as m:
        m.write('T0 base\n')
        for n, v in train.items():
            m.write('%s train\n' % n); write_set(out + '/runs/run_%s.txt' % n, cells, v)
    with open(out + '/runs/manifest_held.txt', 'w') as m:
        for n, v in held.items():
            m.write('%s heldout\n' % n); write_set(out + '/runs/run_%s.txt' % n, cells, v)
    # run_Brand.txt is needed by learn.tcl only for the (optional) difference-bitstream test of A6
    write_set(out + '/runs/run_Brand.txt', cells, B)
    # inputs and golden outputs
    r = random.Random(1); nin = ir0['nin']
    vals = [r.getrandbits(nin) for _ in range(65536)]
    open(out + '/in.hex', 'w').write(''.join('%032x\n' % v for v in vals))
    open(out + '/in.bin', 'wb').write(b''.join(v.to_bytes(16, 'little') for v in vals))
    bits = ((np.array(vals, dtype=np.uint64)[:, None] >> np.arange(nin, dtype=np.uint64)) & 1).astype(np.uint8)
    for tag in ('Brand', 'HA', 'HB'):
        ob = IR.golden_bits(irs[tag], bits); w = (ob.astype(np.uint32) << np.arange(ob.shape[1], dtype=np.uint32)).sum(1).astype('<u4')
        open(out + '/expected_%s.bin' % ('A' if tag == 'HA' else tag), 'wb').write(w.tobytes())
    info = dict(brand_seed=BRAND_SEED, held_seeds=HELD_SEEDS, cells=N, logical_bits=N * 64, code_runs=nb, train=list(train), held=list(held),
                src_sha256=a['src_sha256'], patch_sha256_16={n: hashlib.sha256(open(out + '/patch_%s.txt' % n, 'rb').read()).hexdigest()[:16] for n in ['Brand', 'A'] + [h for h in held if h != 'HA']})
    json.dump(info, open(out + '/sets.json', 'w'), indent=1); print(json.dumps(info))

if __name__ == '__main__':
    main(sys.argv[1])
