#!/usr/bin/env python3
"""anatomy.py a.bit [b.bit]: print the structural facts used by the bitstream anatomy appendix of REPORT.md (header, sync, sections, packet census, CRC checks)."""
import sys, collections
import bitparse as bp, crc32c_bit as C

def census(path, out):
    b = open(path, 'rb').read(); hf, ps = bp.split_header(b); w = bp.words(b, ps)
    out.write("== %s\nsize %d bytes; header %d bytes; payload %d bytes (header field e = %d)\n" % (path, len(b), ps, len(b) - ps, hf['e_len']))
    for k in 'abcd': out.write("header %s: %r\n" % (k, hf[k]))
    si = next(i for i in range(len(w)) if w[i] == 0xAA995566)
    out.write("first sync word aa995566 at payload byte %d\n" % (4 * si))
    secs = []; cur = collections.Counter(); sec_start = si; s = 0; crcs = []
    for (i, k, r, c, pst) in bp.packets(w, si + 1):
        if k in ('nop', 'bad', 'r', 'r2'): continue
        name = bp.REG.get(r, 'R%d' % r)
        if r == 4 and c == 1: name += '=' + bp.CMD.get(w[pst], str(w[pst]))
        cur[name] += 1
        if r == 0: crcs.append((i, s, w[pst])); s = 0; continue
        if r == 4 and c == 1 and w[pst] == 7: s = 0; continue
        s = C.fold(s, w[pst:pst + c], r)
        if r == 4 and c == 1 and w[pst] == 13:
            secs.append((i, dict(cur))); cur = collections.Counter()
    for j, (i, d) in enumerate(secs):
        out.write("section %d ends (DESYNC) at payload word %d: %s\n" % (j, i, ', '.join('%s x%d' % kv for kv in sorted(d.items()))))
    for (i, calc, stored) in crcs:
        out.write("CRC check at payload word %d: stored %08x recomputed %08x %s\n" % (i, stored, calc, 'OK' if calc == stored else 'MISMATCH'))

if __name__ == '__main__':
    for p in sys.argv[1:]: census(p, sys.stdout)
