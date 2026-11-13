#!/usr/bin/env python3
"""bitpatch.py <template.bit> <map.npz> <patch.txt> -o out.bit [--timing]      |      bitpatch.py --selftest <template.bit> <map.npz>

Rewrites LUT6 INIT contents directly in a Vivado ULP partial bitstream (UltraScale+, compressed).  Steps:
  1. data bits of the mapped frames are flipped (map.npz: logical INIT bit -> frame, bit),
  2. the frame ECC fields (words 45 and 46[15:0], four interleaved 12-bit lanes) are updated with the learnt linear columns,
  3. the configuration CRC check words are updated by linearity (delta propagated to the end of the CRC segment),
  4. if frames change equivalence class (zero frame / duplicate of another frame) the section body is re-laid out (relayout.py),
  5. the header field SW_CRC is recomputed; the header time strings are kept from the template.
stdlib only; runs on python >= 3.6.
"""
import sys, os, struct, array, hashlib, time, bisect, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bitparse as bp, crc32c_bit as C, framedec as fd, npzlite, swcrc

FW = 93

def read_patch(path):
    d = {}
    for l in open(path):
        p = l.split()
        if len(p) >= 2: d[p[0]] = int(p[1].split('h')[1], 16)
    return d

def ecc_slot(lane, j):
    """(word, bit) of check bit j (0..11) of lane (data position mod 4)"""
    return (45, lane + 4 * j) if j < 8 else (46, lane + 4 * (j - 8))

_PW = []
def apply_pow(n, x):
    """A^n x for the CRC state map A (columns cached for A^(2^j))"""
    if not _PW:
        _PW.append(C._A)
        for _ in range(27): _PW.append(C._mul(_PW[-1], _PW[-1]))
    j = 0
    while n:
        if n & 1: x = C._apply(_PW[j], x)
        n >>= 1; j += 1
    return x

class Tmpl:
    def __init__(self, path):
        self.raw = open(path, 'rb').read()
        self.sha = hashlib.sha256(self.raw).hexdigest()
        self.hf, self.ps = bp.split_header(self.raw)
        self.hdr = self.raw[:self.ps]
        self.pl = bytearray(self.raw[self.ps:])
        n = len(self.pl) // 4
        self.w = array.array('I'); self.w.frombytes(bytes(self.pl[:4 * n]))
        if sys.byteorder == 'little': self.w.byteswap()
        self.sections = fd.sections(self.w)
        self._crc_segments()

    def _crc_segments(self):
        """CRC segments = runs of register writes between a CRC reset (RCRC command or a CRC check) and the next CRC check"""
        w = self.w; segs = []; cur = None
        for (i, k, r, c, pst) in bp.packets(w, 21):
            if k in ('nop', 'bad', 'r', 'r2'): continue
            if r == 0:
                if cur is not None: cur['crc_idx'] = pst; segs.append(cur)
                cur = None; continue
            if r == 4 and c == 1 and w[pst] == 7:
                cur = {'pst': [], 'pre': [], 'cnt': [], 'tot': 0}; continue
            if cur is None: cur = {'pst': [], 'pre': [], 'cnt': [], 'tot': 0}
            if not cur['pst']: cur['h0'] = i
            cur['pst'].append(pst); cur['pre'].append(cur['tot']); cur['cnt'].append(c); cur['tot'] += c
        self.segs = segs
        self._starts = [s['pst'][0] for s in segs]

    def words_after(self, widx):
        """(segment index, number of CRC-counted words that follow payload word widx inside its segment)"""
        si = bisect.bisect_right(self._starts, widx) - 1
        s = self.segs[si]
        j = bisect.bisect_right(s['pst'], widx) - 1
        assert widx < s['pst'][j] + s['cnt'][j], 'word not inside a write payload'
        return si, s['tot'] - (s['pre'][j] + (widx - s['pst'][j]) + 1)

    def rank_offsets(self, si_sec):
        """word offset (in payload) of every literal frame of section si_sec, keyed by rank"""
        sec = self.sections[si_sec]
        n, rr, gr = fd.rank_table(sec)
        off = {}
        for (far, k, p), r0 in zip(sec.runs, rr):
            for j in range(k): off[r0 + j] = p + FW * j
        return off, sec

class Map:
    def __init__(self, path):
        z = npzlite.load(path)
        self.cells = z['cells']; self.tinit = z['tinit']
        self.lut = list(zip(z['lut_sec'], z['lut_rank']))
        self.lutidx = {k: i for i, k in enumerate(self.lut)}
        self.fi_of = z['fi_of']; self.q_of = z['q_of']; self.fi2_of = z['fi2_of']; self.q2_of = z['q2_of']
        self.ecol = z['ecol']; self.ecc_known = z['ecc_known']
        self.sha = z['template_sha256'][0]
        self.cellidx = {c: i for i, c in enumerate(self.cells)}
        self.anch = list(zip(z['anch_sec'], z['anch_rank'], z['anch_far']))
        self.region = {}; self.tok = {}
        for k in z:
            if k.startswith('region_'): self.region[int(k[7:])] = z[k]
            if k.startswith('tk') and k.endswith('_key'):
                sec = int(k[2:-4])
                self.tok[sec] = {n: z['tk%d_%s' % (sec, n)] for n in ('key', 'len', 'n', 'c')}
        self.bodysecs = sorted(self.region)

def patch(tm, mp, init_new, timing=None):
    """returns (new payload bytearray, report dict)"""
    import relayout as rl
    t0 = time.time(); rep = {}
    flips = {}; nflip = 0
    for name, val in init_new.items():
        ci = mp.cellidx[name]
        d = val ^ mp.tinit[ci]; base = ci * 64
        while d:
            lb = d & -d; b = lb.bit_length() - 1; d ^= lb
            i = base + b; fi = mp.fi_of[i]; q = mp.q_of[i]
            if fi < 0: raise ValueError('INIT bit %d of cell %s has no map entry' % (b, name))
            flips[fi] = flips.get(fi, 0) ^ (1 << q); nflip += 1
            fi2 = mp.fi2_of[i]
            if fi2 >= 0: flips[fi2] = flips.get(fi2, 0) ^ (1 << mp.q2_of[i])
    rep['logical_flips'] = nflip; rep['frames_touched'] = len(flips)
    if timing is not None: timing['flips'] = time.time() - t0
    secs = sorted(set(mp.lut[fi][0] for fi in flips))
    offs = {s: tm.rank_offsets(s)[0] for s in secs}
    w = tm.w
    new_frames = {}
    for fi, mask in flips.items():
        sec, rank = mp.lut[fi]
        woff = offs[sec].get(rank)
        if woff is None: raise NotImplementedError('LUT frame (%d,%d) is not a literal frame in the template' % (sec, rank))
        old = list(w[woff:woff + FW]); new = list(old); ecc = [0, 0, 0, 0]
        m = mask
        while m:
            lb = m & -m; q = lb.bit_length() - 1; m ^= lb
            if not mp.ecc_known[q]: raise ValueError('no ECC column for frame bit %d' % q)
            new[q >> 5] ^= 1 << (q & 31); ecc[q & 3] ^= mp.ecol[q]
        for lane in range(4):
            e = ecc[lane]; j = 0
            while e:
                if e & 1:
                    wi, bi = ecc_slot(lane, j); new[wi] ^= 1 << bi
                e >>= 1; j += 1
        new_frames[(sec, rank)] = (woff, old, tuple(new))
    if timing is not None: timing['frames_ecc'] = time.time() - t0
    # --- class change per section
    relay = None
    for sec in secs:
        fr = {rank: v for (s2, rank), v in new_frames.items() if s2 == sec}
        newc = {rank: v[2] for rank, v in fr.items()}
        if sec in mp.bodysecs:
            L = rl.Layout(tm, mp, sec)
            classes = L.new_classes(newc)
            if [sorted(c) for _, c in L.st['bclass']] != classes:
                if relay is not None: raise NotImplementedError('layout change in two sections')
                relay = (sec, L, newc, classes)
        else:
            simple_check(tm, sec, newc)
    if timing is not None: timing['layout_check'] = time.time() - t0
    pl = bytearray(tm.pl); crc_delta = {}
    for (sec, rank), (woff, old, new) in new_frames.items():
        if relay is not None and sec == relay[0]: continue
        pl[4 * woff:4 * (woff + FW)] = struct.pack('>93I', *new)
        si, after = tm.words_after(woff + FW - 1)
        dc = C.fold(0, old, 2) ^ C.fold(0, new, 2)
        crc_delta[si] = crc_delta.get(si, 0) ^ apply_pow(after, dc)
    for si, d in crc_delta.items():
        ci = tm.segs[si]['crc_idx']
        cur = struct.unpack('>I', bytes(pl[4 * ci:4 * ci + 4]))[0]
        pl[4 * ci:4 * ci + 4] = struct.pack('>I', cur ^ d)
    rep['crc_segments_in_place'] = len(crc_delta)
    if relay is not None:
        pl = apply_relayout(tm, mp, pl, relay, rep)
    rep['relayout'] = relay is not None
    if timing is not None: timing['write'] = time.time() - t0
    return pl, rep

def simple_check(tm, sec, newc):
    """sections without a layout model: refuse if a patched frame could change class"""
    zero = (0,) * FW; seen = set()
    n, rr, gr = fd.rank_table(tm.sections[sec])
    allf = set()
    s = tm.sections[sec]
    for (far, k, p) in s.runs:
        for j in range(k): allf.add(tuple(tm.w[p + FW * j:p + FW * (j + 1)]))
    for g in s.groups: allf.add(tuple(tm.w[g[0]:g[0] + FW]))
    for r, t in newc.items():
        if t == zero or t in seen or t in allf: raise NotImplementedError('patched frame may change class in section %d' % sec)
        seen.add(t)

def apply_relayout(tm, mp, pl, relay, rep):
    import relayout as rl
    sec, L, newc, classes = relay
    st = L.st
    b0, b1 = rl.body_bounds(tm, sec)
    # token list for the new walk
    gi_of = {}
    toks = rl.layout_walk(st['n'], st['pcov'], classes, st['brk'])
    cache = mp.tok[sec]
    kidx = {}
    for i, k in enumerate(cache['key']): kidx[k] = i
    # template token offsets
    toff = [0]
    for ln in cache['len']: toff.append(toff[-1] + ln)
    lutset = set(newc)
    pieces = []; segs = []     # segs: (n, c) per token in order
    nclean = 0
    for tok in toks:
        kind, r0, k, gi = tok
        members = classes[gi] if gi is not None else None
        clean = not any(r in lutset for r in (range(r0, r0 + k) if kind == 'R' else [])) and not (members and any(r in lutset for r in members))
        key = rl.token_key(kind, r0, k, members)
        ti = kidx.get(key) if clean else None
        if ti is not None:
            pieces.append(bytes(pl[4 * (b0 + toff[ti]):4 * (b0 + toff[ti + 1])]))
            segs.append((cache['n'][ti], cache['c'][ti])); nclean += 1
        else:
            words = rl.token_words(L, tok, classes, newc)
            n, c = rl.fold_event(words)
            pieces.append(struct.pack('>%dI' % len(words), *words)); segs.append((n, c))
    body = b''.join(pieces)
    rep['tokens'] = len(toks); rep['tokens_reused'] = nclean
    # CRC of the segment holding the body: prefix state + tokens + suffix
    si = bisect.bisect_right(tm._starts, b0) - 1
    seg = tm.segs[si]
    s_ = 0
    for (i, k, r, c, pst) in bp.packets(tm.w, seg['h0']):
        if i >= b0: break
        if k in ('nop', 'bad', 'r', 'r2') or pst < seg['pst'][0]: continue
        if r == 0: continue
        s_ = C.fold(s_, tm.w[pst:pst + c], r)
    for n, c in segs: s_ = apply_pow(n, s_) ^ c
    for (i, k, r, c, pst) in bp.packets(tm.w, b1):
        if r == 0 and k == 'w': break
        if k in ('nop', 'bad', 'r', 'r2'): continue
        s_ = C.fold(s_, tm.w[pst:pst + c], r)
    newpl = bytearray(pl[:4 * b0]) + body + pl[4 * b1:]
    delta = (len(body) - 4 * (b1 - b0)) // 4
    ci = seg['crc_idx'] + delta
    newpl[4 * ci:4 * ci + 4] = struct.pack('>I', s_)
    rep['body_words_delta'] = delta
    return newpl

def build_output(tm, pl):
    sw = swcrc.sw_crc(bytes(pl))
    a = tm.hf['a']
    old = b'SW_CRC=' + a.split(b'SW_CRC=')[1][:8]
    hdr = tm.hdr.replace(old, b'SW_CRC=' + ('%08x' % sw).encode(), 1)
    hdr = hdr[:-4] + struct.pack('>I', len(pl))
    return hdr + bytes(pl), sw

def crc_ok(payload):
    """recompute every configuration CRC check of a payload from scratch; returns (n_checks, n_bad)"""
    n = len(payload) // 4
    w = array.array('I'); w.frombytes(bytes(payload[:4 * n]))
    if sys.byteorder == 'little': w.byteswap()
    s = 0; chk = bad = 0
    for (i, k, r, c, pst) in bp.packets(w, 21):
        if k in ('nop', 'bad', 'r', 'r2'): continue
        if r == 0:
            chk += 1; bad += (s != w[pst]); s = 0; continue
        if r == 4 and c == 1 and w[pst] == 7: s = 0; continue
        s = C.fold(s, w[pst:pst + c], r)
    return chk, bad

def selftest(tpath, mpath, nsingle=3, seed=1):
    import random
    tm = Tmpl(tpath); mp = Map(mpath)
    assert tm.sha == mp.sha, 'template sha256 differs from the map'
    pl, rep = patch(tm, mp, {})
    out, sw = build_output(tm, pl)
    assert out == tm.raw, 'empty patch does not reproduce the template'
    print('selftest 1 OK: empty patch reproduces the template byte for byte (%d bytes)' % len(out))
    rbk = readback_check(tm, mp, {}, out, mpath)
    print('selftest 1b OK: read-back check of the empty patch passed (%d frames decoded, %d CRC checks)' % (rbk['frames'], rbk['crc_checks']))
    # negative tests: the read-back check must reject wrong outputs
    import readback
    bad = bytearray(tm.pl); bad[len(bad) - 3000000] ^= 1
    badout, _ = build_output(tm, bad)                 # header (length, SW_CRC) made consistent; the configuration CRC is not
    try:
        readback_check(tm, mp, {}, badout, mpath); raise AssertionError('read-back check accepted a corrupted stream')
    except readback.ReadbackError as e:
        print('selftest 1c OK: a one-bit corruption with consistent header is rejected (%s)' % e)
    cname = mp.cells[0]; v1 = int(mp.tinit[0]) ^ 1
    pl1, _ = patch(tm, mp, {cname: v1}); out1, _ = build_output(tm, pl1)
    try:
        readback_check(tm, mp, {cname: int(mp.tinit[0]) ^ 2}, out1, mpath); raise AssertionError('read-back check accepted an output for another patch')
    except readback.ReadbackError as e:
        print('selftest 1d OK: output of one patch is rejected against another patch (%s)' % e)
    import copy
    mp2 = copy.copy(mp); ecol2 = array.array('H', mp.ecol); ecol2[mp.q_of[0]] ^= 1; mp2.ecol = ecol2       # wrong ECC column: stream stays CRC-consistent
    pl2, _ = patch(tm, mp2, {cname: v1}); out2, _ = build_output(tm, pl2)
    try:
        readback_check(tm, mp, {cname: v1}, out2, mpath); raise AssertionError('read-back check accepted a wrong ECC field')
    except readback.ReadbackError as e:
        print('selftest 1e OK: a stream with consistent CRCs but a wrong ECC field is rejected (%s)' % e)
    rnd = random.Random(seed)
    ncell = len(mp.cells)
    picks = [(rnd.randrange(ncell), rnd.randrange(64)) for _ in range(nsingle)]
    dup = [i for i in range(len(mp.fi2_of)) if mp.fi2_of[i] >= 0]
    if dup: picks.append((dup[len(dup) // 2] // 64, dup[len(dup) // 2] % 64))      # a bit stored twice (SLICEM)
    for t, (ci, b) in enumerate(picks):
        name = mp.cells[ci]; val = int(mp.tinit[ci]) ^ (1 << b)
        pl, rep = patch(tm, mp, {name: val})
        out, sw = build_output(tm, pl)
        assert not rep['relayout'] and len(pl) == len(tm.pl), 'single-bit patch changed the layout'
        i = ci * 64 + b; fi = mp.fi_of[i]; q = mp.q_of[i]
        copies = [(fi, q)] + ([(mp.fi2_of[i], mp.q2_of[i])] if mp.fi2_of[i] >= 0 else [])
        nw = array.array('I'); nw.frombytes(bytes(pl[:4 * len(tm.w)]))
        if sys.byteorder == 'little': nw.byteswap()
        diffs = _word_diffs(tm.w, nw)
        offs = {}
        for (f, qq) in copies:
            s2, r2 = mp.lut[f]; offs[f] = tm.rank_offsets(s2)[0][r2]
        data = []; ecc = 0; other = []
        for d in diffs:
            hit = [f for f in offs if offs[f] <= d < offs[f] + FW]
            if not hit: other.append(d); continue
            f = hit[0]; wi = d - offs[f]; x = tm.w[d] ^ nw[d]
            for bit in range(32):
                if x >> bit & 1:
                    if wi == 45 or (wi == 46 and bit < 16): ecc += 1
                    else: data.append((f, wi * 32 + bit))
        crcw = [tm.segs[s]['crc_idx'] for s in range(len(tm.segs))]
        assert sorted(data) == sorted(copies), 'data bits flipped %r, mapped bits %r' % (data, copies)
        assert all(d in crcw for d in other) and 1 <= len(other) <= len(copies), 'unexpected other changed words %r' % other
        sec, rank = mp.lut[fi]
        chk, bad = crc_ok(pl)
        assert bad == 0, 'CRC check failed after single-bit patch'
        assert swcrc.sw_crc(bytes(pl)) == sw
        rbk = readback_check(tm, mp, {name: val}, out, mpath)
        print('selftest 2.%d OK: %s bit %d -> %d physical bit(s) (frame (%d,%d) bit %d%s); %d ECC bits and %d CRC word(s) changed; %d CRC checks verified from scratch; read-back check passed (%d frames decoded, %d touched frames compared)' % (t + 1, name, b, len(copies), sec, rank, q, ' and its copy' if len(copies) > 1 else '', ecc, len(other), chk, rbk['frames'], rbk['touched_frames_checked']))
    print('SELFTEST PASSED')

def _word_diffs(a, b):
    """indices where two equal-length word arrays differ (bytes-level scan, then word index)"""
    ba = a.tobytes(); bb = b.tobytes(); out = []
    if ba == bb: return out
    step = 1 << 16
    for s in range(0, len(ba), step):
        if ba[s:s + step] != bb[s:s + step]:
            for i in range(s // 4, min((s + step) // 4, len(a))):
                if a[i] != b[i]: out.append(i)
    return out

def load_crc_cache(mpath, tm):
    """frame -> CRC contribution cache of the template (maps/<tag>.crc.npz, made by mk_crc_cache.py); None = build it (about 3 s)"""
    import readback
    p = mpath[:-4] + '.crc.npz' if mpath.endswith('.npz') else mpath + '.crc.npz'
    if not os.path.exists(p): return None
    cache, sha = readback.load_cache(p)
    if sha != tm.sha: raise SystemExit('CRC cache %s belongs to another template' % p)
    return cache

def readback_check(tm, mp, init_new, out, mpath):
    import readback
    return readback.verify_output(tm, mp, init_new, out, load_crc_cache(mpath, tm))

def main():
    if len(sys.argv) > 1 and sys.argv[1] == '--selftest':
        return selftest(sys.argv[2], sys.argv[3])
    ap = argparse.ArgumentParser()
    ap.add_argument('template'); ap.add_argument('map'); ap.add_argument('patch')
    ap.add_argument('-o', '--out', required=True); ap.add_argument('--timing', action='store_true')
    ap.add_argument('--no-verify', action='store_true', help='skip the independent read-back check (default: on)')
    a = ap.parse_args()
    T = {}; t0 = time.time()
    tm = Tmpl(a.template); mp = Map(a.map)
    if tm.sha != mp.sha: sys.exit('template sha256 does not match the map')
    T['load'] = time.time() - t0; t1 = time.time()
    pl, rep = patch(tm, mp, read_patch(a.patch), T)
    T['patch'] = time.time() - t1; t2 = time.time()
    out, sw = build_output(tm, pl)
    T['swcrc'] = time.time() - t2
    if not a.no_verify:
        t3 = time.time()
        try:
            import readback
            rb = readback_check(tm, mp, read_patch(a.patch), out, a.map)
        except Exception as e:
            sys.exit('READ-BACK CHECK FAILED, nothing written: %s: %s' % (type(e).__name__, e))
        T['verify'] = time.time() - t3
        rep['readback'] = rb
    open(a.out, 'wb').write(out)
    T['total'] = time.time() - t0
    print('wrote %s (%d bytes) SW_CRC %08x %s' % (a.out, len(out), sw, rep))
    if a.timing: print('timing', {k: round(v, 3) for k, v in T.items()})

if __name__ == '__main__':
    main()
