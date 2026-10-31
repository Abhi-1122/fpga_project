#!/usr/bin/env python3
"""swcrc.py: the header field SW_CRC of a Vivado partial .bit.

Finding (verified on every stream in results/swcrc_check.log): SW_CRC = CRC-32 with polynomial 0x04C11DB7, MSB first,
initial value 0, no final xor, no reflection, computed over the payload (all bytes after the header, i.e. from the first
0xFFFFFFFF dummy word to the end) zero-padded to a multiple of 16 bytes.

Fast evaluation with the C-speed zlib CRC (reflected IEEE, init/xorout 0xFFFFFFFF): feeding bit-reversed bytes gives the
bit-reversed MSB-first CRC; the init/xorout constants are removed using the CRC of an all-zero buffer of equal length
(linearity).   python3 swcrc.py a.bit [b.bit ...]  checks the stored SW_CRC against the recomputed one."""
import sys, zlib
import bitparse as bp

_REV = bytes(int('{:08b}'.format(i)[::-1], 2) for i in range(256))

def _rev32(x): return int('{:032b}'.format(x)[::-1], 2)

def sw_crc(payload):
    pad = (-len(payload)) % 16
    data = (payload + bytes(pad)).translate(_REV)
    n = len(data)
    return _rev32(zlib.crc32(data) ^ zlib.crc32(bytes(n)))

def stored(hf):
    return int(hf['a'].split(b'SW_CRC=')[1][:8], 16)

if __name__ == '__main__':
    bad = 0
    for p in sys.argv[1:]:
        b = open(p, 'rb').read(); hf, ps = bp.split_header(b)
        c = sw_crc(b[ps:]); s = stored(hf)
        print('%s payload %d bytes (%% 16 = %d) stored SW_CRC %08x recomputed %08x %s' % (p, len(b) - ps, (len(b) - ps) % 16, s, c, 'OK' if c == s else 'MISMATCH'))
        bad += c != s
    sys.exit(1 if bad else 0)
