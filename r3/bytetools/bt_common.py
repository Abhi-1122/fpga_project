"""bt_common.py: glue between byteman's .bitasm listing (frame labels) and r2/bitmap/framedec.py (frame contents).
Labels (b,row,major,minor) come from byteman's own geometry; contents always come from framedec."""
import sys, re, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'r2', 'bitmap'))
import framedec as fd

_PAT = re.compile(r'Writing frame #\d+ \(BlockType=(\d+), GlobalRowAddress=(\d+), MajorAddress=(\d+), MinorAddress=(\d+)\)')

def asm_labels(asm):
    """labels of the frames that a stream really writes (shadow/pad frames skipped), stream order"""
    out = []
    for l in open(asm):
        if 'Writing frame' in l and 'shadow register' not in l:
            out.append(tuple(map(int, _PAT.search(l).groups())))
    return out

def literal_frames(path):
    """framedec: literal (FDRI run) frames in stream order as (section, rank, 372-byte content)"""
    d, w, hf, ps = fd.decode(path)
    out = []
    b = open(path, 'rb').read()
    for si, s in enumerate(d):
        n, rr, gr = fd.rank_table(s['sec'])
        for (far, k, p), r0 in zip(s['sec'].runs, rr):
            for j in range(k):
                out.append((si, r0 + j, s['frames'][r0 + j][0]))
    return d, out

def labelled(path, asm):
    """{(b,r,c,m): content} for literal frames, and {(si,rank): label}; checks the two enumerations have equal length"""
    d, lit = literal_frames(path)
    lab = asm_labels(asm)
    assert len(lab) == len(lit), (len(lab), len(lit))
    return d, {l: f[2] for l, f in zip(lab, lit)}, {(f[0], f[1]): l for l, f in zip(lab, lit)}
