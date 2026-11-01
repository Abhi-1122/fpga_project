#!/usr/bin/env python3
"""verify.py <golden.bit> <candidate.bit> : byte-identity check from the sync word to the end of the file.
Header (everything before the payload) differences are listed field by field; only the time-stamp fields c (date) and d (time)
are tolerated.  Exit status 0 iff payload (from the first 0xFFFFFFFF dummy word, which precedes the sync word) is identical and the
only header differences are date/time."""
import sys
import bitparse as bp

def main(g, c):
    a = open(g, 'rb').read(); b = open(c, 'rb').read()
    ha, pa = bp.split_header(a); hb, pb = bp.split_header(b)
    diffs = []
    for k in sorted(set(ha) | set(hb)):
        if ha.get(k) != hb.get(k): diffs.append(k)
    pay_a, pay_b = a[pa:], b[pb:]
    same = pay_a == pay_b
    si = pay_a.find(bytes.fromhex('aa995566'))
    same_sync = pay_a[si:] == pay_b[pay_b.find(bytes.fromhex('aa995566')):]
    print('golden %s: %d bytes, candidate %s: %d bytes' % (g, len(a), c, len(b)))
    print('header fields that differ: %s' % (', '.join('%s: %r vs %r' % (k, ha.get(k), hb.get(k)) for k in diffs) or 'none'))
    print('payload (after header) identical: %s; sync word to end identical: %s' % (same, same_sync))
    if not same:
        n = min(len(pay_a), len(pay_b)); d = [i for i in range(n) if pay_a[i] != pay_b[i]]
        print('payload lengths %d vs %d; differing bytes (same offset) %d; first at %s' % (len(pay_a), len(pay_b), len(d), d[:5]))
    ok = same and same_sync and all(k in 'cd' for k in diffs)
    print('RESULT: %s' % ('BYTE-IDENTICAL (header differs only in %s)' % (','.join(diffs) or 'nothing') if ok else 'MISMATCH'))
    return 0 if ok else 1

if __name__ == '__main__':
    sys.exit(main(sys.argv[1], sys.argv[2]))
