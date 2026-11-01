"""layout.py: rank-order walk that turns a section's frame classes into runs and multi-frame-write groups (abstract tokens)."""
import framedec as fd

def walk(n, classes):
    """classes: list of sorted rank lists (each len>=2).  Returns tokens in emission order:
    ('R', start, k, grp)  run of k literal frames starting at rank `start`; grp = index in `classes` of a group whose
                          buffer is the run's final (pad) frame, else None
    ('G', None, 0, grp)   group emitted on its own (buffer-only FDRI of 93 words)"""
    first = {}; member = {}
    for gi, c in enumerate(classes):
        first[c[0]] = gi
        for r in c: member[r] = gi
    toks = []; run0 = None; runk = 0
    def flush(grp=None):
        nonlocal run0, runk
        if run0 is not None:
            toks.append(('R', run0, runk, grp)); run0 = None; runk = 0
            return True
        return False
    for r in range(n):
        if r in member:
            if r in first:
                if run0 is not None and run0 + runk == r:
                    flush(first[r])
                else:
                    flush(); toks.append(('G', None, 0, first[r]))
            else:
                flush()
        else:
            if run0 is None: run0 = r
            runk += 1
    flush()
    return toks

def actual_tokens(sec):
    """tokens of an actual decoded section in the same form, plus classes (as sorted rank lists) in stream order of groups"""
    n, rr, gr = fd.rank_table(sec)
    classes = [sorted(g) for g in gr]
    cidx = {tuple(c): i for i, c in enumerate(classes)}
    toks = []
    pending = None
    items = []
    for kind, idx in sec.tokens:
        items.append((kind, idx))
    i = 0
    while i < len(items):
        kind, idx = items[i]
        if kind == 'R':
            k = sec.runs[idx][1]; s = rr[idx]
            # group whose buffer is this run's pad? the group token that follows and whose buffer word index == run pad
            grp = None
            if i + 1 < len(items) and items[i + 1][0] == 'G':
                g = sec.groups[items[i + 1][1]]
                if g[0] == sec.runs[idx][2] + 93 * k: grp = items[i + 1][1]; i += 1
            toks.append(('R', s, k, grp))
        else:
            toks.append(('G', None, 0, idx))
        i += 1
    return n, toks, classes

def body_split(sec, rr, gr):
    """tokens (as in actual_tokens) of the last phase (after the final CTL0 change from 0x400 to 0x100) and the set of
    ranks covered by earlier phases ('prologue')."""
    marks = [i for i, t in enumerate(sec.tokens) if t[0] == 'S']
    # body phase = tokens after the marker with value 0x100
    start = next((i for i in marks if sec.tokens[i][1] == 0x100), None)
    return start

def phase_tokens(sec, which):
    """which='pro' or 'body'.  returns (tokens, covered ranks)"""
    n, rr, gr = fd.rank_table(sec)
    marks = [i for i, t in enumerate(sec.tokens) if t[0] == 'S']
    s100 = next(i for i in marks if sec.tokens[i][1] == 0x100)
    end = next((i for i in marks if i > s100), len(sec.tokens))
    lo, hi = (marks[0] + 1, s100) if which == 'pro' else (s100 + 1, end)
    items = sec.tokens[lo:hi]
    toks = []; cov = set(); i = 0
    while i < len(items):
        kind, idx = items[i]
        if kind == 'R':
            k = sec.runs[idx][1]; s = rr[idx]; grp = None
            for r in range(s, s + k): cov.add(r)
            if i + 1 < len(items) and items[i + 1][0] == 'G' and sec.groups[items[i + 1][1]][0] == sec.runs[idx][2] + 93 * k:
                grp = items[i + 1][1]; i += 1
                for r in gr[grp]: cov.add(r)
            toks.append(('R', s, k, grp))
        elif kind == 'G':
            for r in gr[idx]: cov.add(r)
            toks.append(('G', None, 0, idx))
        i += 1
    return toks, cov
