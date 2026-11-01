#!/usr/bin/env python3
"""run_heldout.py <tag> <template.bit> <map.npz> <patch_dir> <golden_dir> <name | name=patchfile ...>
For every held-out content set: bitpatch.py output vs the fresh Vivado write_bitstream (golden_dir/<name>.bit).  Writes results/heldout_<tag>.log"""
import sys, subprocess, os, io, time
here = os.path.dirname(os.path.abspath(__file__))
tag, tpl, mp, pdir, gdir = sys.argv[1:6]; names = sys.argv[6:]
log = open(os.path.join(here, 'results', 'heldout_%s.log' % tag), 'w')
def w(s): print(s); log.write(s + '\n'); log.flush()
bad = 0
for n in names:
    pf = os.path.join(pdir, 'patch_%s.txt' % n)
    if '=' in n: n, pf = n.split('=', 1)
    out = '/tmp/hold_%s_%s.bit' % (tag, n)
    t = time.time()
    r = subprocess.run([sys.executable, os.path.join(here, 'bitpatch.py'), tpl, mp, pf, '-o', out, '--timing'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    dt = time.time() - t
    w('=== %s -> %s (patch file %s) bitpatch wall %.2f s' % (tag, n, pf, dt)); w(r.stdout.strip())
    if r.returncode: bad += 1; w('bitpatch FAILED'); continue
    v = subprocess.run([sys.executable, os.path.join(here, 'verify.py'), os.path.join(gdir, n + '.bit'), out], stdout=subprocess.PIPE, universal_newlines=True)
    w(v.stdout.strip()); bad += v.returncode
w('HELD-OUT SUMMARY %s: %d of %d byte-identical' % (tag, len(names) - bad, len(names)))
sys.exit(1 if bad else 0)
