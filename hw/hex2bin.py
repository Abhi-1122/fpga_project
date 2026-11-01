# out.hex (one 32-bit word per line) -> uint32 LE .bin
import struct, sys
w = [int(l, 16) for l in open(sys.argv[1]) if l.strip()]
open(sys.argv[2], "wb").write(struct.pack("<%dI" % len(w), *w))
print(len(w), "words")
