#!/usr/bin/env python3
"""mk_trained_L.py <L_trained.npz> <gen dir with in.hex/in.bin/patch_Brand.txt> <outdir> : trained L from the faithful-model study (families/faithful/L, unpruned IR) -> patch_T.txt for the L template,
golden expected_T.bin (same 65,536 inputs as the other L goldens), the RTL of the traditional (trained-netlist) design, and a Vivado run file for the held-out write."""
import sys, os, json, hashlib
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'families', 'simplified')); sys.path.insert(0, HERE)
import ir as IR, mk_model, mkarch
npz, gen, out = sys.argv[1:4]; os.makedirs(out, exist_ok=True)
m, real = mk_model.load_ir(npz); p = IR.prune(m)
a = json.load(open(os.path.join(HERE, 'L', 'arch.json')))
assert mkarch.src_sha(p['layers']) == a['src_sha256'], 'trained L wiring differs from arch.json'
lines = IR.patch_lines(p)
tmpl_cells = [l.split()[0] for l in open(os.path.join(gen, 'patch_Brand.txt'))]
assert [l.split()[0] for l in lines.splitlines()] == tmpl_cells, 'cell names differ from the template'
open(out + '/patch_T.txt', 'w').write(lines); open(out + '/run_T.txt', 'w').write(lines)
vals = [int(l.strip(), 16) for l in open(os.path.join(gen, 'in.hex'))]
nin = p['nin']; bits = ((np.array(vals, dtype=np.uint64)[:, None] >> np.arange(nin, dtype=np.uint64)) & 1).astype(np.uint8)
ob = IR.golden_bits(p, bits); w = (ob.astype(np.uint32) << np.arange(ob.shape[1], dtype=np.uint32)).sum(1).astype('<u4')
open(out + '/expected_T.bin', 'wb').write(w.tobytes())
IR.emit_rtl(p, out + '/rtl_trained', 'trained')
for tag in ('Brand', 'A'):
    e = np.fromfile(os.path.join(gen, 'expected_%s.bin' % tag), '<u4'); print('expected_T vs %s differ in %d of %d words' % (tag, int((e != w).sum()), len(w)))
print('trained L: neurons %s, cells %d, patch sha256 %s, distinct outputs %d' % ([x['src'].shape[0] for x in p['layers']], len(tmpl_cells), hashlib.sha256(lines.encode()).hexdigest()[:16], len(set(w.tolist()))))
# class prediction accuracy of the golden on the held-in 5000 real test inputs is not computed here (accuracy is reported by the faithful-model study, families/faithful/L/L_trained.json)
