# N=65536 random 96-bit inputs -> in.bin (16 B LE words, upper 32 bits zero) and in.hex ($readmemh)
import random, struct, sys
N = 65536
r = random.Random(1)
with open("in.bin", "wb") as b, open("in.hex", "w") as h:
    for _ in range(N):
        v = r.getrandbits(96)
        b.write(v.to_bytes(16, "little"))
        h.write("%032x\n" % v)
