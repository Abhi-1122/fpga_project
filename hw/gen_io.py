# gen_io.py <bits> <prefix>: N=65536 random <bits>-bit inputs -> <prefix>in.bin (16 B LE words) and <prefix>in.hex ($readmemh)
import random, sys
N, bits, p = 65536, int(sys.argv[1]), sys.argv[2]
r = random.Random(1)
with open(p + "in.bin", "wb") as b, open(p + "in.hex", "w") as h:
    for _ in range(N):
        v = r.getrandbits(bits)
        b.write(v.to_bytes(16, "little"))
        h.write("%032x\n" % v)
