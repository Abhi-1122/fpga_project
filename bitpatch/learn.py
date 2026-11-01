#!/usr/bin/env python3
"""learn.py <harvest.pkl> <cells_info.txt> <patch_dir> <out.npz> <template.bit>
Learns, from the TRAINING streams only (T0, Z, C00.., O, S50, S90, Rnd3, S1), (a) the INIT-bit -> bitstream-bit map and
(b) the per-position ECC columns.  Held-out streams (A, Brand, Bpert, Brand2, H20) are never read here.

map:  code runs C_k set logical bit i=(cell*64+bit) to bit k of (i+1).  A data position q of LUT frame f whose flip pattern
      over the code runs equals (i+1) and which flips in O (all ones) vs Z (all zeros) belongs to logical bit i.
ECC:  words 45 and 46[15:0] of a frame hold 4 interleaved (position mod 4) 12-bit check fields.  Delta-ECC is linear in the
      data flips of the same lane; the 12-bit column of every mapped data position is obtained by Gaussian elimination over
      all training (frame, stream) pairs (0 inconsistencies required).
"""
import sys, pickle, struct, os
import numpy as np

HELD = {'A', 'Brand', 'Bpert', 'Brand2', 'H20'}
ECCPOS = [45 * 32 + b for b in range(32)] + [46 * 32 + b for b in range(16)]
ECC = 0
for p in ECCPOS: ECC |= 1 << p

def vec(frame):
    v = 0
    for i, x in enumerate(struct.unpack('>93I', frame)): v |= x << (32 * i)
    return v

def main(pkl, cells_info, pdir, out, tmpl_path):
    H = pickle.load(open(pkl, 'rb')); S = H['streams']; lut = H['lut']
    train = [n for n in S if n not in HELD]
    print('training streams:', sorted(train))
    cells = [l.split()[0] for l in open(os.path.join(pdir, 'patch_A.txt'))]
    tinit = {l.split()[0]: int(l.split()[3].split('h')[1], 16) for l in open(cells_info)}
    ncell = len(cells); nlog = ncell * 64
    codeb = sorted(n for n in train if n.startswith('C'))
    nb = len(codeb)
    Zv = {k: vec(S['Z']['frames'][k]) for k in lut}
    # --- map
    code = {}
    for j, n in enumerate(codeb):
        for fi, k in enumerate(lut):
            d = (vec(S[n]['frames'][k]) ^ Zv[k]) & ~ECC
            while d:
                lb = d & -d; q = lb.bit_length() - 1; d ^= lb
                code[(fi, q)] = code.get((fi, q), 0) | (1 << j)
    ones = {}
    for fi, k in enumerate(lut):
        d = (vec(S['O']['frames'][k]) ^ Zv[k]) & ~ECC
        while d:
            lb = d & -d; ones[(fi, d.bit_length() - 1 if False else lb.bit_length() - 1)] = 1; d ^= lb
    fi_of = np.full(nlog, -1, np.int32); q_of = np.full(nlog, -1, np.int16); mult = np.zeros(nlog, np.int8)
    fi2_of = np.full(nlog, -1, np.int32); q2_of = np.full(nlog, -1, np.int16)      # second physical copy (SLICEM LUTs store each bit twice)
    bad = 0
    for (fi, q), c in sorted(code.items()):
        i = c - 1
        if c and 0 <= i < nlog and (fi, q) in ones:
            mult[i] += 1
            if mult[i] == 1: fi_of[i] = fi; q_of[i] = q
            elif mult[i] == 2: fi2_of[i] = fi; q2_of[i] = q
            else: raise SystemExit('logical bit with more than two physical copies')
        else: bad += 1
    print('positions with code:', len(code), 'rejected:', bad, 'logical bits mapped:', int((mult > 0).sum()), 'of', nlog,
          'with two physical copies:', int((mult > 1).sum()), 'cells with copies:', len(set(int(i) // 64 for i in np.nonzero(mult > 1)[0])), 'O-only positions (no code):', len([k for k in ones if k not in code]))
    # --- ECC columns
    rows = []
    for n in sorted(train):
        if n == 'Z': continue
        for fi, k in enumerate(lut):
            v = vec(S[n]['frames'][k]) ^ Zv[k]
            rows.append((v & ~ECC, v & ECC))
    positions = sorted(set(int(q) for q in q_of if q >= 0) | set(int(q) for q in q2_of if q >= 0))
    ecol = np.zeros(2976, np.uint16); known = np.zeros(2976, np.uint8); incons = 0
    for lane in range(4):
        eccs = [p for p in ECCPOS if p % 4 == lane]
        lm = 0
        for p in positions:
            if p % 4 == lane: lm |= 1 << p
        basis = {}
        for d, ev in rows:
            e = 0
            for j, p in enumerate(eccs): e |= ((ev >> p) & 1) << j
            d &= lm
            while d:
                pv = d.bit_length() - 1
                if pv in basis: bd, be = basis[pv]; d ^= bd; e ^= be
                else: basis[pv] = (d, e); break
            else:
                if e: incons += 1
        piv = sorted(basis)
        for pv in piv:                       # reduce to RREF
            for q2 in piv:
                if q2 > pv and (basis[q2][0] >> pv) & 1:
                    bd, be = basis[pv]; basis[q2] = (basis[q2][0] ^ bd, basis[q2][1] ^ be)
        for pv in piv:
            d, e = basis[pv]
            if d == 1 << pv: ecol[pv] = e; known[pv] = 1
    print('ECC: positions', len(positions), 'columns determined by elimination', int(known.sum()), 'inconsistent equations', incons)
    # the four lanes use the same code as a function of m = position // 4 (checked on all positions solved in more than one lane)
    colm = {}; clash = 0
    for p in range(2976):
        if known[p]:
            m = p >> 2
            if m in colm and colm[m] != int(ecol[p]): clash += 1
            colm.setdefault(m, int(ecol[p]))
    filled = 0
    for p in positions:
        if not known[p] and (p >> 2) in colm: ecol[p] = colm[p >> 2]; known[p] = 2; filled += 1
    print('ECC: lane-sharing clashes', clash, '; columns filled from another lane:', filled, '; positions still unknown:', sum(1 for p in positions if not known[p]))
    # verification of the complete column table against every training (frame, stream) pair
    bad = 0; tot = 0
    for d, ev in rows:
        pred = [0, 0, 0, 0]; x = d
        while x:
            lb = x & -x; q = lb.bit_length() - 1; x ^= lb
            pred[q & 3] ^= int(ecol[q])
        for lane in range(4):
            eccs = [p for p in ECCPOS if p % 4 == lane]
            e = 0
            for j, p in enumerate(eccs): e |= ((ev >> p) & 1) << j
            tot += 1; bad += (e != pred[lane])
    print('ECC: verification on', tot, 'lane-fields of the training streams, mismatches:', bad)
    # --- layout side data (template geometry, from training streams' explicit FARs only)
    import bisect, hashlib
    import bitpatch as bpch, relayout as rl
    tm = bpch.Tmpl(tmpl_path)
    extra = {}
    A = H['anch']
    asec = []; arank = []; afar = []
    for si, d in sorted(A.items()):
        for r, f in sorted(d.items()): asec.append(si); arank.append(r); afar.append(f)
    extra['anch_sec'] = np.array(asec, np.uint32); extra['anch_rank'] = np.array(arank, np.uint32); extra['anch_far'] = np.array(afar, np.uint32)
    class _M: pass
    mpx = _M(); mpx.anch = list(zip(asec, arank, afar)); mpx.region = {}
    for si, d in sorted(A.items()):
        sec = tm.sections[si]
        if not any(t[0] == 'S' and t[1] == 0x100 for t in sec.tokens): continue
        n = H['streams']['T0']['secn'][si]; ar = sorted(d); reg = np.full(n, 0xffff, np.uint16)
        for r in range(n):
            i = bisect.bisect_right(ar, r) - 1; j = bisect.bisect_left(ar, r)
            lo = d[ar[i]] >> 17 if i >= 0 else None; hi = d[ar[j]] >> 17 if j < len(ar) else None
            if lo == hi and lo is not None: reg[r] = lo
        extra['region_%d' % si] = reg; mpx.region[si] = reg
        Lx = rl.Layout(tm, mpx, si)
        keys, lens, ns, cs = rl.build_cache(Lx)
        extra['tk%d_key' % si] = np.array(keys, np.uint64); extra['tk%d_len' % si] = np.array(lens, np.uint32)
        extra['tk%d_n' % si] = np.array(ns, np.uint32); extra['tk%d_c' % si] = np.array(cs, np.uint32)
        print('section', si, 'body tokens cached:', len(keys), 'ambiguous-region ranks:', int((reg == 0xffff).sum()))
    np.savez_compressed(out, cells=np.array(cells), tinit=np.array([tinit[c] for c in cells], np.uint64),
                        lut_sec=np.array([k[0] for k in lut], np.uint32), lut_rank=np.array([k[1] for k in lut], np.uint32),
                        fi_of=fi_of, q_of=q_of, fi2_of=fi2_of, q2_of=q2_of, ecol=ecol, ecc_known=known,
                        template_sha256=np.array([tm.sha]), **extra)

if __name__ == '__main__':
    main(*sys.argv[1:6])
