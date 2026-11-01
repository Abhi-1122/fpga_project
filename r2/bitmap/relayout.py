"""relayout.py: re-lay out the body of a section when patched frames change equivalence class.

Model (checked against the training streams, see results/layout_check.log):
  * body frames are walked in rank (= address) order.  Frames with identical (region, content) form a class when they occur at
    least twice; the class is written once, at its first member, as a multi-frame-write group (buffer frame + FAR list);
    all other frames are literal and are written in runs.
  * a run ends where the next rank is not the successor address in the device ('break' pairs, taken from the template);
  * a class whose first member directly follows an open run without a break uses the run's final pad frame as its buffer.
Frames of the prologue phase (written before CTL0 := 0x100) never take part.
"""
import struct, bisect
import framedec as fd, layout, serialize as sz

FW = 93

def template_structure(tm, si):
    sec = tm.sections[si]
    n, rr, gr = fd.rank_table(sec)
    body, bcov = layout.phase_tokens(sec, 'body')
    pro, pcov = layout.phase_tokens(sec, 'pro')
    classes = [sorted(g) for g in gr]
    # body classes in stream order, with their template group index
    bclass = []
    for t in body:
        if t[3] is not None: bclass.append((t[3], classes[t[3]]))
    brk = set()
    for i, t in enumerate(body):
        if t[0] == 'G' and i > 0 and body[i - 1][0] == 'R' and body[i - 1][3] is None:
            f = classes[t[3]][0]
            if body[i - 1][1] + body[i - 1][2] == f: brk.add(f - 1)
    rs = sorted((t[1], t[2]) for t in body if t[0] == 'R')
    for (s1, k1), (s2, k2) in zip(rs, rs[1:]):
        if s1 + k1 == s2: brk.add(s2 - 1)
    return dict(n=n, rr=rr, gr=gr, body=body, pcov=pcov, bclass=bclass, brk=brk, sec=sec)

def body_bounds(tm, si):
    sec = tm.sections[si]
    mk = [(t, p) for t, p in zip(sec.tokens, sec.tpos) if t[0] == 'S' and t[1] == 0x100]
    start = mk[0][1] + 2
    import bitparse as bp
    end = None
    for (i, k, r, c, pst) in bp.packets(tm.w, start):
        if r == 4 and c == 1 and tm.w[pst] == 10: end = i; break
    return start, end

def far_table(mp, si):
    return {r: f for (s, r, f) in mp.anch if s == si}

class Layout:
    def __init__(self, tm, mp, si):
        self.tm, self.mp, self.si = tm, mp, si
        self.st = template_structure(tm, si)
        self.sec = self.st['sec']
        self.anch = far_table(mp, si)
        self.region = mp.region[si]
        # template literal frame offsets (words) and class buffers
        off, _ = tm.rank_offsets(si)
        self.lit = {r: o for r, o in off.items() if r not in self.st['pcov']}
        self.cls_buf = {}
        self.cls_fars = {}
        for gi, ranks in self.st['bclass']:
            g = self.sec.groups[gi]
            self.cls_buf[tuple(ranks)] = g[0]
            for r, f in zip(ranks, sorted(g[1])): self.anch[r] = f
        # (the group FAR list is sorted by FAR = by rank, so zip is valid)

    def content(self, r, newc):
        if r in newc: return newc[r]
        o = self.lit.get(r)
        return tuple(self.tm.w[o:o + FW])

    def far_of(self, r):
        a = self.anch
        if r in a: return a[r]
        brk = self.st['brk']
        for d in range(1, 16):
            q = r - d
            if q in a and all((x not in brk) for x in range(q, r)): return a[q] + d
        raise NotImplementedError('FAR of rank %d unknown' % r)

    def new_classes(self, newc):
        """class list (sorted rank lists) after applying new contents of the LUT frames, plus ranks that left the literal set"""
        reg = self.region; w = self.tm.w
        classes = [list(c) for _, c in self.st['bclass']]
        self.bufspec = [self.cls_buf[tuple(c)] for _, c in self.st['bclass']]      # word offset of the class buffer
        idx = {}
        for ci, c in enumerate(classes):
            r0 = c[0]; o = self.cls_buf[tuple(self.st['bclass'][ci][1])]
            idx[(reg[r0], tuple(w[o:o + FW]))] = ci
        lutset = set(newc)
        lit_idx = {}
        for r, o in self.lit.items():
            if r in lutset: continue
            lit_idx.setdefault((reg[r], tuple(w[o:o + FW])), []).append(r)
        for k, v in list(lit_idx.items()):
            if len(v) > 1: raise AssertionError('template has duplicate literal frames that are not a class')
        pending = {}; lutcls = {}
        for r in sorted(lutset):
            key = (reg[r], newc[r])
            blocked = (newc[r][0] & 0xffff) == 0xffff        # EMPIRICAL (R2, see results/layout_check.log)
            if key in lutcls: classes[lutcls[key]].append(r); continue
            if not blocked:
                if key in idx: classes[idx[key]].append(r); continue
                if key in lit_idx:
                    classes.append([lit_idx[key][0], r]); self.bufspec.append(newc[r]); idx[key] = len(classes) - 1; del lit_idx[key]; continue
            if key in pending:
                classes.append([pending.pop(key), r]); self.bufspec.append(newc[r]); lutcls[key] = len(classes) - 1; continue
            pending[key] = r
        order = sorted(range(len(classes)), key=lambda i: classes[i][0])      # (stable) keep list; sort members only
        classes = [sorted(c) for c in classes]
        return classes

    def body_words(self, newc, classes):
        st = self.st
        # content of each class (buffer)
        def cls_content(gi):
            b = self.bufspec[gi]
            return tuple(self.tm.w[b:b + FW]) if isinstance(b, int) else b
        toks = layout_walk(st['n'], st['pcov'], classes, st['brk'])
        out = []
        for (kind, r0, k, gi) in toks:
            members = classes[gi] if gi is not None else None
            fars = [self.far_of(r) for r in members] if members else None
            gap = 12 if fars and (fars[0] >> 23) == 2 else 2
            if kind == 'R':
                payload = []
                for r in range(r0, r0 + k): payload += self.content(r, newc)
                payload += (list(cls_content(gi)) if members else [0] * FW)
                out += sz.event(self.far_of(r0), payload, fars, gap=gap)
            else:
                out += sz.event(fars[0], list(cls_content(gi)), fars, gap=gap)
        return out

def layout_walk(n, pcov, classes, brk):
    member = {}; first = {}
    for gi, c in enumerate(classes):
        first[c[0]] = gi
        for r in c: member[r] = gi
    toks = []; st = [None, 0]
    def flush(grp=None):
        if st[0] is not None:
            toks.append(('R', st[0], st[1], grp)); st[0] = None; st[1] = 0; return True
        return False
    for r in range(n):
        if r in pcov: flush(); continue
        if r in member:
            if r in first:
                if st[0] is not None and st[0] + st[1] == r and (r - 1) not in brk: flush(first[r])
                else: flush(); toks.append(('G', None, 0, first[r]))
            else: flush()
        else:
            if st[0] is not None and (r - 1) in brk: flush()
            if st[0] is None: st[0] = r
            st[1] += 1
    flush()
    return toks


import hashlib, array
import bitparse as bp, crc32c_bit as C

def token_key(kind, r0, k, members):
    m = list(members) if members else []
    d = struct.pack('<%dI' % (3 + len(m)), 1 if kind == 'G' else 0, r0 or 0, k, *m)
    return struct.unpack('<Q', hashlib.md5(d).digest()[:8])[0]

def fold_event(words):
    """(counted words, CRC contribution from state 0) of a list of complete packets"""
    s = 0; n = 0
    for (i, k, r, c, pst) in bp.packets(words, 0):
        if k in ('nop', 'bad', 'r', 'r2'): continue
        s = C.fold(s, words[pst:pst + c], r); n += c
    return n, s

def token_words(L, tok, classes, newc):
    kind, r0, k, gi = tok
    members = classes[gi] if gi is not None else None
    fars = [L.far_of(r) for r in members] if members else None
    gap = 12 if fars and (fars[0] >> 23) == 2 else 2
    if kind == 'R':
        payload = []
        for r in range(r0, r0 + k): payload += L.content(r, newc)
        if members:
            b = L.bufspec[gi]
            payload += list(tuple(L.tm.w[b:b + FW]) if isinstance(b, int) else b)
        else: payload += [0] * FW
        return sz.event(L.far_of(r0), payload, fars, gap=gap)
    b = L.bufspec[gi]
    return sz.event(fars[0], list(tuple(L.tm.w[b:b + FW]) if isinstance(b, int) else b), fars, gap=gap)

def build_cache(L):
    """per template body token: key, number of words, counted words, CRC contribution.  (Computed once per template, stored in the map.)"""
    st = L.st
    classes = [list(c) for _, c in st['bclass']]
    L.bufspec = [L.cls_buf[tuple(c)] for c in classes]
    # map template group index -> index in classes (stream order of body groups)
    gi_of = {gi: ci for ci, (gi, _) in enumerate(st['bclass'])}
    keys = []; lens = []; ns = []; cs = []
    for t in st['body']:
        tok = (t[0], t[1], t[2], gi_of[t[3]] if t[3] is not None else None)
        words = token_words(L, tok, classes, {})
        n, c = fold_event(words)
        mem = classes[tok[3]] if tok[3] is not None else None
        keys.append(token_key(tok[0], tok[1], tok[2], mem)); lens.append(len(words)); ns.append(n); cs.append(c)
    return keys, lens, ns, cs
