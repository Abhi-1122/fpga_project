#!/usr/bin/env python3
"""set_init_vhd.py <tables.vhd> <patch.txt> <out.vhd> : replace the INIT of every LUT6 instance named in the patch file (stdlib only, runs on python 3.6)"""
import re, sys
patch = {}
for l in open(sys.argv[2]):
    p = l.split()
    if len(p) >= 2: patch[p[0]] = p[1].split('h')[1].upper()
n = 0
def sub(m):
    global n
    name = m.group(2)
    if name in patch: n += 1; return '%s%s : LUT6 generic map (INIT => X"%s")' % (m.group(1), name, patch[name])
    return m.group(0)
txt = re.sub(r'^(\s*)(t_\S+) : LUT6 generic map \(INIT => X"[0-9A-Fa-f]+"\)', sub, open(sys.argv[1]).read(), flags=re.M)
open(sys.argv[3], 'w').write(txt)
print('replaced', n, 'of', len(patch))
assert n == len(patch)
