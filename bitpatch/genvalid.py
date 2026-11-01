#!/usr/bin/env python3
"""genvalid.py <patch_dir> <out_dir> : four extra held-out validation sets (written after the map and layout model were frozen).
V1 30% of the cells all-ones, rest Brand; V2 cell-wise random pick from {0, all-ones, A, Brand}; V3 structured half-word patterns
(exercise frames whose word 0 is FFFF); V4 A with 40% of the cells replaced by Brand."""
import os, random, sys
pdir, odir = sys.argv[1:3]
os.makedirs(odir, exist_ok=True)
def load(n):
    r = [l.split() for l in open(os.path.join(pdir, 'patch_%s.txt' % n)) if l.strip()]
    return [x[0] for x in r], [int(x[1].split('h')[1], 16) for x in r]
cells, A = load('A'); B = load('Brand')[1]; M = (1 << 64) - 1
rng = random.Random(20261031)
sets = {
 'V1': [M if rng.random() < .3 else b for b in B],
 'V2': [rng.choice([0, M, a, b]) for a, b in zip(A, B)],
 'V3': [rng.choice([0xFFFF0000FFFF0000, 0x0000FFFF0000FFFF, 0xFFFFFFFF00000000, 0x00000000FFFFFFFF, 0xFFFFFFFFFFFF0000, 0x5555555555555555]) for _ in cells],
 'V4': [b if rng.random() < .4 else a for a, b in zip(A, B)],
}
with open(os.path.join(odir, 'manifest.txt'), 'w') as m:
    for n, v in sets.items():
        m.write('%s heldout\n' % n)
        with open(os.path.join(odir, 'run_%s.txt' % n), 'w') as f:
            for c, x in zip(cells, v): f.write("%s 64'h%016X\n" % (c, x))
print(len(sets), 'sets,', len(cells), 'cells')
