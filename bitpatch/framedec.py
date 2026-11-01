#!/usr/bin/env python3
"""framedec.py: decode a compressed UltraScale+ partial .bit into frames keyed by (section, rank).

rank = position of a frame in the address-sorted order of all frames of its section.  It is computable
without device geometry: runs (FDRI) are intervals of that order, multi-frame-write targets are explicit FARs, so
rank(x) = #(MFW targets with FAR < x) + sum(frames of runs starting before x).  The same frame has the same
(section, rank) in every bitstream of one template, whatever the compression layout.
"""
import sys, bisect
import bitparse as bp

FW = 93


class Section:
    def __init__(self):
        self.runs = []      # (far, k, word_index_of_payload)   k real frames, + 1 pad/buffer frame after them
        self.groups = []    # (buffer_word_index, [fars])       MFW group, buffer = 93 words at word index
        self.tokens = []    # ordered ('R', idx) / ('G', idx) / ('S', ctl0) in stream order
        self.tpos = []      # payload word index of the packet header that produced each token


def sections(w, si=20):
    """split packet stream into sections (at DESYNC); returns list of Section for those holding frame data"""
    secs = []; cur = Section(); far = None; mfw = None; buf = None; last_fdri = None
    for (i, k, r, c, pst) in bp.packets(w, si + 1):
        if k in ('nop', 'bad', 'r', 'r2'): continue
        if r == 1 and c == 1: far = w[pst]
        elif r == 5 and c == 1: cur.tokens.append(('S', w[pst])); cur.tpos.append(i)      # CTL0 write = phase marker
        elif r == 4 and c == 1:
            cmd = w[pst]
            if cmd == 2: mfw = (len(cur.groups), []); cur.groups.append([last_fdri, mfw[1]]); cur.tokens.append(('G', mfw[0])); cur.tpos.append(i)
            elif cmd == 13:
                if cur.runs or cur.groups: secs.append(cur)
                cur = Section(); mfw = None
            else: mfw = None
        elif r == 2 and c >= FW:
            k_ = c // FW - 1
            last_fdri = pst + c - FW
            if k_ > 0:
                cur.tokens.append(('R', len(cur.runs))); cur.tpos.append(i); cur.runs.append((far, k_, pst))
            mfw = None
        elif r == 10:
            mfw[1].append(far)
        elif r == 1:      # FAR write inside MFW list
            far = w[pst]
    if cur.runs or cur.groups: secs.append(cur)
    return secs


def rank_table(sec):
    """returns (frames_total, run_rank0 list aligned with sec.runs, group member ranks list of lists)"""
    gm = sorted(f for g in sec.groups for f in g[1])
    runs_sorted = sorted(range(len(sec.runs)), key=lambda i: sec.runs[i][0])
    starts = [sec.runs[i][0] for i in runs_sorted]
    cum = [0]
    for i in runs_sorted: cum.append(cum[-1] + sec.runs[i][1])
    def rk(x):
        return bisect.bisect_left(gm, x) + cum[bisect.bisect_left(starts, x)]
    run_rank = [rk(r[0]) for r in sec.runs]
    grp_rank = [[rk(f) for f in g[1]] for g in sec.groups]
    return len(gm) + cum[-1], run_rank, grp_rank


def decode(path):
    """returns list per section of dict: n, frames: {rank: (bytes frame, far or None, kind)}"""
    b = open(path, 'rb').read(); hf, ps = bp.split_header(b)
    w = bp.words(b, ps)
    out = []
    for sec in sections(w):
        n, rr, gr = rank_table(sec)
        fr = {}
        for (far, k, p), r0 in zip(sec.runs, rr):
            for j in range(k):
                fr[r0 + j] = (b[ps + 4 * (p + 93 * j): ps + 4 * (p + 93 * (j + 1))], None, 'L')
            fr[r0] = (fr[r0][0], far, 'L')
        for (bw, fars), rs in zip(sec.groups, gr):
            content = b[ps + 4 * bw: ps + 4 * (bw + 93)]
            for f, r in zip(fars, rs):
                fr[r] = (content, f, 'M')
        out.append({'n': n, 'frames': fr, 'sec': sec})
    return out, w, hf, ps


if __name__ == '__main__':
    d, w, hf, ps = decode(sys.argv[1])
    for s in d:
        fr = s['frames']
        print('section frames', s['n'], 'decoded', len(fr), 'complete', set(fr) == set(range(s['n'])))
