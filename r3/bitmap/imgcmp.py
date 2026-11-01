#!/usr/bin/env python3
"""imgcmp.py <a.bit> <b.bit> : compare the decoded frame images of two bitstreams of one template with the independent decoder
(r2/bitmap/framedec.py: runs and multi-frame-write groups expanded, frames keyed by (section, rank); it does not use the layout model of
relayout.py).  Also recomputes every configuration CRC check and SW_CRC of both files from scratch.  Exit 0 iff the images are equal and all checks pass."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'r2', 'bitmap'))
import framedec as fd, bitparse as bp, bitpatch, swcrc

def image(path):
    d, w, hf, ps = fd.decode(path)
    return [{r: v[0] for r, v in s['frames'].items()} for s in d], hf

def main(a, b):
    ia, ha = image(a); ib, hb = image(b)
    ok = len(ia) == len(ib)
    nf = ndiff = 0
    for si, (x, y) in enumerate(zip(ia, ib)):
        ok &= set(x) == set(y) and len(x) > 0
        d = [r for r in x if y.get(r) != x[r]]
        nf += len(x); ndiff += len(d)
        print('section %d: %d vs %d frames, %d frames differ%s' % (si, len(x), len(y), len(d), (' first ranks %s' % sorted(d)[:5]) if d else ''))
    res = {}
    for p in (a, b):
        raw = open(p, 'rb').read(); hf, ps = bp.split_header(raw)
        n, bad = bitpatch.crc_ok(raw[ps:])
        res[p] = (n, bad, swcrc.sw_crc(raw[ps:]) == swcrc.stored(hf), hf['e_len'] == len(raw) - ps, len(raw))
        print('%s: %d bytes, %d CRC checks, %d bad, SW_CRC ok %s, length field ok %s' % (os.path.basename(p), len(raw), res[p][0], res[p][1], res[p][2], res[p][3]))
    good = ok and ndiff == 0 and all(v[1] == 0 and v[2] and v[3] for v in res.values())
    print('IMAGE-EQUAL' if good else 'IMAGE-MISMATCH', '(%d frames compared, %d differ)' % (nf, ndiff))
    return 0 if good else 1

if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2]))
