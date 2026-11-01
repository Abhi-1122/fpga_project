#!/usr/bin/env python3
"""heldout_L.py <template.bit> <map.npz> <patch_dir> <golden_dir> <results log> name[=patchfile] ... : bitpatch.py (read-back check ON) against fresh Vivado
write_bitstream goldens, using r2/bitmap/verify.py.  Writes only the given log (R2 run_heldout.py writes into r2/bitmap/results, so it is not used)."""
import sys, os, subprocess, time
R2 = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'r2', 'bitmap')
tpl, mp, pdir, gdir, logp = sys.argv[1:6]; names = sys.argv[6:]
log = open(logp, 'w'); bad = 0
def w(s): print(s); log.write(s + '\n'); log.flush()
for n in names:
    pf = os.path.join(pdir, 'patch_%s.txt' % n)
    if '=' in n: n, pf = n.split('=', 1)
    out = '/tmp/heldL_%s.bit' % n; t = time.time()
    r = subprocess.run([sys.executable, os.path.join(R2, 'bitpatch.py'), tpl, mp, pf, '-o', out, '--timing'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    w('=== L -> %s (patch file %s) bitpatch wall %.2f s' % (n, os.path.basename(pf), time.time() - t)); w(r.stdout.strip()[-1500:])
    if r.returncode: bad += 1; w('bitpatch FAILED'); continue
    v = subprocess.run([sys.executable, os.path.join(R2, 'verify.py'), os.path.join(gdir, n + '.bit'), out], stdout=subprocess.PIPE, universal_newlines=True)
    w(v.stdout.strip()); bad += v.returncode; os.remove(out)
w('HELD-OUT SUMMARY L: %d of %d byte-identical' % (len(names) - bad, len(names)))
sys.exit(1 if bad else 0)
