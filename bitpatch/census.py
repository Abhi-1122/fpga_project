#!/usr/bin/env python3
"""census.py <tag> <template.bit> <map.npz> name=patchfile ... : E1 frame census (offline, no Vivado).
Per template: frames that hold any table INIT bit; per patch (relative to the template contents = Brand) the frames that change, the runs a
difference bitstream needs (consecutive rank AND address), and the size of the frame payload (runs x (k+1) frames, plus 5 words of FAR/WCFG
command and the FDRI header per run) against the full ULP partial bitstream (file size) and against all frames of the template."""
import sys, os, collections
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bitdiff as bd, bitpatch as bp

def main(tag, tpath, mpath, *pairs):
    bd.EXTRA_MAPS[:] = [p[8:] for p in pairs if p.startswith('anchors=')]; pairs = [p for p in pairs if not p.startswith('anchors=')]
    tm = bp.Tmpl(tpath); mp = bd.load_map(mpath); size = os.path.getsize(tpath)
    import framedec as fd
    nall = sum(fd.rank_table(s)[0] for s in tm.sections)
    secs = collections.Counter(s for s, _ in mp.lut)
    print('CENSUS %s: template %d bytes, %d frames in the %d frame sections; LUT-INIT frames %d (by section %s), logical INIT bits %d' % (tag, size, nall, len(tm.sections), len(mp.lut), dict(secs), len(mp.cells) * 64))
    for p in pairs:
        name, pf = p.split('=')
        fr, nflip = bd.changed_frames(tm, mp, bp.read_patch(pf))
        runs = bd.plan_runs(tm, mp, fr); nr = sum(len(r) for r in runs.values())
        words = sum((len(f) + 1) * 93 + 8 for rs in runs.values() for _, f in rs)       # FAR(2) + CMD WCFG(2) + NOP + FDRI header(1..2) + frames + pad frame
        print('CENSUS %s patch %s: INIT bits changed %d, frames changed %d of %d LUT-INIT frames (%.1f%%), runs %d, frame data %d bytes, with run framing %d bytes = %.3f%% of the full file, %.3f%% of all frames' %
              (tag, name, nflip, len(fr), len(mp.lut), 100.0 * len(fr) / len(mp.lut), nr, len(fr) * 372, words * 4, 100.0 * words * 4 / size, 100.0 * len(fr) / nall))

if __name__ == '__main__':
    main(*sys.argv[1:])
