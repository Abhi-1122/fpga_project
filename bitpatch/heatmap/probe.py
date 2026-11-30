#!/usr/bin/env python3.12
"""probe.py DIR: decode the output of probe.tcl (d1.bit..d6.bit, probe_cells.txt) into SLICE_X/Y -> (SLR, row, column, minor).

Each d<k>.bit is a Vivado difference bitstream (against the all-zero reference) in which LUT INIT bit 0 is set in the cells whose index
has bit k set.  A frame that occurs in the files of exactly the bits of an index i belongs to cell i.  Frames at the top level of the
stream are SLR0, frames inside the register-30 payloads are SLR1.  Writes probe_sites.csv (site, slr, far, block, row, col, minor).
"""
import sys, os, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..'))
import bitparse as bp, framedec as fd

def frames_of(path):
    b = open(path, 'rb').read(); hf, ps = bp.split_header(b); w = bp.words(b, ps)
    out = set()
    def take(words, slr):
        for sec in fd.sections(words):
            for far, k, p in sec.runs:
                for j in range(k):
                    if any(words[p + 93 * j:p + 93 * (j + 1)]): out.add((slr, far + j))
    take(w, 0)
    for (i, kind, r, c, p) in bp.packets(w, 21):
        if r == 30 and kind == 'w2': take(w[p:p + c], 1)
    return out

def main(d):
    cells = {int(l.split()[0]): l.split()[1] for l in open(os.path.join(d, 'probe_cells.txt'))}
    code = collections.defaultdict(int)
    for k in range(6):
        for fr in frames_of(os.path.join(d, 'd%d.bit' % (k + 1))): code[fr] |= 1 << k
    rows = []
    for (slr, far), i in sorted(code.items()):
        site = cells.get(i, '?%d' % i)
        rows.append((site, slr, far, far >> 24 & 7, far >> 18 & 63, far >> 8 & 1023, far & 255))
    with open(os.path.join(d, 'probe_sites.csv'), 'w') as f:
        f.write('site,slr,far,block,row,col,minor\n')
        for r in sorted(rows, key=lambda r: (r[0])): f.write('%s,%d,0x%08x,%d,%d,%d,%d\n' % r)
    print(len(rows), 'frames decoded for', len(cells), 'cells')
    for r in sorted(rows, key=lambda r: (int(r[0].split('X')[1].split('Y')[0]), int(r[0].split('Y')[1]) if r[0][0] != '?' else 0)): print(r)

if __name__ == '__main__': main(sys.argv[1])
