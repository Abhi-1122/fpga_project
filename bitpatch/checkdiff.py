#!/usr/bin/env python3
"""checkdiff.py <template.bit> <map.npz> <ours.bit> <vivado_diff.bit> [pads_out.json] : E2 check 3, frame set of bitdiff.py against Vivado's
write_bitstream -reference_bitfile difference bitstream for the same patch.
Both files are parsed by packet syntax only (bitdiff.frame_writes).  A frame write is (section, start FAR of its FDRI run, offset j, 93 words);
its address is FAR + j when the run stays inside one column (column size from farwalk), else the address model's.  Reports the frames
written by both (same address, same content), only by us, only by Vivado, and whether the Vivado-only frames equal the template frame at
that address (= padding of Vivado's column granularity).  Also reads the lengths of the padding blocks of the Vivado stream."""
import sys, os, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bitdiff as bd, bitpatch, farwalk as fw, framedec as fd

def entries(tm, mp, raw):
    hf, ps, w = bd.words_of(raw); fsi = bd.frame_section_index(tm); out = {}; cross = 0; unk = []
    for si, far, j, fr in bd.frame_writes(w):
        fs = fsi.index(si)
        try: g = bd.geo(tm, mp, fs)
        except AssertionError: g = None             # a section whose anchors do not follow the column model (small sections)
        a = far + j
        p = fw.parts(far); M = g and (g.M.get(p[:3]) or g.Mcol.get((p[0], p[2])))
        if j and g is not None and (M is None or p[3] + j >= M):
            cross += 1
            try:
                r0 = bd.rank_of(g, far); a, how = g.far(r0 + j)
            except ValueError: a = None
            if a is None: a = far + j; unk.append((fs, far, j))        # not certifiable: far + j (a Vivado-only frame can then be misplaced)
        out[(fs, a)] = fr
    if unk: print('  note: %d frames of column-crossing runs could not be certified (placed at FAR + j)' % len(unk))
    return out, w, cross

def main(tpath, mpath, ours, viv, pads_out=None):
    bd.EXTRA_MAPS[:] = os.environ.get('ANCH', '').split()      # maps of other templates of the same device (see bitdiff --anchors)
    tm = bitpatch.Tmpl(tpath); mp = bd.load_map(mpath)
    a, wa, ca = entries(tm, mp, open(ours, 'rb').read()); b, wb, cb = entries(tm, mp, open(viv, 'rb').read())
    common = set(a) & set(b)
    same = sum(1 for k in common if a[k] == b[k])
    only_a = set(a) - set(b); only_b = set(b) - set(a)
    # Vivado-only frames: equal to the template frame at that address?
    dec, _, _, _ = fd.decode(tpath); fsi = bd.frame_section_index(tm); eqt = neq = unaddr = 0
    for (fs, addr) in only_b:
        try: g = bd.geo(tm, mp, fs); r = bd.rank_of(g, addr)
        except (AssertionError, ValueError): unaddr += 1; continue
        if dec[fs]['frames'][r][0] == struct_pack(b[(fs, addr)]): eqt += 1
        else: neq += 1
    print('check 3: ours %d frames, Vivado %d frames' % (len(a), len(b)))
    print('  addressed through the column-crossing model: ours %d, Vivado %d frames' % (ca, cb))
    print('  common addresses %d, equal content %d' % (len(common), same))
    print('  only ours %d, only Vivado %d (of which equal to the template frame: %d, different: %d, not addressable in the model: %d)' % (len(only_a), len(only_b), eqt, neq, unaddr))
    secs_a, _ = bd.sections_of(wa); secs_b, _ = bd.sections_of(wb); secs_t, _ = bd.sections_of(tm.w)
    pw = {}
    for si, s in enumerate(secs_b):
        for (i, k, r, c, p) in s['pk']:
            if k == 'w2' and r == 30 and c > 1000: pw[si] = c
    tp = {}
    for si, s in enumerate(secs_t):
        for (i, k, r, c, p) in s['pk']:
            if k == 'w2' and r == 30 and c > 1000: tp[si] = c
    print('  padding blocks (words), template %s, Vivado diff %s' % (tp, pw))
    ok = same == len(common) and not only_a and neq == 0
    print('RESULT: %s' % ('OURS IS A SUBSET OF VIVADO, equal content, Vivado extra frames equal the template' if ok else 'CHECK FAILED'))
    if pads_out: json.dump(dict(pad_words={str(k): v for k, v in pw.items()}, source=os.path.basename(viv), template=os.path.basename(tpath)), open(pads_out, 'w'))
    return 0 if ok else 1

def struct_pack(fr):
    import struct
    return struct.pack('>93I', *fr)

if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
