#!/usr/bin/env python3
"""genruns.py <patch_dir> <out_dir> <nbits>
Writes the Vivado run list for learning/validating the INIT -> bitstream map of one template.
Cell order = line order of patch_A.txt.  Files: manifest.txt (name, class) and run_<name>.txt ("cell 64'hXXXX").
Classes: base (template as built), train (used to learn the map / compressor), heldout (never used for learning).
Code runs: cell c, logical bit b -> code = c*64+b+1 ; run Ck sets that bit to bit k of the code (nbits runs).
"""
import os, random, sys

pdir, odir, nb = sys.argv[1], sys.argv[2], int(sys.argv[3])
os.makedirs(odir, exist_ok=True)
def load(n):
    r = [l.split() for l in open(os.path.join(pdir, 'patch_%s.txt' % n)) if l.strip()]
    return [x[0] for x in r], [int(x[1].split('h')[1], 16) for x in r]
cells, A = load('A')
for n in ('Brand', 'Bpert', 'Brand2'):
    if os.path.exists(os.path.join(pdir, 'patch_%s.txt' % n)): assert load(n)[0] == cells
N = len(cells); M = (1 << 64) - 1
runs = []   # (name, class, values or None)
runs.append(('T0', 'base', None))
runs.append(('Z', 'train', [0] * N))
for k in range(nb):
    v = []
    for c in range(N):
        x = 0
        for b in range(64):
            if ((c * 64 + b + 1) >> k) & 1: x |= 1 << b
        v.append(x)
    runs.append(('C%02d' % k, 'train', v))
runs.append(('O', 'train', [M] * N))
Brand = load('Brand')[1]
def zeroed(base, frac, seed):
    r = random.Random(seed); return [0 if r.random() < frac else x for x in base]
runs.append(('S50', 'train', zeroed(Brand, .5, 101)))
runs.append(('S90', 'train', zeroed(Brand, .9, 102)))
r = random.Random(103); runs.append(('Rnd3', 'train', [r.getrandbits(64) for _ in range(N)]))
runs.append(('S1', 'train', [0] + Brand[1:]))
runs.append(('A', 'heldout', A))
runs.append(('Brand', 'heldout', Brand))
runs.append(('Bpert', 'heldout', load('Bpert')[1]))
if os.path.exists(os.path.join(pdir, 'patch_Brand2.txt')): runs.append(('Brand2', 'heldout', load('Brand2')[1]))
runs.append(('H20', 'heldout', zeroed(Brand, .2, 777)))
with open(os.path.join(odir, 'manifest.txt'), 'w') as m:
    for n, cl, v in runs:
        m.write('%s %s\n' % (n, cl))
        if v is not None:
            with open(os.path.join(odir, 'run_%s.txt' % n), 'w') as f:
                for c, x in zip(cells, v): f.write("%s 64'h%016X\n" % (c, x))
print(len(runs), 'runs,', N, 'cells')
