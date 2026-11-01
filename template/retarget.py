#!/usr/bin/env python3
"""retarget.py <gendir> <tag>: copy gendir/tmpl -> gendir/tmpl_<tag> with LUT6 INITs replaced from patch_<tag>.txt
(= 'fresh template compile of model <tag>' reference for bitstream equivalence)."""
import re, shutil, sys, os
g, tag = sys.argv[1], sys.argv[2]
dst = f"{g}/tmpl_{tag}"
if os.path.exists(dst): shutil.rmtree(dst)
shutil.copytree(f"{g}/tmpl", dst)
want = {}
for line in open(f"{g}/patch_{tag}.txt"):
    n, v = line.split()
    want[n] = v.split("h")[1]
s = open(f"{dst}/tables.vhd").read()
cnt = 0
def sub(m):
    global cnt
    cnt += 1
    return f'{m.group(1)} : LUT6 generic map (INIT => X"{want[m.group(1)]}")'
s2 = re.sub(r'(t_\d+_\d+_\d+_b\d+_l\d+) : LUT6 generic map \(INIT => X"[0-9A-F]+"\)', sub, s)
assert cnt == len(want), (cnt, len(want))
open(f"{dst}/tables.vhd", "w").write(s2)
print("retargeted", cnt, "cells ->", dst)
