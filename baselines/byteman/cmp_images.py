#!/usr/bin/env python3
"""cmp_images.py <ref.bit> <byteman_out.bit>: compare frame images, contents from framedec.py only.
ref = Vivado/bitpatch stream (compressed, with multi-frame writes); out = byteman output (uncompressed).
Compared as multisets of 372-byte frame contents (no frame addresses used); all-zero frames are counted separately."""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bt_common as B
import framedec as fd
ref, out = sys.argv[1:3]
d, lit = B.literal_frames(ref)
Z = bytes(372)
lit_c = collections.Counter(f[2] for f in lit)
all_c = collections.Counter(); mfw_c = collections.Counter()
for s in d:
    for rk, (c, far, kind) in s['frames'].items():
        all_c[c] += 1
        if kind == 'M': mfw_c[c] += 1
do, _ = B.literal_frames(out)
out_c = collections.Counter(c for s in do for rk, (c, far, kind) in s['frames'].items())
def nz(c): return sum(v for k, v in c.items() if k != Z)
def diff(a, b): return sum(((a - b)).values()), sum((b - a).values())
print('ref : frames %d (literal %d, multi-frame-write members %d)' % (sum(all_c.values()), len(lit), sum(mfw_c.values())))
print('ref : non-zero frames %d (literal %d, members %d)' % (nz(all_c), nz(lit_c), nz(mfw_c)))
print('out : frames %d, non-zero %d' % (sum(out_c.values()), nz(out_c)))
ra = collections.Counter({k: v for k, v in all_c.items() if k != Z}); oa = collections.Counter({k: v for k, v in out_c.items() if k != Z})
x, y = diff(ra, oa)
print('non-zero frame contents in ref but not in out: %d ; in out but not in ref: %d' % (x, y))
print('IMAGE EQUAL (non-zero multiset): %s' % (x == 0 and y == 0))
