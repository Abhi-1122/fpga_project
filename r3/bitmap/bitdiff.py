#!/usr/bin/env python3
"""bitdiff.py <template.bit> <map.npz> <patch.txt> -o diff.bit [--pads pads.json] [--keep-small]
bitdiff.py --selftest <template.bit> <map.npz> <patch.txt>        (runs the checks of RESULTS.md section E2 on the written file)

Vivado-free difference bitstream.  Header and command skeleton are the template's (same sections, same setup / mask / CTL0 / CTL1 / CRC /
DESYNC packets); the frame-write packets (FAR, WCFG, FDRI, MFW groups) of every section are removed and the frames that differ from the
template are written instead as plain FDRI runs (FAR, CMD WCFG, FDRI k+1 frames; the last, all-zero frame stays in the frame buffer, as in
Vivado's runs), each at its certified frame address (farwalk.py).  The per-frame ECC is the one of r2/bitmap/bitpatch.py (learnt columns).
All configuration CRC check words are recomputed from the written words (reg writes since the last reset, CRC-32C model of
r2/bitmap/crc32c_bit.py), SW_CRC and the length field of the header are recomputed.  The padding blocks (type-2 writes of 0xFFFFFFFF to
register 30 between the frame sections) have the lengths of pads.json (taken from Vivado's own difference bitstream of the template) or,
without it, the template's lengths.  --keep-small keeps the frame events of the sections that contain no changed frame (Vivado's difference
bitstream does that), default drops them.
Sections are found by packet syntax only; the layout model of relayout.py is not used."""
import sys, os, struct, array, json, argparse, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'r2', 'bitmap')); sys.path.insert(0, HERE)
import bitparse as bp, bitpatch, framedec as fd, npzlite, crc32c_bit as C, swcrc
FW = 93

def load_map(path):
    return bitpatch.Map(path)

def changed_frames(tm, mp, init_new):
    """-> ({(sec, rank): (word offset in template payload, old frame tuple, new frame tuple)}, number of logical INIT bit flips)
    Port of r2/bitmap/bitpatch.py patch(), lines 'flips' to 'new_frames' (INIT delta -> mapped data bits -> ECC lanes)."""
    flips = {}; nflip = 0
    for name, val in init_new.items():
        ci = mp.cellidx[name]; d = val ^ mp.tinit[ci]; base = ci * 64
        while d:
            lb = d & -d; b = lb.bit_length() - 1; d ^= lb
            i = base + b; fi = mp.fi_of[i]; q = mp.q_of[i]
            if fi < 0: raise ValueError('INIT bit %d of cell %s has no map entry' % (b, name))
            flips[fi] = flips.get(fi, 0) ^ (1 << q); nflip += 1
            fi2 = mp.fi2_of[i]
            if fi2 >= 0: flips[fi2] = flips.get(fi2, 0) ^ (1 << mp.q2_of[i])
    secs = sorted(set(mp.lut[fi][0] for fi in flips))
    offs = {s: tm.rank_offsets(s)[0] for s in secs}
    w = tm.w; out = {}
    for fi, mask in flips.items():
        if not mask: continue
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
                    wi, bi = bitpatch.ecc_slot(lane, j); new[wi] ^= 1 << bi
                e >>= 1; j += 1
        out[(sec, rank)] = (woff, old, tuple(new))
    return out, nflip


# ------------------------------------------------------------------------------------------------ addresses
def template_anchors(tm, sec):
    """rank -> FAR pairs that the template stream itself states explicitly (run starts and multi-frame-write targets)"""
    s = tm.sections[sec]; n, rr, gr = fd.rank_table(s); a = {}
    for (far, k, p), r0 in zip(s.runs, rr): a[r0] = far
    for g, rk in zip(s.groups, gr):
        for f, r in zip(g[1], rk): a[r] = f
    return a

_GEO = {}
EXTRA_MAPS = []        # maps of other templates of the same device (--anchors): their (rank, FAR) pairs are merged into the big section's address model
def geo(tm, mp, sec):
    """address model of one frame section (farwalk.Geo): anchors from the template and from the map (training streams)"""
    import farwalk
    if sec not in _GEO:
        a = {r: f for s, r, f in mp.anch if s == sec}
        a.update(template_anchors(tm, sec))
        for pth in (EXTRA_MAPS if fd.rank_table(tm.sections[sec])[0] == 73416 else []):  # only the 73,416-frame big section is shared between the templates
                               # device geometry is the same for all templates of one part and region; overlaps must agree
            for s2, r, f in load_map(pth).anch:
                if s2 == 2: assert a.setdefault(r, f) == f, 'anchor conflict with %s at rank %d' % (pth, r)
        big = max(range(len(tm.sections)), key=lambda s: len(tm.sections[s].runs) + len(tm.sections[s].groups))      # the section with most anchors
        if sec != big and big not in _GEO: geo(tm, mp, big)
        _GEO[sec] = farwalk.Geo(a, _GEO.get(big) if sec != big else None)
    return _GEO[sec]

# ------------------------------------------------------------------------------------------------ stream pieces
NOP = 0x20000000

def hdr1(reg, n): return 0x30000000 | (reg << 13) | n

def run_event(far, frames):
    """FAR, CMD WCFG, NOP, FDRI of len(frames)+1 frames (the last, all-zero one stays in the frame buffer, as in Vivado's runs)"""
    pay = [w for f in frames for w in f] + [0] * FW
    n = len(pay)
    fdh = [hdr1(2, n)] if n < 2048 else [hdr1(2, 0), 0x50000000 | n]
    return [hdr1(1, 1), far, hdr1(4, 1), 1, NOP] + fdh + pay

def plan_runs(tm, mp, frames):
    """changed frames -> {section: [(far, [frame tuples])]}.  A run joins only ranks that are consecutive AND have consecutive addresses
    (FAR + 1), so the auto-increment of FDRI never touches a frame that is not written."""
    out = {}
    for sec in sorted(set(s for s, _ in frames)):
        g = geo(tm, mp, sec); runs = []; cur = None
        for r in sorted(r for s, r in frames if s == sec):
            far, how = g.far(r)
            if far is None: raise NotImplementedError('no certified address for frame (%d,%d): %s' % (sec, r, how))
            if cur and cur[2] == r - 1 and cur[3] + 1 == far: cur[1].append(frames[(sec, r)][2]); cur[2] = r; cur[3] = far
            else: cur = [far, [frames[(sec, r)][2]], r, far]; runs.append(cur)
        out[sec] = [(c[0], c[1]) for c in runs]
    return out

def _is_event(w, k, r, c, pst):
    if k not in ('w', 'w2'): return False
    return r in (1, 2, 10) or (r == 4 and k == 'w' and c == 1 and w[pst] in (0, 1, 2))

def sections_of(w):
    """DESYNC-delimited sections of a payload: list of dict(start, end, pk=[(idx, kind, reg, count, payload idx)]) ; the words up to the sync word are not in pk"""
    sync = next(i for i in range(len(w)) if w[i] == 0xAA995566)
    secs = []; cur = dict(start=0, pk=[])
    for (i, k, r, c, pst) in bp.packets(w, sync + 1):
        cur['pk'].append((i, k, r, c, pst))
        if k == 'w' and r == 4 and c == 1 and w[pst] == 13:
            cur['end'] = pst + 1; secs.append(cur); cur = dict(start=pst + 1, pk=[])
    cur['end'] = len(w); secs.append(cur)
    return secs, sync

def frame_section_index(tm):
    """DESYNC section index of every frame-bearing section, in framedec order"""
    secs, _ = sections_of(tm.w)
    return [si for si, s in enumerate(secs) if any(k in ('w', 'w2') and r == 2 and c >= FW for (i, k, r, c, p) in s['pk'])]

def build_payload(tm, runs, pads=None, keep_small=False):
    """-> (payload word list with CRC checks set, info dict)"""
    w = tm.w; secs, sync = sections_of(w); fsi = frame_section_index(tm)
    out = list(w[:sync + 1])
    info = dict(sections=len(secs), dropped_words=0, runs=sum(len(rs) for rs in runs.values()), pad_words={})
    for si, s in enumerate(secs):
        pk = s['pk']; fs = fsi.index(si) if si in fsi else None
        new_ev = []
        if fs in runs:
            for far, fr in runs[fs]: new_ev += run_event(far, fr)
            new_ev += [hdr1(4, 1), 0, NOP]
        drop = [False] * len(pk); lo = hi = None
        if fs is not None and (fs in runs or not keep_small):
            ev = [j for j, (i, k, r, c, p) in enumerate(pk) if _is_event(w, k, r, c, p)]
            fars = [j for j in ev if pk[j][2] == 1]
            if fars:
                lo, hi = fars[0], ev[-1]; prev = False
                for j in range(lo, hi + 1):
                    i, k, r, c, p = pk[j]
                    if k == 'nop': drop[j] = prev
                    elif _is_event(w, k, r, c, p): drop[j] = True; prev = True
                    else: prev = False
        inserted = False
        for j, (i, k, r, c, p) in enumerate(pk):
            if k == 'w2' and r == 30 and c > 1000:                      # padding block: type-2 header + c words of FFFFFFFF
                n = int(pads[str(si)]) if pads and str(si) in pads else c
                info['pad_words'][si] = n; out.append(0x50000000 | n); out.extend([0xFFFFFFFF] * n)
            elif drop[j]: info['dropped_words'] += p + c - i
            else: out.extend(w[i:p + c])
            if j == hi and new_ev: out.extend(new_ev); inserted = True
        if new_ev and not inserted: raise NotImplementedError('section %d has no frame events to anchor the new frames' % si)
    info['crc_checks'] = set_crcs(out)
    return out, info

def set_crcs(W):
    """overwrite every configuration CRC check word with the CRC of the register writes since the last reset (RCRC command or earlier check)"""
    pend = []; n = 0
    sync = next(i for i in range(len(W)) if W[i] == 0xAA995566)
    for (i, k, r, c, pst) in bp.packets(W, sync + 1):
        if k in ('nop', 'bad', 'r', 'r2'): continue
        if r == 0:
            s = 0
            for (p, cc, rr) in pend: s = C.fold(s, W[p:p + cc], rr)
            W[pst] = s; pend = []; n += 1; continue
        if r == 4 and c == 1 and W[pst] == 7: pend = []; continue
        pend.append((pst, c, r))
    return n

def make_diff(tm, mp, init_new, pads=None, keep_small=False):
    frames, nflip = changed_frames(tm, mp, init_new)
    runs = plan_runs(tm, mp, frames)
    W, info = build_payload(tm, runs, pads, keep_small)
    pl = struct.pack('>%dI' % len(W), *W)
    out, sw = bitpatch.build_output(tm, pl)
    info.update(logical_flips=nflip, frames=len(frames), sw_crc='%08x' % sw, bytes=len(out))
    return out, info

# ------------------------------------------------------------------------------------------------ validation (E2 checks 1, 2, 4)
def words_of(raw):
    hf, ps = bp.split_header(raw); pl = raw[ps:]
    w = array.array('I'); w.frombytes(bytes(pl[:4 * (len(pl) // 4)]))
    if sys.byteorder == 'little': w.byteswap()
    return hf, ps, w

def frame_writes(w):
    """every frame written by a payload, from packet syntax only: yields (desync section index, FAR, tuple of 93 words).
    FDRI run of (k+1)*93 words at FAR: k frames at FAR, FAR+1, ... in device order is resolved by the caller (yield (si, far, j, frame));
    multi-frame writes: the 93 words last written by FDRI go to every FAR listed after CMD MFW."""
    secs, sync = sections_of(w)
    for si, s in enumerate(secs):
        far = None; buf = None; mfw = False
        for (i, k, r, c, p) in s['pk']:
            if k not in ('w', 'w2'): continue
            if r == 1 and c == 1: far = w[p]
            elif r == 4 and c == 1: mfw = (w[p] == 2)
            elif r == 2 and c >= FW:
                nf = c // FW
                for j in range(nf - 1): yield si, far, j, tuple(w[p + FW * j:p + FW * (j + 1)])
                buf = tuple(w[p + FW * (nf - 1):p + FW * nf])
            elif r == 10 and mfw: yield si, far, 0, buf

def rank_of(g, far):
    """rank of a frame address in one section (inverse of farwalk.Geo.far, searched from the nearest anchor below)"""
    import bisect
    ks = g.ks; fars = [g.A[k] for k in ks]
    i = bisect.bisect_right(fars, far) - 1
    if i < 0: raise ValueError('address %08x below the first anchor' % far)
    r = ks[i]
    for _ in range(4096):
        f, how = g.far(r)
        if f == far: return r
        if f is not None and f > far: break
        r += 1
    raise ValueError('address %08x not found in the address model' % far)

def apply_diff(tm, mp, diff_raw, tpath):
    """Check 1.  Template image from the independent decoder (framedec: runs and multi-frame writes expanded, keyed by section and rank),
    then every frame write of diff.bit is applied at the rank of its address.  Returns (image {(sec, rank): bytes}, number of frames written)."""
    dec, _, _, _ = fd.decode(tpath)
    img = {(si, r): v[0] for si, d in enumerate(dec) for r, v in d['frames'].items()}
    hf, ps, w = words_of(diff_raw); fsi = frame_section_index(tm); n = 0
    cache = {}
    tsecs, _ = sections_of(tm.w); dsecs, _ = sections_of(w)
    def strip(wd, sec):                                  # section words without the CRC check words
        x = list(wd[sec['start']:sec['end']])
        for (i, k, r, c, p) in sec['pk']:
            if r == 0 and k == 'w': x[p - sec['start']] = 0
        return x
    verbatim = {si for si in fsi if si < len(dsecs) and len(tsecs[si]['pk']) == len(dsecs[si]['pk']) and strip(tm.w, tsecs[si]) == strip(w, dsecs[si])}
    for si, far, j, fr in frame_writes(w):
        if si in verbatim: continue                      # frame section identical to the template section (apart from its CRC word): nothing changes
        fs = fsi.index(si); g = geo(tm, mp, fs)
        r0 = cache.get((fs, far)) or rank_of(g, far)
        cache[(fs, far)] = r0
        if j:                                             # the j-th frame of a run: its address must be the j-th successor
            f2, how = g.far(r0 + j)
            if f2 is None or f2 != far + j: raise ValueError('run crosses a non-consecutive address at frame %d of the run at %08x' % (j, far))
        img[(fs, r0 + j)] = struct.pack('>93I', *fr); n += 1
    return img, n

def image_of(path):
    dec, _, _, _ = fd.decode(path)
    return {(si, r): v[0] for si, d in enumerate(dec) for r, v in d['frames'].items()}

def verify(tm, mp, diff_raw, tpath, golden_path):
    """checks 1 and 2 on a written file.  Returns dict; raises nothing."""
    import readback
    res = {}
    img, n = apply_diff(tm, mp, diff_raw, tpath)
    gold = image_of(golden_path)
    bad = [k for k in gold if img.get(k) != gold[k]]
    res['check1_frames_written'] = n; res['check1_frames_compared'] = len(gold); res['check1_mismatches'] = len(bad)
    hf, ps, w = words_of(diff_raw)
    secs, crc = readback.scan(diff_raw[ps:], None, need_crc=True)
    res['check2_crc_checks'] = len(crc); res['check2_bad'] = sum(1 for x in crc if not x[1])
    chk, badc = bitpatch.crc_ok(diff_raw[ps:])
    res['check2_crc_ok_independent'] = (chk, badc)
    res['header_ok'] = hf['e_len'] == len(diff_raw) - ps and swcrc.stored(hf) == swcrc.sw_crc(diff_raw[ps:])
    res['pass'] = not bad and res['check2_bad'] == 0 and badc == 0 and res['header_ok']
    return res

def load_pads(path):
    return json.load(open(path))['pad_words'] if path else None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('template'); ap.add_argument('map'); ap.add_argument('patch')
    ap.add_argument('-o', '--out'); ap.add_argument('--pads'); ap.add_argument('--keep-small', action='store_true')
    ap.add_argument('--verify', metavar='GOLDEN.bit', help='full patched bitstream (Vivado or bitpatch) to compare the frame image with')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--anchors', nargs='*', default=[], help='maps of other templates of the same device whose frame addresses extend the address model')
    a = ap.parse_args()
    EXTRA_MAPS[:] = a.anchors
    t0 = time.time(); tm = bitpatch.Tmpl(a.template); mp = load_map(a.map)
    if tm.sha != mp.sha: sys.exit('template sha256 does not match the map')
    out, info = make_diff(tm, mp, bitpatch.read_patch(a.patch), load_pads(a.pads), a.keep_small)
    if a.out:
        open(a.out, 'wb').write(out); print('wrote %s (%d bytes, %.2f s) %s' % (a.out, len(out), time.time() - t0, info))
    if a.verify or a.selftest:
        if not a.verify: sys.exit('--selftest needs --verify GOLDEN.bit')
        r = verify(tm, mp, out, a.template, a.verify); print('check 1/2', r)
        assert r['pass'], 'checks failed'
        # check 4: negative test, one data word flipped in a written frame, CRC checks and header made consistent again
        W, _ = build_payload_for_negative(tm, mp, bitpatch.read_patch(a.patch), load_pads(a.pads), a.keep_small)
        pl = struct.pack('>%dI' % len(W), *W); bad_out, _ = bitpatch.build_output(tm, pl)
        r2 = verify(tm, mp, bad_out, a.template, a.verify)
        print('check 4 (one flipped data word, CRCs consistent)', r2)
        assert r2['check1_mismatches'] >= 1 and r2['check2_bad'] == 0, 'negative test did not fail check 1 as intended'
        print('SELFTEST PASSED')

def build_payload_for_negative(tm, mp, init, pads, keep_small):
    frames, _ = changed_frames(tm, mp, init)
    sec, rank = sorted(frames)[len(frames) // 2]
    woff, old, new = frames[(sec, rank)]
    new = list(new); new[7] ^= 0x10; frames[(sec, rank)] = (woff, old, tuple(new))      # a data word of a written frame
    return build_payload(tm, plan_runs(tm, mp, frames), pads, keep_small)

if __name__ == '__main__':
    main()
