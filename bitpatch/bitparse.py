#!/usr/bin/env python3
"""bitparse.py: UltraScale+ .bit (partial, compressed) parser.
Splits the Xilinx header from the packet stream and tokenises the stream into register
writes.  Used by bitpatch.py and by the anatomy report.  stdlib only (python >= 3.6).

    python3 bitparse.py file.bit            # command-sequence summary
"""
import struct, sys
from collections import Counter

REG = {0: 'CRC', 1: 'FAR', 2: 'FDRI', 3: 'FDRO', 4: 'CMD', 5: 'CTL0', 6: 'MASK', 7: 'STAT', 8: 'LOUT',
       9: 'COR0', 10: 'MFWR', 11: 'CBC', 12: 'IDCODE', 13: 'AXSS', 14: 'COR1', 16: 'WBSTAR', 17: 'TIMER',
       19: 'UNK19', 22: 'BOOTSTS', 24: 'CTL1', 30: 'BSPI', 31: 'UNK31'}
CMD = {0: 'NULL', 1: 'WCFG', 2: 'MFW', 3: 'LFRM', 4: 'RCFG', 5: 'START', 7: 'RCRC', 8: 'AGHIGH', 9: 'SWITCH',
       10: 'GRESTORE', 11: 'SHUTDOWN', 13: 'DESYNC', 14: 'IPROG'}
SYNC = b'\xaa\x99\x55\x66'
FRAME_WORDS = 93


def split_header(b):
    """Return (header_fields dict, payload_start). Header = 13-byte preamble, then keys a..d (len16+str), then 'e' + len32."""
    p = 0
    n = struct.unpack('>H', b[p:p + 2])[0]; p += 2 + n          # 0x0009 + 9 bytes
    p += 2                                                        # 0x0001, then key 'a' follows
    f = {}
    assert b[p:p + 1] == b'a', b[p:p + 4]
    while True:
        k = chr(b[p]); p += 1
        if k == 'e':
            ln = struct.unpack('>I', b[p:p + 4])[0]; p += 4
            f['e_len'] = ln
            return f, p
        l = struct.unpack('>H', b[p:p + 2])[0]; p += 2
        f[k] = b[p:p + l]; p += l


def words(b, start):
    """Big-endian 32-bit words from byte offset start (len multiple of 4 from there)."""
    n = (len(b) - start) // 4
    return struct.unpack('>%dI' % n, b[start:start + 4 * n])


def packets(w, i0=0):
    """Yield (word_index, kind, reg, nwords, payload_start) for each packet after the sync word index i0."""
    i = i0; n = len(w); last_reg = None
    while i < n:
        h = w[i]
        t = h >> 29
        if h == 0x20000000 or h == 0xFFFFFFFF:      # type-1 NOP / dummy
            yield (i, 'nop', None, 0, i + 1); i += 1; continue
        if t == 1:
            op = (h >> 27) & 3; reg = (h >> 13) & 0x3FFF; cnt = h & 0x7FF
            last_reg = reg
            yield (i, 'w' if op == 2 else ('r' if op == 1 else 'nop'), reg, cnt, i + 1)
            i += 1 + cnt
        elif t == 2:
            op = (h >> 27) & 3; cnt = h & 0x7FFFFFF
            yield (i, 'w2' if op == 2 else 'r2', last_reg, cnt, i + 1)
            i += 1 + cnt
        else:
            yield (i, 'bad', None, 0, i + 1); i += 1


def summary(path, out=sys.stdout):
    b = open(path, 'rb').read()
    hf, ps = split_header(b)
    out.write("file %s size %d header_bytes %d payload %d (e_len %d)\n" % (path, len(b), ps, len(b) - ps, hf['e_len']))
    for k in 'abcd':
        out.write("  header %s = %r\n" % (k, hf[k]))
    w = words(b, ps)
    si = next(i for i in range(len(w)) if w[i] == 0xAA995566)
    out.write("sync word at payload word %d (byte %d)\n" % (si, ps + 4 * si))
    lines = []
    for (i, kind, reg, cnt, pst) in packets(w, si + 1):
        if kind == 'nop':
            if lines and lines[-1][0] == 'NOP': lines[-1][1] += 1
            else: lines.append(['NOP', 1])
            continue
        rn = REG.get(reg, 'R%d' % reg)
        if reg == 4 and cnt == 1: txt = 'CMD=%s' % CMD.get(w[pst], w[pst])
        elif reg == 2: txt = 'FDRI %d words' % cnt
        elif reg == 1 and cnt == 1: txt = 'FAR=%08x' % w[pst]
        elif reg == 0 and cnt == 1: txt = 'CRC=%08x' % w[pst]
        elif cnt <= 2: txt = '%s %s%s' % (rn, kind, ['%08x' % x for x in w[pst:pst + cnt]])
        else: txt = '%s %s %d words' % (rn, kind, cnt)
        lines.append([txt, 1])
    # collapse repeats
    prev = None; cnt = 0
    res = []
    for t, c in lines:
        key = t if t != 'NOP' else 'NOP'
        if t.startswith('FAR=') or t.startswith('FDRI') or t == 'NOP' or t.startswith('CMD='):
            res.append((t, c))
        else:
            res.append((t, c))
    return w, si, res, hf, ps


if __name__ == '__main__':
    w, si, res, hf, ps = summary(sys.argv[1])
    c = Counter(t.split('=')[0].split(' ')[0] for t, _ in res)
    print(c)
    for t, cnt in res[:int(sys.argv[2]) if len(sys.argv) > 2 else 80]:
        print(t, ('x%d' % cnt) if cnt > 1 else '')
