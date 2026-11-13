#!/usr/bin/env python3
"""cmp_lut_frames.py <tmpl.bit> <ref_A.bit> <map.npz> <bm_tmpl_full.bit> <bm_tmpl_full.bitasm> <bm_A_out.bit>
Position-exact check of the 180 LUT frames: the frame at the same byteman position in the edited output must equal the
frame of the reference stream (contents from framedec.py), and no other frame of byteman's image may differ from its
unedited image."""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bt_common as B, bitpatch as bpm, framedec as fd
tmpl, ref, mapf, bmt, bmasm, bma = sys.argv[1:7]
mp = bpm.Map(mapf); dt = fd.decode(tmpl)[0]; dr = fd.decode(ref)[0]
_, l0 = B.literal_frames(bmt); _, l1 = B.literal_frames(bma); lab = B.asm_labels(bmasm)
where = {}
for i, f in enumerate(l0): where.setdefault(f[2], []).append(i)
same = eccdiff = datadiff = 0; pos = set()
for sec, rank in mp.lut:
    i = where[dt[sec]['frames'][rank][0]][0]; pos.add(i)
    got = l1[i][2]; want = dr[sec]['frames'][rank][0]
    if got == want: same += 1
    else:
        g = struct.unpack('>93I', got); w = struct.unpack('>93I', want)
        bad = [k for k in range(93) if g[k] != w[k]]
        if all(k in (45, 46) for k in bad): eccdiff += 1
        else: datadiff += 1
others = sum(1 for i, (a, b) in enumerate(zip(l0, l1)) if i not in pos and a[2] != b[2])
print('LUT frames: %d equal to reference, %d differ only in ECC words 45/46, %d differ elsewhere' % (same, eccdiff, datadiff))
print('frames of byteman image outside the 180 that changed: %d' % others)
