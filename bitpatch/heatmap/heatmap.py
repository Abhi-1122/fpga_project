#!/usr/bin/env python3.12
"""heatmap.py: where in the configuration memory of the Alveo U50 (xcu50, 2 SLRs) does a model update land?

Heat map over the configuration-frame grid: x = frame column (FAR column index), y = clock-region row (FAR row), one block
per SLR; colour = number of frames (or bits) per (row, column); a bar strip above shows the per-column total.

Inputs (what is compared; "contents" = INIT values of the table LUTs of the L template):
  --new B                      patch file (cell name, INIT per line, bitpatch format) or bitstream (.bit)
  --base A                     patch file or bitstream to compare against (default: the template's own contents, "Brand")
  --frames FILE                instead of A/B: a list of changed frame addresses, one per line:  FAR [SLR [bits]]
                               (FAR hex like 0x00042201 or decimal; SLR default 0; bits default 1)
  (no --new / --frames)        draw the frames that hold table-LUT INIT bits (panel "LUT frames")
Patch files need only --map and --lut-frames (no bitstream).  Bitstreams additionally need --template (default: A);
frames outside the LUT-frame table are addressed with the template's anchors (bitdiff.geo).

Examples
  python3.12 heatmap.py -o L_lut_frames.png
  python3.12 heatmap.py --new patch_T.txt -o L_full_update.png
  python3.12 heatmap.py --base patch_T.txt --new partial.txt -o partial.png        # two patch files
  python3.12 heatmap.py --base tmpl_L.bit --new L_T.bit -o full_from_bits.png      # two bitstreams
  python3.12 heatmap.py --frames changed_fars.txt -o fars.png
Options: --what frames|bits (colour = frames per cell | flipped bits per cell), --clean (no tick labels, no numbers: for slides),
--csv-out per_frame.csv (far, slr, block, row, col, minor, n_lut_bits, n_changed_bits), --title TEXT.

FAR layout (UltraScale+): block[26:24] row[23:18] column[17:8] minor[7:0].  Frames are counted per distinct address: SLICEM cells
store their INIT twice, so a few frames are written twice in the stream (3,504 writes, 3,372 addresses for L); both writes carry the
same cell data.  Only frames of block type 0 (logic, interconnect) are drawn; others are counted in the legend text.
Changed bits are data bits (the per-frame ECC bits are not counted).
"""
import sys, os, csv, argparse, collections
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NCOL = 446          # frame columns per clock-region row seen in the template (0..445)
NROW = 4            # clock-region rows per SLR (xcu50: 2 SLRs x 4 rows)


def far_fields(f): return (f >> 24 & 7, f >> 18 & 63, f >> 8 & 1023, f & 255)


# ---------------------------------------------------------------------------------------------------------- data
class Frames:
    """per-frame records keyed by (slr, far): dict with block,row,col,minor,n_lut_bits,n_changed_bits"""
    def __init__(self): self.d = {}
    def add(self, far, slr=0, n_lut=0, n_chg=0):
        k = (slr, far)
        r = self.d.setdefault(k, dict(zip(('block', 'row', 'col', 'minor'), far_fields(far)), n_lut_bits=0, n_changed_bits=0))
        r['n_lut_bits'] = max(r['n_lut_bits'], n_lut); r['n_changed_bits'] += n_chg
    def write(self, path):
        with open(path, 'w') as f:
            f.write('far,slr,block,row,col,minor,n_lut_bits,n_changed_bits\n')
            for (slr, far), r in sorted(self.d.items(), key=lambda kv: (kv[0][0], kv[0][1])):
                f.write('0x%08x,%d,%d,%d,%d,%d,%d,%d\n' % (far, slr, r['block'], r['row'], r['col'], r['minor'], r['n_lut_bits'], r['n_changed_bits']))


def load_table(path):
    rows = list(csv.DictReader(open(path)))
    return [(int(r['far'], 0), int(r['slr']), int(r['sec']), int(r['rank']), int(r['n_lut_bits'])) for r in rows]


class Map:
    """arrays of maps/L.npz needed to turn INIT differences into frame bits (no bitstream)"""
    def __init__(self, path, table):
        z = np.load(path)
        self.cells = [str(c) for c in z['cells']]; self.cellidx = {c: i for i, c in enumerate(self.cells)}
        self.tinit = z['tinit'].astype(np.uint64)
        self.fi_of, self.q_of, self.fi2_of, self.q2_of = z['fi_of'], z['q_of'], z['fi2_of'], z['q2_of']
        far_of_rank = {(s, r): f for f, _, s, r, _ in table}
        self.far_of_fi = np.array([far_of_rank[(int(s), int(r))] for s, r in zip(z['lut_sec'], z['lut_rank'])], dtype=np.int64)


def read_patch(path):
    d = {}
    for l in open(path):
        p = l.split()
        if len(p) >= 2: d[p[0]] = int(p[1].split('h')[1], 16)
    return d


def init_vector(mp, patch):
    v = mp.tinit.copy()
    for name, val in patch.items(): v[mp.cellidx[name]] = np.uint64(val)
    return v


def changed_from_patches(mp, base, new):
    """-> {far: changed data bits}; base/new = patch dicts or None (= template contents)"""
    d = init_vector(mp, base or {}) ^ init_vector(mp, new)
    ci = np.nonzero(d)[0]
    bits = ((d[ci, None] >> np.arange(64, dtype=np.uint64)[None, :]) & np.uint64(1)).astype(bool)
    ii = ci[:, None] * 64 + np.arange(64)[None, :]; ii = ii[bits]
    # physical bit (frame write fi, position q); a bit hit an even number of times cancels (as in bitpatch.patch)
    keys = [mp.fi_of[ii].astype(np.int64) * 4096 + mp.q_of[ii]]
    s = mp.fi2_of[ii]; keep = s >= 0; keys.append(s[keep].astype(np.int64) * 4096 + mp.q2_of[ii][keep])
    k, c = np.unique(np.concatenate(keys), return_counts=True); k = k[c % 2 == 1]
    fi, q = k // 4096, k % 4096
    fars = mp.far_of_fi[fi]
    kk = np.unique(fars * 4096 + q)            # the two writes of one address carry the same bits: count each (address, bit) once
    out = collections.Counter(); out.update((kk // 4096).tolist())
    return dict(out)


def frame_words(raw_or_path):
    import bitdiff as bd
    return bd.image_of(raw_or_path)


def nested_payloads(path):
    import bitparse as bp
    b = open(path, 'rb').read(); hf, ps = bp.split_header(b); w = bp.words(b, ps)
    return b''.join(w[p:p + c].__repr__().encode() for (i, k, r, c, p) in bp.packets(w, 21) if r == 30 and k == 'w2')


def changed_from_bitstreams(a_path, b_path, tmpl_path, map_path, table):
    import struct, bitpatch as bp, bitdiff as bd
    tm = bp.Tmpl(tmpl_path); mp = bd.load_map(map_path)
    bd.EXTRA_MAPS[:] = [os.path.join(HERE, '..', 'maps', 't3.npz'), os.path.join(HERE, '..', 'maps', 'cbt1.npz')]
    A, B = bd.image_of(a_path), bd.image_of(b_path)
    far_of_rank = {(s, r): f for f, _, s, r, _ in table}
    out = collections.Counter(); nwr = nlut = 0; ecc_mask = [0xFFFFFFFF] * 93; ecc_mask[45] = 0; ecc_mask[46] = 0xFFFF0000
    for k in set(A) | set(B):
        fa, fb = A.get(k), B.get(k)
        if fa == fb: continue
        if fa is None or fb is None: print('warning: frame %s exists in only one stream, skipped' % (k,), file=sys.stderr); continue
        far = far_of_rank.get(k); nwr += 1; nlut += far is not None
        if far is None:
            far, how = bd.geo(tm, mp, k[0]).far(k[1])
            if far is None: print('warning: no certified address for frame %s (%s), skipped' % (k, how), file=sys.stderr); continue
        wa, wb = struct.unpack('>93I', fa), struct.unpack('>93I', fb)
        n = sum(bin((x ^ y) & m).count('1') for x, y, m in zip(wa, wb, ecc_mask))
        out[far] = max(out[far], n)      # a frame written twice (SLICEM copy) carries the same bits at both writes: count once
    print('bitstream diff: %d frame writes differ, %d of them are table-LUT frames, %d are not' % (nwr, nlut, nwr - nlut))
    return dict(out)


def read_far_list(path):
    out = []
    for l in open(path):
        p = l.split('#')[0].split()
        if p: out.append((int(p[0], 0), int(p[1]) if len(p) > 1 else 0, int(p[2]) if len(p) > 2 else 1))
    return out


# ---------------------------------------------------------------------------------------------------------- plot
def grids(fr, what):
    """-> array [slr, row, col] of frames or bits (block type 0 only), n frames, n bits, n other-block frames"""
    G = np.zeros((2, NROW, NCOL)); other = 0
    for (slr, far), r in fr.d.items():
        if r['block'] != 0: other += 1; continue
        if r['row'] >= NROW or r['col'] >= NCOL or slr > 1: print('warning: frame outside the grid:', hex(far), file=sys.stderr); continue
        G[slr, r['row'], r['col']] += 1 if what == 'frames' else (r['n_changed_bits'] if r['n_changed_bits'] else r['n_lut_bits'])
    return G, other


def draw(panels, out, clean=False, dpi=300, xlim=None):   # panels: [(title, subtitle, G, unit)]
    """panels: list of (title, subtitle, G[2,NROW,NCOL], unit_label); one block (bars + SLR1 + SLR0) per panel, shared colour scale"""
    import matplotlib; matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list('hm', ['#fff3c4', '#f9b233', '#e4572e', '#8c1c13', '#2b0a3d']); cmap.set_bad('#e9ecef')
    n = len(panels); H = 3.5
    fig = plt.figure(figsize=(11.5, H * n + 0.5), dpi=dpi)
    outer = fig.add_gridspec(n, 1, hspace=0.42, left=0.095, right=0.90, top=1 - 0.5 / (H * n + 0.5), bottom=0.13 if n == 1 else 0.08)
    vmax = max(float(g.max()) for _, _, g, _ in panels) or 1.0
    for pi, (title, sub, G, unit) in enumerate(panels):
        gs = outer[pi].subgridspec(3, 1, height_ratios=[1.0, 1.6, 1.6], hspace=0.12)
        axb = fig.add_subplot(gs[0]); ax1 = fig.add_subplot(gs[1], sharex=axb); ax0 = fig.add_subplot(gs[2], sharex=axb)
        tot = G.sum(axis=(0, 1))
        axb.bar(np.arange(NCOL), tot, width=1.0, color='#444a56', linewidth=0)
        axb.set_xlim(*(xlim and (xlim[0] - 0.5, xlim[1] - 0.5) or (-0.5, NCOL - 0.5))); axb.set_ylabel('per column\n(' + ('frames' if 'frames' in unit else 'bits') + ')', fontsize=9)
        axb.set_title(title + ('' if clean or not sub else '   (' + sub + ')'), fontsize=11, loc='left', fontweight='bold')
        for a in (axb,): a.spines[['top', 'right']].set_visible(False); a.tick_params(labelbottom=False, bottom=False)
        for ax, slr in ((ax1, 1), (ax0, 0)):
            M = np.ma.masked_equal(G[slr], 0)
            im = ax.imshow(M, origin='lower', aspect='auto', cmap=cmap, vmin=1, vmax=vmax, interpolation='nearest',
                           extent=(-0.5, NCOL - 0.5, -0.5, NROW - 0.5))
            ax.set_ylabel('SLR%d\nclock-region row' % slr, fontsize=9)
            ax.set_yticks(range(NROW)); ax.set_yticks(np.arange(-0.5, NROW), minor=True)
            ax.grid(which='minor', axis='y', color='white', linewidth=0.8); ax.tick_params(which='minor', length=0)
            ax.tick_params(labelbottom=False, bottom=False)
            if clean: ax.set_yticklabels([])
        ax0.tick_params(labelbottom=not clean, bottom=not clean); ax0.set_xlabel('configuration column (FAR column index)', fontsize=9)
        if clean: axb.set_yticklabels([])
        ax1.tick_params(axis='both', labelsize=8); ax0.tick_params(axis='both', labelsize=8); axb.tick_params(axis='y', labelsize=8)
        if pi == 0 or True:
            cax = fig.add_axes([0.915, outer[pi].get_position(fig).y0 + 0.01, 0.018, outer[pi].get_position(fig).height * 0.62])
            cb = fig.colorbar(im, cax=cax); cb.set_label(unit, fontsize=9)
            if clean: cb.set_ticks([]); cb.ax.text(0.5, 1.03, 'many', transform=cb.ax.transAxes, ha='center', fontsize=8); cb.ax.text(0.5, -0.06, 'few', transform=cb.ax.transAxes, ha='center', va='top', fontsize=8)
            else: cb.ax.tick_params(labelsize=8)
    fig.savefig(out, dpi=dpi); plt.close(fig)


# ---------------------------------------------------------------------------------------------------------- main
def build(args):
    table_path = args.lut_frames
    table = load_table(table_path)
    fr = Frames()
    lut_by_far = collections.defaultdict(int)
    for far, slr, s, r, nb in table: lut_by_far[(slr, far)] = max(lut_by_far[(slr, far)], nb)
    if args.frames:
        for far, slr, n in read_far_list(args.frames): fr.add(far, slr, 0, n)
        return fr, 'listed changed frames'
    if not args.new:
        for (slr, far), nb in lut_by_far.items(): fr.add(far, slr, nb, 0)
        return fr, 'table-LUT frames'
    is_bit = lambda p: p.lower().endswith('.bit')
    if is_bit(args.new):
        if not args.base or not is_bit(args.base): sys.exit('--new is a bitstream: give --base as a bitstream too')
        sys.path.insert(0, os.path.join(HERE, '..'))
        a, b = args.base, args.new
        if nested_payloads(a) != nested_payloads(b): print('warning: the SLR1 (register-30) payloads of the two bitstreams differ; SLR1 frames are not drawn', file=sys.stderr)
        ch = changed_from_bitstreams(a, b, args.template or a, args.map, table)
    else:
        mp = Map(args.map, table)
        ch = changed_from_patches(mp, read_patch(args.base) if args.base else None, read_patch(args.new))
    slr_of = {far: slr for (slr, far) in lut_by_far}
    for far, n in ch.items(): fr.add(far, slr_of.get(far, 0), lut_by_far.get((slr_of.get(far, 0), far), 0), n)
    return fr, 'changed frames'


def summary(fr, what):
    fs = [r for r in fr.d.values() if r['block'] == 0]
    cols = {(k[0], r['col']) for k, r in fr.d.items() if r['block'] == 0}
    nbits = sum(r['n_changed_bits'] or 0 for r in fs)
    return len(fr.d), len(cols), nbits, len({(k[0], r['row'], r['col']) for k, r in fr.d.items()})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--base'); ap.add_argument('--new'); ap.add_argument('--frames')
    ap.add_argument('-o', '--out', required=True)
    ap.add_argument('--what', choices=('frames', 'bits'), help='colour = frames or bits per (row, column); default: bits for the LUT-frame panel, frames for changed-frame panels')
    ap.add_argument('--clean', action='store_true', help='no tick labels or numbers (slides)')
    ap.add_argument('--map', default=os.path.join(HERE, '..', 'maps', 'L.npz'))
    ap.add_argument('--lut-frames', default=os.path.join(HERE, 'L_lut_frames.csv'))
    ap.add_argument('--template', help='template bitstream (bitstream mode; default: --base)')
    ap.add_argument('--xlim', type=int, nargs=2, metavar=('LO', 'HI'), help='zoom to columns LO..HI')
    ap.add_argument('--title'); ap.add_argument('--csv-out'); ap.add_argument('--dpi', type=int, default=300)
    a = ap.parse_args()
    fr, kind = build(a)
    if a.csv_out: fr.write(a.csv_out)
    if not a.what: a.what = 'bits' if kind.startswith('table') else 'frames'
    G, other = grids(fr, a.what)
    nfr, ncol, nbits, ncell = summary(fr, a.what)
    unit = 'frames per (row, column)' if a.what == 'frames' else ('table INIT bits per (row, column)' if kind.startswith('table') else 'flipped bits per (row, column)')
    sub = '%d frames, %d columns%s%s' % (nfr, ncol, ', %d bits flipped' % nbits if nbits else '', ', %d not in block 0' % other if other else '')
    title = a.title or ('Frames holding table-LUT INIT bits' if kind.startswith('table') else 'Frames changed by the update')
    print('%s: %s; cells (slr,row,col) %d; slr0 %d frames, slr1 %d frames' % (kind, sub, ncell, sum(1 for k in fr.d if k[0] == 0), sum(1 for k in fr.d if k[0] == 1)))
    draw([(title, sub, G, unit)], a.out, clean=a.clean, dpi=a.dpi, xlim=a.xlim)


if __name__ == '__main__': main()
