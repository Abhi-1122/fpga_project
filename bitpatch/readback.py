"""readback.py: post-write check of a bitpatch output, independent of the layout / compression model.

The output payload (from the sync word on) is decoded by its own small packet walker into a per-frame image: every FDRI run frame and every
multi-frame-write target is expanded to its frame contents and keyed by (section, rank), rank = position in the address-sorted order of the
section's frames (rank(x) = number of multi-frame-write targets below x plus the frames of the runs that start below x).  The template is
decoded the same way.  Then
  1. every frame that the patch does not touch must equal the template frame (md5 of the 372 bytes),
  2. every touched frame must equal the template frame with the mapped data bits set to the new INIT values and the ECC fields recomputed
     from the ECC columns of the map (byte comparison),
  3. every configuration CRC check of the output must pass (recomputed from the written words; frames already seen in the template
     use the cached contribution of that exact content, other frames are folded word by word),
  4. header length field and SW_CRC must match the payload.
Any failure raises ReadbackError."""
import array, bisect, hashlib, struct, sys
import crc32c_bit as C

FW = 93

class ReadbackError(Exception):
    pass

def _words(b):
    n = len(b) // 4
    w = array.array('I'); w.frombytes(bytes(b[:4 * n]))
    if sys.byteorder == 'little': w.byteswap()
    return w

def _tables(n):
    cols = C.Apow(n)
    t = []
    for k in range(4):
        row = []
        for v in range(256):
            x = 0
            for bit in range(8):
                if v >> bit & 1: x ^= cols[8 * k + bit]
            row.append(x)
        t.append(row)
    return t

def _ap(t, s):
    return t[0][s & 255] ^ t[1][(s >> 8) & 255] ^ t[2][(s >> 16) & 255] ^ t[3][s >> 24]

def frame_key(b):
    return int.from_bytes(hashlib.md5(b).digest()[:8], 'little')

def scan(payload, cache=None, need_crc=False):
    """-> (sections, crc_results); sections = list of dict(runs=[(far,k,byteoff)], groups=[(bufoff,[fars])])"""
    w = _words(payload); mv = memoryview(payload)
    n = len(w)
    i = next(j for j in range(n) if w[j] == 0xAA995566) + 1
    sections = []; cur = {'runs': [], 'groups': []}; far = None; lastreg = None; mfw = None; lastbuf = None
    pend = []; crc = []; body = []; b0 = None
    if need_crc:
        t93 = _tables(93); t14 = _tables(14)
        c14 = C.fold(0, [0] * 14, 10)
        miss = 0
    def evaluate():
        s = 0
        for it in pend:
            if it[0] == 'F':
                off, nf = it[1], it[2]
                for j in range(nf):
                    fb = mv[off + 372 * j: off + 372 * (j + 1)]
                    c = cache.get(frame_key(fb)) if cache is not None else None
                    if c is None: c = C.fold(0, w[(off >> 2) + FW * j:(off >> 2) + FW * (j + 1)], 2)
                    s = _ap(t93, s) ^ c
            elif it[0] == 'Z':
                for _ in range(it[1]): s = _ap(t14, s) ^ c14
            else:
                s = C.fold(s, w[it[1]:it[1] + it[2]], it[3])
        return s
    while i < n:
        h = w[i]
        if h == 0x20000000 or h == 0xFFFFFFFF: i += 1; continue
        t = h >> 29
        if t == 1:
            op = (h >> 27) & 3; reg = (h >> 13) & 0x3FFF; cnt = h & 0x7FF; lastreg = reg
        elif t == 2:
            op = (h >> 27) & 3; reg = lastreg; cnt = h & 0x7FFFFFF
        else:
            i += 1; continue
        p = i + 1; i = p + cnt
        if op != 2 or cnt == 0: continue
        if reg == 5 and cnt == 1 and w[p] == 0x100: b0 = p + 1
        if reg == 4 and cnt == 1 and w[p] == 10 and b0 is not None: body.append((4 * b0, 4 * (p - 1))); b0 = None
        if reg == 1 and cnt == 1:
            far = w[p]
            if need_crc: pend.append(('W', p, 1, 1))
        elif reg == 4 and cnt == 1:
            cmd = w[p]
            if need_crc:
                if cmd == 7: pend = []
                else: pend.append(('W', p, 1, 4))
            if cmd == 2: mfw = [lastbuf, []]; cur['groups'].append(mfw)
            elif cmd == 13:
                if cur['runs'] or cur['groups']: sections.append(cur)
                cur = {'runs': [], 'groups': []}; mfw = None
            else: mfw = None
        elif reg == 2:
            if cnt >= FW:
                nf = cnt // FW
                if nf > 1: cur['runs'].append((far, nf - 1, 4 * p))
                lastbuf = 4 * (p + FW * (nf - 1))
            mfw = None
            if need_crc:
                if cnt % FW == 0: pend.append(('F', 4 * p, cnt // FW))
                else: pend.append(('W', p, cnt, 2))
        elif reg == 10:
            if mfw is None: raise ReadbackError('MFWR outside a multi-frame write')
            mfw[1].append(far)
            if need_crc:
                if cnt == 14 and not any(w[p:p + 14]):
                    if pend and pend[-1][0] == 'Z': pend[-1] = ('Z', pend[-1][1] + 1)
                    else: pend.append(('Z', 1))
                else: pend.append(('W', p, cnt, 10))
        elif reg == 0:
            if need_crc:
                crc.append((p, evaluate() == w[p], w[p])); pend = []
        else:
            if need_crc: pend.append(('W', p, cnt, reg))
    if cur['runs'] or cur['groups']: sections.append(cur)
    scan.body = body
    scan.crcpos = [x[0] for x in crc]
    return sections, crc

def image(payload, sections):
    """per section: (n, off) with off[rank] = byte offset of that frame's content in payload"""
    out = []
    for sec in sections:
        gm = sorted(f for g in sec['groups'] for f in g[1])
        runs = sorted(sec['runs'], key=lambda r: r[0])
        starts = [r[0] for r in runs]; cum = [0]
        for r in runs: cum.append(cum[-1] + r[1])
        n = len(gm) + cum[-1]
        off = [None] * n
        def rk(x): return bisect.bisect_left(gm, x) + cum[bisect.bisect_left(starts, x)]
        anch = []
        for (far, k, o) in sec['runs']:
            r0 = rk(far); anch.append((far, r0))
            for j in range(k):
                if off[r0 + j] is not None: raise ReadbackError('rank %d written twice' % (r0 + j))
                off[r0 + j] = o + 372 * j
        for buf, fars in sec['groups']:
            for f in fars:
                r = rk(f); anch.append((f, r))
                if off[r] is not None: raise ReadbackError('rank %d written twice' % r)
                off[r] = buf
        if any(x is None for x in off): raise ReadbackError('frame image has holes')
        out.append((n, off, anch))
    return out

def _common_prefix(a, b):
    """length of the common prefix of two bytes-like objects (chunked, then bisection inside the first differing chunk)"""
    n = min(len(a), len(b)); step = 1 << 20; lo = 0
    while lo < n and a[lo:min(lo + step, n)] == b[lo:min(lo + step, n)]: lo += step
    if lo >= n: return n
    hi = min(lo + step, n)                     # a[:lo] == b[:lo], first difference in [lo, hi)
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if a[lo:mid] == b[lo:mid]: lo = mid
        else: hi = mid
    return lo

def _common_suffix(a, b):
    return _common_prefix(a[::-1], b[::-1])

def load_cache(path):
    import npzlite
    z = npzlite.load(path)
    return dict(zip(z['key'], z['c'])), z['template_sha256'][0]

def build_cache(payload):
    sections, _ = scan(payload)
    w = _words(payload); mv = memoryview(payload); cache = {}
    for sec in sections:
        offs = [(o, k) for (f, k, o) in sec['runs']] + [(b, 0) for b, f in sec['groups']]
        for o, k in offs:
            for j in range(k + 1):
                fb = mv[o + 372 * j: o + 372 * (j + 1)]
                key = frame_key(fb)
                if key not in cache: cache[key] = C.fold(0, w[(o >> 2) + FW * j:(o >> 2) + FW * (j + 1)], 2)
    return cache

def ecc_slot(lane, j):
    return (45, lane + 4 * j) if j < 8 else (46, lane + 4 * (j - 8))

def expected_frame(tbytes, flips, ecol):
    """template frame bytes + data-bit flips (set of bit positions) -> expected frame bytes, ECC recomputed from the ECC columns"""
    wds = list(struct.unpack('>93I', tbytes)); lane = [0, 0, 0, 0]
    for q in flips:
        wds[q >> 5] ^= 1 << (q & 31); lane[q & 3] ^= ecol[q]
    for L in range(4):
        for j in range(12):
            if lane[L] >> j & 1:
                wi, bi = ecc_slot(L, j); wds[wi] ^= 1 << bi
    return struct.pack('>93I', *wds)

def verify_output(tm, mp, init_new, out_bytes, cache):
    """tm: bitpatch.Tmpl of the template; out_bytes: complete output file; raises ReadbackError"""
    import bitparse as bp, swcrc
    hf, ps = bp.split_header(out_bytes)
    payload = out_bytes[ps:]
    if hf['e_len'] != len(payload): raise ReadbackError('header length field %d != payload %d' % (hf['e_len'], len(payload)))
    if swcrc.stored(hf) != swcrc.sw_crc(payload): raise ReadbackError('SW_CRC does not match the payload')
    if cache is None: cache = build_cache(bytes(tm.pl))
    out_secs, crc = scan(payload, cache, need_crc=True)
    crcpos = list(scan.crcpos)
    bad = [x for x in crc if not x[1]]
    if bad: raise ReadbackError('%d of %d CRC checks fail' % (len(bad), len(crc)))
    tsecs, _ = scan(bytes(tm.pl))
    tbody = list(scan.body)
    if len(crc) != len(tm.segs): raise ReadbackError('CRC check count differs from the template')
    if len(out_secs) != len(tsecs): raise ReadbackError('section count differs from the template')
    oi = image(payload, out_secs); ti = image(bytes(tm.pl), tsecs)
    mvo = memoryview(payload); mvt = memoryview(bytes(tm.pl))
    # expected flips per touched frame, derived from the new INIT values (not from the writer's internal dict)
    flips = {}
    for name, val in init_new.items():
        ci = mp.cellidx[name]; d = val ^ int(mp.tinit[ci])
        for b in range(64):
            if d >> b & 1:
                i = ci * 64 + b
                for (f, q) in ((mp.fi_of[i], mp.q_of[i]), (mp.fi2_of[i], mp.q2_of[i])):
                    if f >= 0:
                        s = flips.setdefault(f, set())
                        s ^= {int(q)}
    touched = {}
    for f, qs in flips.items():
        if qs: touched[mp.lut[f]] = qs
    nfr = 0
    for si, ((no, oo, ao), (nt, ot, at)) in enumerate(zip(oi, ti)):
        if no != nt: raise ReadbackError('section %d: %d frames, template has %d' % (si, no, nt))
        # address consistency: every explicit address of the output and of the template must give one monotone address -> rank map
        allp = sorted(set(ao) | set(at))
        for (f1, r1), (f2, r2) in zip(allp, allp[1:]):
            if f1 == f2 or r1 >= r2: raise ReadbackError('section %d: address/rank inconsistency near FAR %08x' % (si, f2))
        tset = {r for (s, r) in touched if s == si}      # section index of the map is the framedec section order, same order here
        dig_o = [hashlib.md5(mvo[o:o + 372]).digest() for o in oo]
        dig_t = [hashlib.md5(mvt[o:o + 372]).digest() for o in ot]
        if dig_o != dig_t:
            diff = {r for r in range(no) if dig_o[r] != dig_t[r]}
            extra = diff - tset
            if extra: raise ReadbackError('section %d: %d frames changed that the patch does not touch, first rank %d' % (si, len(extra), min(extra)))
        for r in tset:
            exp = expected_frame(bytes(mvt[ot[r]:ot[r] + 372]), touched[(si, r)], mp.ecol)
            if bytes(mvo[oo[r]:oo[r] + 372]) != exp: raise ReadbackError('section %d rank %d: frame differs from template + mapped INIT bits' % (si, r))
            nfr += 1
    # --- everything that is not frame data must be unchanged: mask the CRC check words and the touched frames of sections whose layout
    # did not change, then the streams must be equal (same length), or differ only in one stretch inside a body phase of the template
    A = bytearray(tm.pl); B = bytearray(payload)
    for pos in crcpos: B[4 * pos:4 * pos + 4] = bytes(4)
    for seg in tm.segs: A[4 * seg['crc_idx']:4 * seg['crc_idx'] + 4] = bytes(4)
    for si, ((no, oo, ao), (nt, ot, at)) in enumerate(zip(oi, ti)):
        same_layout = ([(f, k) for (f, k, o) in out_secs[si]['runs']] == [(f, k) for (f, k, o) in tsecs[si]['runs']] and
                       [g[1] for g in out_secs[si]['groups']] == [g[1] for g in tsecs[si]['groups']])
        if same_layout:
            for (s2, r) in touched:
                if s2 == si:
                    A[ot[r]:ot[r] + 372] = bytes(372); B[oo[r]:oo[r] + 372] = bytes(372)
    if len(A) == len(B):
        if A != B: raise ReadbackError('words outside frame data and CRC checks differ from the template (same length)')
        mid = None
    else:
        p = _common_prefix(A, B) // 4 * 4
        sfx = _common_suffix(A, B) // 4 * 4
        mid = (p, len(A) - sfx)
        if mid[1] < mid[0] or len(B) - sfx < p: raise ReadbackError('inconsistent change region')
        if not any(b0 <= mid[0] and mid[1] <= b1 for (b0, b1) in tbody):
            raise ReadbackError('stream changed outside a body phase (bytes %d..%d)' % mid)
    return {'crc_checks': len(crc), 'touched_frames_checked': nfr, 'frames': sum(x[0] for x in oi), 'changed_region_bytes': mid}
