#!/usr/bin/env python3
"""harvest.py <dir with *.bit> <out.pkl> [train-only]: decode every bitstream of a learning batch and keep, per stream,
the header, the per-section frame count and the frames that differ from the template stream T0 or from the all-zero stream Z
(= LUT frames) -- (section, rank) -> 372 bytes.  Held-out streams are decoded identically but are only used for verification."""
import sys, os, pickle, glob
import framedec as fd

d, out = sys.argv[1], sys.argv[2]
names = sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(d, '*.bit')))
dec = {}
for n in names:
    D, w, hf, ps = fd.decode(os.path.join(d, n + '.bit'))
    dec[n] = (D, hf)
    print('decoded', n, [s['n'] for s in D], hf['a'].split(b'SW_CRC=')[1][:8])
T0 = dec['T0'][0]; Z = dec['Z'][0]
lut = {}
for si, (t, z) in enumerate(zip(T0, Z)):
    for r in range(t['n']):
        if t['frames'][r][0] != z['frames'][r][0]: lut[(si, r)] = 1
print('LUT frames (T0 != Z):', len(lut))
res = {'lut': sorted(lut), 'streams': {}, 'anch': {}}
lsecs = sorted(set(k[0] for k in lut))
for si in lsecs:
    a = {}
    for n, (D, hf) in dec.items():
        for r, (c, far, kind) in D[si]['frames'].items():
            if far is not None: a.setdefault(r, set()).add(far)
    res['anch'][si] = {r: sorted(v) for r, v in a.items()}
    assert all(len(v) == 1 for v in res['anch'][si].values()), 'a rank has two different FARs'
    res['anch'][si] = {r: v[0] for r, v in res['anch'][si].items()}
for n, (D, hf) in dec.items():
    fr = {k: D[k[0]]['frames'][k[1]][0] for k in lut}
    far = {k: D[k[0]]['frames'][k[1]][1] for k in lut}
    res['streams'][n] = {'hdr': hf, 'frames': fr, 'fars': far, 'secn': [s['n'] for s in D]}
pickle.dump(res, open(out, 'wb'))
