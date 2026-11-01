#!/usr/bin/env python3
"""farwalk_loo.py <tmpl_t3.bit> <t3.npz> <tmpl_cbt1.bit> <cbt1.npz> [n=8000] : evidence for farwalk.py.
Anchors of the big frame section (rank -> FAR, explicit in the template streams and in the learning streams) of both templates are merged
(no conflicts allowed).  Leave-one-out: remove one anchor, re-derive its FAR with Geo.far (column sizes and column lists kept), compare.
Also reports how many LUT frames of each template are certified (exact / walked / not)."""
import sys, os, random, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', '..', 'r2', 'bitmap'))
import farwalk as fw, bitpatch as bp, bitdiff as bd

def main(t3, m3, cb, mc, n=8000):
    A = {}; luts = {}
    for tag, tp, mpth in (('t3', t3, m3), ('cbt1', cb, mc)):
        tm = bp.Tmpl(tp); mp = bd.load_map(mpth)
        new = {r: f for s, r, f in mp.anch if s == 2}; new.update(bd.template_anchors(tm, 2))
        for r, f in new.items(): assert A.setdefault(r, f) == f, 'conflicting anchor'
        luts[tag] = [r for s, r in mp.lut if s == 2]
    G = fw.Geo(A)
    print('anchors %d, columns with known size %d' % (len(A), len(G.Mcol)))
    for tag, l in luts.items(): print('LUT frames of big section, %s: %d, %s' % (tag, len(l), dict(collections.Counter(G.far(r)[1] for r in l))))
    rnd = random.Random(2); ok = bad = unk = 0
    for r in rnd.sample(G.ks[1:-1], int(n)):
        B = dict(A); f0 = B.pop(r); G2 = fw.Geo.__new__(fw.Geo); G2.A = B; G2.ks = sorted(B); G2.M = G.M; G2.Mcol = G.Mcol; G2.cols = G.cols
        f, how = G2.far(r)
        if f is None: unk += 1
        elif f == f0: ok += 1
        else: bad += 1
    print('leave-one-out (seed 2, %s anchors): reproduced %d, wrong %d, not certifiable %d' % (n, ok, bad, unk))
    assert bad == 0
if __name__ == '__main__':
    main(*sys.argv[1:])
