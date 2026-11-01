#!/usr/bin/env python3
"""layoutcheck.py <harvest.pkl> <template.bit> <section> <stream.bit>... : oracle test of the layout model.
For each stream the true contents of the LUT frames are taken from the stream itself; the classes predicted by relayout.Layout and the
regenerated body words are compared with the stream (equal classes and byte-equal body words expected)."""
import sys, pickle, struct, bisect, time
import bitpatch as bpch, relayout as rl, framedec as fd

def main(pkl, tpath, sec, files):
    H = pickle.load(open(pkl, 'rb'))
    class M: pass
    mp = M(); mp.anch = [(s, r, f) for s, d in H['anch'].items() for r, f in d.items()]; mp.region = {}
    for s, d in H['anch'].items():
        n = H['streams']['T0']['secn'][s]; ar = sorted(d); reg = [None] * n
        for r in range(n):
            i = bisect.bisect_right(ar, r) - 1; j = bisect.bisect_left(ar, r)
            lo = d[ar[i]] >> 17 if i >= 0 else None; hi = d[ar[j]] >> 17 if j < len(ar) else None
            reg[r] = lo if lo == hi else None
        mp.region[s] = reg
    tm = bpch.Tmpl(tpath); L = rl.Layout(tm, mp, sec)
    lut = [r for (s, r) in H['lut'] if s == sec]
    ok = 0
    for f in files:
        X = bpch.Tmpl(f); D, w, hf, ps = fd.decode(f); fr = D[sec]['frames']
        newc = {r: struct.unpack('>93I', fr[r][0]) for r in lut}
        classes = L.new_classes(newc)
        act = sorted(tuple(c) for _, c in rl.template_structure(X, sec)['bclass'])
        pred = sorted(tuple(c) for c in classes)
        bw = L.body_words(newc, classes); s0, e0 = rl.body_bounds(X, sec)
        good = (act == pred) and bw == list(X.w[s0:e0])
        ok += good
        print('%s: classes %d (template %d), predicted classes %s, regenerated body %d words %s' % (f, len(act), len(L.st['bclass']), 'equal' if act == pred else 'DIFFER', len(bw), 'byte-equal' if bw == list(X.w[s0:e0]) else 'DIFFER'))
    print('layout oracle: %d of %d streams reproduced exactly' % (ok, len(files)))

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4:])
