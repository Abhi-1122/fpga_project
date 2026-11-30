#!/usr/bin/env python3.12
"""lutframes.py: one-off table of the configuration frames that hold table-LUT INIT bits of a template.

    python3.12 lutframes.py TEMPLATE.bit MAP.npz [-o L_lut_frames.csv] [--anchors OTHER_MAP.npz ...]

Needs the template bitstream (cluster file, 33 MB for L) because the frame address (FAR) of a frame is walked from the
frame anchors of the template stream (bitdiff.geo / farwalk.py; only addresses certified by the two-sided check are accepted).
Output: one CSV row per LUT frame: far, slr, block, row, col, minor, sec, rank, n_lut_bits.

FAR layout (UltraScale+): block[26:24] row[23:18] column[17:8] minor[7:0] (REPORT.md section 4.7; checked here: block in {0},
row in 0..3, 0 FAR collisions).  slr = 0 for the frame sections at the top level of the stream (the master SLR, it contains
CMD START); frames in the nested register-30 payloads (SLR1) hold no table INIT bit (all 2,920,448 logical bits are mapped).
n_lut_bits = physical bits of the frame that carry a logical INIT bit (SLICEM cells have a second copy that is counted too).
"""
import sys, os, argparse, collections
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..'))
import bitpatch as bp, bitdiff as bd

def fields(f): return (f >> 24 & 7, f >> 18 & 63, f >> 8 & 1023, f & 255)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('template'); ap.add_argument('map')
    ap.add_argument('-o', default=os.path.join(HERE, 'L_lut_frames.csv'))
    ap.add_argument('--anchors', nargs='*', default=[os.path.join(HERE, '..', 'maps', 't3.npz'), os.path.join(HERE, '..', 'maps', 'cbt1.npz')],
                    help='maps of other templates of the same device whose anchors complete the column sizes (as census.py anchors=)')
    a = ap.parse_args()
    bd.EXTRA_MAPS[:] = a.anchors
    tm = bp.Tmpl(a.template); mp = bd.load_map(a.map)
    z = np.load(a.map)
    nb = collections.Counter()
    for fi in np.concatenate([z['fi_of'], z['fi2_of'][z['fi2_of'] >= 0]]): nb[int(fi)] += 1
    rows = []; seen = {}; ndup = 0
    for fi, (sec, rank) in enumerate(mp.lut):
        g = bd.geo(tm, mp, int(sec)); far, how = g.far(int(rank))
        if far is None: sys.exit('no certified address for frame (%d,%d): %s' % (sec, rank, how))
        if far in seen: ndup += 1      # same address written in two sections (SLICEM second copy), same cell data
        seen[far] = len(rows)
        bt, row, col, minor = fields(far)
        rows.append((far, 0, bt, row, col, minor, int(sec), int(rank), nb[fi], how))
    rows.sort()
    with open(a.o, 'w') as f:
        f.write('far,slr,block,row,col,minor,sec,rank,n_lut_bits,address_check\n')
        for r in rows: f.write('0x%08x,%d,%d,%d,%d,%d,%d,%d,%d,%s\n' % r)
    print('%d LUT frame writes at %d distinct addresses, %d logical+copy bits, rows %s, blocks %s -> %s' % (len(rows), len(seen), sum(r[8] for r in rows),
          sorted(set(r[3] for r in rows)), sorted(set(r[2] for r in rows)), a.o))

if __name__ == '__main__': main()
