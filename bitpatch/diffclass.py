#!/usr/bin/env python3
"""diffclass.py <template.bit> <other.bit> : classify the difference between two bitstreams of one template (header, layout, frames, ECC, CRC)."""
import sys, struct, collections
import bitparse as bp, framedec as fd, crc32c_bit as C

ECC = lambda wi, bit: wi == 45 or (wi == 46 and bit < 16)

def main(a, b):
    A, wa, ha, pa = fd.decode(a); B, wb, hb, pb = fd.decode(b)
    ra = open(a, 'rb').read(); rb = open(b, 'rb').read()
    print('files: %s %d bytes, %s %d bytes (byte-for-byte compare is meaningless when the layout shifts)' % (a, len(ra), b, len(rb)))
    print('header fields differing:', [k for k in sorted(set(ha) | set(hb)) if ha.get(k) != hb.get(k)])
    for k in 'acd':
        if ha.get(k) != hb.get(k): print('   %s: %r -> %r' % (k, ha[k], hb[k]))
    for si, (x, y) in enumerate(zip(A, B)):
        d = [r for r in range(x['n']) if x['frames'][r][0] != y['frames'][r][0]]
        if not d: print('section %d: %d frames, identical' % (si, x['n'])); continue
        kinds = collections.Counter((x['frames'][r][2], y['frames'][r][2]) for r in d)
        dbits = ebits = 0
        for r in d:
            u = struct.unpack('>93I', x['frames'][r][0]); v = struct.unpack('>93I', y['frames'][r][0])
            for wi in range(93):
                z = u[wi] ^ v[wi]
                while z:
                    lb = z & -z; bit = lb.bit_length() - 1; z ^= lb
                    if ECC(wi, bit): ebits += 1
                    else: dbits += 1
        print('section %d: %d frames, %d differ (literal->literal / literal->group kinds: %s); %d data bits, %d ECC bits flip' % (si, x['n'], len(d), dict(kinds), dbits, ebits))
        print('   tokens (runs+groups): %d vs %d; groups %d vs %d' % (len(x['sec'].tokens), len(y['sec'].tokens), len(x['sec'].groups), len(y['sec'].groups)))
    print('CRC check words: template %s' % [hex(wa[i]) for (i, k, r, c, pst) in bp.packets(wa, 21) if r == 0 and k == 'w' for i in [pst]])
    print('CRC check words: other    %s' % [hex(wb[i]) for (i, k, r, c, pst) in bp.packets(wb, 21) if r == 0 and k == 'w' for i in [pst]])

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
