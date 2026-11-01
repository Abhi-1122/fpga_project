#!/usr/bin/env python3
"""farwalk.py : device frame address (FAR) of a frame from its rank, using only anchors (rank, FAR pairs that occur explicitly in bitstreams).
Facts verified on 43,905 anchors (REPORT.md, difference bitstream section): FAR is strictly increasing with rank; two consecutive anchors in one
column have rank difference == minor difference (columns are written complete); a column change between rank-adjacent frames always lands on
minor 0.  Column sizes M(bt,row,col) are taken from rank-adjacent anchor pairs that cross a column boundary (M = minor of the first + 1); a column not measured in its own row takes the size measured for the same column index in another row (no conflicts among the measured ones).
FAR(r) is computed by walking from the nearest lower anchor through columns (next present column = next column of that block type that has an anchor in any row);
the result is accepted only if walking on from r to the next higher anchor reproduces that anchor's FAR exactly (two-sided check)."""
import bisect

def parts(f): return (f >> 23 & 7, f >> 17 & 63, f >> 7 & 1023, f & 127)
def mk(bt, row, col, minor): return bt << 23 | row << 17 | col << 7 | minor

class Geo:
    def __init__(self, anchors, share=None):
        """anchors: dict rank -> FAR (one section); share: another Geo of the same device whose column sizes are merged in
        (column sizes are a property of the device; which columns a section contains is not, so the column lists stay per section)"""
        self.A = dict(anchors); self.ks = sorted(self.A)
        ks, A = self.ks, self.A
        assert all(A[a] < A[b] for a, b in zip(ks, ks[1:])), 'FAR not increasing with rank'
        self.M = {}                                  # (bt,row,col) -> frames in the column
        self.cols = {}                               # (bt,row) -> sorted columns that have an anchor
        for a, b in zip(ks, ks[1:]):
            pa, pb = parts(A[a]), parts(A[b])
            if b == a + 1 and pa[:3] != pb[:3]:
                assert pb[3] == 0, 'column change not at minor 0'
                self.M[pa[:3]] = pa[3] + 1
            if pa[:3] == pb[:3]: assert b - a == pb[3] - pa[3], 'hole inside a column'
        for f in A.values():
            p = parts(f); self.cols.setdefault(p[:2], set()).add(p[2])
        allcols = {}                                 # columns of a block type seen in any row: clock-region rows share the column sequence;
        for (bt, row), v in self.cols.items(): allcols.setdefault(bt, set()).update(v)      # a column without any anchor (a CLB column whose frames are all literal) is only known this way
        self.cols = {k: sorted(allcols[k[0]]) for k in self.cols}
        self.Mcol = {}                               # (bt,col) -> M, column sizes are the same in every row where they were measured (checked: 0 conflicts)
        for (bt, row, col), M in self.M.items():
            assert self.Mcol.setdefault((bt, col), M) == M, 'column size differs between rows'
        if share is not None:
            for k, v in share.Mcol.items(): assert self.Mcol.setdefault(k, v) == v, 'column size differs between sections'
            for k, v in share.M.items(): self.M.setdefault(k, v)

    def walk(self, f, n):
        """FAR reached after n frames in rank order from FAR f, or None if a column size is unknown"""
        bt, row, col, m = parts(f)
        while n:
            M = self.M.get((bt, row, col)) or self.Mcol.get((bt, col))
            if M is None: return None
            room = M - 1 - m
            if n <= room: return mk(bt, row, col, m + n)
            n -= room + 1
            cs = self.cols[(bt, row)]; i = bisect.bisect_right(cs, col)
            if i == len(cs): return None
            col, m = cs[i], 0
        return mk(bt, row, col, m)

    def far(self, r):
        """(FAR, how): 'exact' (anchor), 'walked' (two-sided check passed), or (None, reason)"""
        if r in self.A: return self.A[r], 'exact'
        ks = self.ks; i = bisect.bisect_left(ks, r)
        if i == 0 or i == len(ks): return None, 'outside'
        a, b = ks[i - 1], ks[i]
        if parts(self.A[a])[:3] == parts(self.A[b])[:3]: return self.A[a] + (r - a), 'walked'      # same column: rank difference == minor difference
        f = self.walk(self.A[a], r - a)
        if f is None: return None, 'column size unknown (lower side)'
        if self.walk(f, b - r) != self.A[b]: return None, 'two-sided check failed'
        return f, 'walked'
