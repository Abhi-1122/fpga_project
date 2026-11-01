#!/usr/bin/env python3
"""precheck_diff.py <tmpl.bit> <full.bit> <diff.bit> <viv_diff.bit>: pre-submission checks of the bitdiff.py stream (main session, 1 Nov).
1. non-frame command skeleton (all registers except FAR/FDRI/CRC/MFWR and CMD WCFG/MFW/NULL; reg 30 = SLR forwarding, kept with its length)
   equals Vivado's -reference_bitfile stream, and equals the full patched stream apart from reg-30 lengths;
2. SLR-forwarding (reg 30) packets: lengths and filler content equal Vivado's;
3. frame contents, independent decoder: diff writes exactly the frames the patch changes (contents as a set);
4. addresses without the layout model: each frame written equals Vivado's diff at the same address (same column, minor offset)."""
import sys, os, struct
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H + '/../../r2/bitmap', H]
import bitparse as bp, framedec as fd, bitdiff as bd

def words(path):
    b = open(path, 'rb').read(); hf, ps = bp.split_header(b); return bp.words(b, ps)

def skel(w):
    out = []
    for (i, k, r, c, p) in bp.packets(w, w.index(0xAA995566) + 1):
        if k not in ('w', 'w2') or bp.REG.get(r) in ('FAR', 'FDRI', 'CRC', 'MFWR'): continue
        if r == 4:
            v = bp.CMD.get(w[p], w[p])
            if v not in ('WCFG', 'MFW', 'NULL'): out.append(('CMD', v))
        elif r == 30: out.append(('R30', c, sum(x != 0xFFFFFFFF for x in w[p:p + c])))
        else: out.append((r, tuple(w[p:p + c]) if c <= 8 else c))
    return out

def runs(w):
    R = {}
    for si, far, j, fr in bd.frame_writes(w): R.setdefault((si, far), {})[j] = fr
    return R

tp, fp, dp, vp = sys.argv[1:5]
S = {n: skel(words(p)) for n, p in (('tmpl', tp), ('full', fp), ('diff', dp), ('viv', vp))}
noR = lambda s: [x for x in s if x[0] != 'R30']
print('1. skeleton diff == vivado diff:', S['diff'] == S['viv'], '| diff == full (reg 30 aside):', noR(S['diff']) == noR(S['full']), '| full == tmpl:', S['full'] == S['tmpl'])
print('2. reg-30 packets diff:', [x[1:] for x in S['diff'] if x[0] == 'R30'], 'vivado:', [x[1:] for x in S['viv'] if x[0] == 'R30'])
img = lambda p: {(s, r): v[0] for s, d in enumerate(fd.decode(p)[0]) for r, v in d['frames'].items()}
T, F = img(tp), img(fp); chg = {k for k in T if T[k] != F[k]}
D = runs(words(dp)); wr = [struct.pack('>93I', *fr) for x in D.values() for fr in x.values()]
cc = {F[k] for k in chg}
print('3. changed frames', len(chg), 'in sections', sorted({k[0] for k in chg}), '| written', len(wr), '| all written are changed contents:', all(c in cc for c in wr), '| all changed written:', cc <= set(wr))
V = runs(words(vp)); ok = bad = miss = 0
for (si, far), fr in D.items():
    k = max(fr) + 1
    c = [(F0, vf) for (vs, F0), vf in V.items() if vs == si and F0 >> 8 == far >> 8 and F0 <= far and far + k - 1 <= F0 + max(vf)]
    if not c: miss += 1; continue
    F0, vf = c[0]
    for j in range(k): ok, bad = (ok + 1, bad) if vf[far - F0 + j] == fr[j] else (ok, bad + 1)
print('4. frames equal to vivado diff at same address:', ok, 'different:', bad, 'runs not covered:', miss, 'of', len(D))
