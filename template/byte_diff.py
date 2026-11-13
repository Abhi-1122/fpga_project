#!/usr/bin/env python3
"""byte_diff.py a.bin b.bin : how local is the change between two bitstreams?
Counts differing bytes/bits and estimates how many 93-word (372-byte) UltraScale+ configuration frames contain a difference
(frame alignment inside the stream is unknown -> pick the alignment that minimises the count; so this is a lower-bound-ish estimate)."""
import sys
a = open(sys.argv[1], 'rb').read(); b = open(sys.argv[2], 'rb').read()
print("sizes", len(a), len(b), "equal size" if len(a) == len(b) else "SIZE DIFFERS")
n = min(len(a), len(b))
offs = [i for i in range(n) if a[i] != b[i]]
bits = sum(bin(a[i] ^ b[i]).count("1") for i in offs)
print("differing bytes:", len(offs), " differing bits:", bits, " of total bits", n * 8, " (%.5f%%)" % (100.0 * bits / (n * 8)))
if offs:
    best = None
    for base in range(0, 372, 4):
        fr = len({(o - base) // 372 for o in offs})
        if best is None or fr < best[0]: best = (fr, base)
    print("estimated frames containing a difference:", best[0], "(alignment offset %d)" % best[1], " = %.1f KB of frame data, total frames in stream ~%d" % (best[0] * 372 / 1024, n // 372))
    print("first/last differing offset:", offs[0], offs[-1])
