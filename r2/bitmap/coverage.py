#!/usr/bin/env python3
"""coverage.py <map.npz> <patch files...> : A5.2 map coverage (every LUT cell named in a patch file has all 64 INIT bits mapped)"""
import sys, collections
import npzlite
z = npzlite.load(sys.argv[1]); cells = z['cells']; ci = {c: i for i, c in enumerate(cells)}
fi, q = z['fi_of'], z['q_of']; fi2, q2 = z['fi2_of'], z['q2_of']
mapped = sum(1 for i in range(len(cells) * 64) if fi[i] >= 0)
pos = collections.Counter((fi[i], q[i]) for i in range(len(cells) * 64) if fi[i] >= 0)
pos.update((fi2[i], q2[i]) for i in range(len(cells) * 64) if fi2[i] >= 0)
copies = sum(1 for i in range(len(cells) * 64) if fi2[i] >= 0)
frames = len(set(f for f, _ in pos))
print('map %s: %d cells, %d logical INIT bits, %d mapped, %d distinct physical bits (%d logical bits have two physical copies; max logical bits per physical bit %d), %d LUT frames' %
      (sys.argv[1], len(cells), len(cells) * 64, mapped, len(pos), copies, max(pos.values()), frames))
for p in sys.argv[2:]:
    names = [l.split()[0] for l in open(p) if l.strip()]
    miss = [n for n in names if n not in ci]
    full = sum(1 for n in names if n in ci and all(fi[ci[n] * 64 + b] >= 0 for b in range(64)))
    print('%s: %d cells named, %d in map, %d with all 64 bits mapped, %d missing' % (p, len(names), len(names) - len(miss), full, len(miss)))
