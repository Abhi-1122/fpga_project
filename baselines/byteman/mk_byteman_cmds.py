#!/usr/bin/env python3
"""mk_byteman_cmds.py: byteman `-change word` commands for the t3 -> A update.
  mk_byteman_cmds.py <tmpl.bit> <map.npz> <patch_A.txt> <bitpatch_A.bit> <bm_tmpl_full.bit> <bm_tmpl_full.bitasm> <out_prefix>
Frame labels (b,row,major,minor) come from byteman's own listing of its full output of the template (a stream byteman
writes without multi-frame writes, so its listing is reliable); the 180 LUT frames are found there by content.
Writes <prefix>_data.cmds  (V1: only the mapped INIT data bits, map.npz fi_of/q_of)
       <prefix>_full.cmds  (V2: every changed word of the 180 frames, ECC words included, taken from the bitpatch output)"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bt_common as B
import bitpatch as bpm        # bitpatch (path set in bt_common)
import framedec as fd

tmpl, mapf, patchf, abit, bmfull, bmasm, pre = sys.argv[1:8]
mp = bpm.Map(mapf)
dt, _, _, _ = fd.decode(tmpl); da, _, _, _ = fd.decode(abit)
_, lit = B.literal_frames(bmfull); lab = B.asm_labels(bmasm); assert len(lab) == len(lit)
where = {}
for l, f in zip(lab, lit): where.setdefault(f[2], []).append(l)
CLB_ROWS = 60
def words(b): import struct; return struct.unpack('>93I', b)
def cmd(lbl, w, mask, val):
    b, r, c, m = lbl
    return 'change word %d:%d %d %d %d 0x%08X 0x%08X\n' % (r * CLB_ROWS, c, b, m, w, mask, val)
# V1: data bits from the map
init_new = bpm.read_patch(patchf); flips = {}
for name, val in init_new.items():
    ci = mp.cellidx[name]; d = val ^ mp.tinit[ci]
    for bit in range(64):
        if d >> bit & 1:
            i = ci * 64 + bit; flips[(mp.fi_of[i])] = flips.get(mp.fi_of[i], 0) ^ (1 << mp.q_of[i])
v1 = []; v2 = []; labels = []; n1 = n2 = 0
for fi, (sec, rank) in enumerate(mp.lut):
    old = dt[sec]['frames'][rank][0]; new = da[sec]['frames'][rank][0]
    cand = where.get(old, [])
    assert len(cand) == 1, ('frame label not unique', sec, rank, len(cand))
    lbl = cand[0]; labels.append(lbl)
    ow, nw = words(old), words(new)
    for w in range(93):
        if ow[w] != nw[w]: v2.append(cmd(lbl, w, 0xFFFFFFFF, nw[w])); n2 += 1
    msk = flips.get(fi, 0)
    for w in range(93):
        x = (msk >> (32 * w)) & 0xFFFFFFFF
        if x: v1.append(cmd(lbl, w, x, nw[w] & x)); n1 += 1   # set only the mapped bits to their final value
open(pre + '_data.cmds', 'w').writelines(v1); open(pre + '_full.cmds', 'w').writelines(v2)
rows = sorted(set(l[1] for l in labels)); cols = sorted(set(l[2] for l in labels))
print('LUT frames', len(labels), 'rows', rows, 'cols', cols[0], cols[-1], 'blocktypes', set(l[0] for l in labels))
print('data-only commands', n1, 'full-word commands', n2)
