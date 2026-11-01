#!/usr/bin/env python3
"""ffff_inv.py <bitpatch args...> : r2/bitmap/bitpatch.py with the FFFF rule (rule R2 of relayout.py) inverted.
Rule R2: a patched LUT frame whose word 0 low half is FFFF is never merged with a template frame / class of equal content.
Inverted: such frames are treated like any other (merged).  Only the layout (grouping of frames into multi-frame writes) changes, not frame contents.
relayout.py is loaded from r2/bitmap, the single line is replaced in memory, nothing in r2/ is edited."""
import sys, os, types
R2 = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'r2', 'bitmap')
sys.path.insert(0, R2)
LINE = "blocked = (newc[r][0] & 0xffff) == 0xffff"
src = open(os.path.join(R2, 'relayout.py')).read()
assert src.count(LINE) == 1
mod = types.ModuleType('relayout'); mod.__file__ = os.path.join(R2, 'relayout.py')
exec(compile(src.replace(LINE, "blocked = False"), mod.__file__, 'exec'), mod.__dict__)
sys.modules['relayout'] = mod
import bitpatch
bitpatch.main()
