#!/usr/bin/env python3
"""set_init_v.py <neurons.v> <patch.txt> <out.v> : replace the INIT of every Verilog LUT6 instance named in the patch file (stdlib only, python 3.6)"""
import re, sys
patch = {}
for l in open(sys.argv[2]):
    p = l.split()
    if len(p) >= 2: patch[p[0]] = p[1].split('h')[1].upper()
n = 0
def sub(m):
    global n
    if m.group(1) in patch: n += 1; return "#(.INIT(64'h%s)) %s " % (patch[m.group(1)], m.group(1))
    return m.group(0)
open(sys.argv[3], 'w').write(re.sub(r"#\(\.INIT\(64'h[0-9A-Fa-f]+\)\) (t_\S+?) ", sub, open(sys.argv[1]).read()))
print('replaced', n, 'of', len(patch)); assert n == len(patch)
