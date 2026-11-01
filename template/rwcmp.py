import sys
a = open(sys.argv[1], 'rb').read(); b = open(sys.argv[2], 'rb').read()
print("%s: %d bytes   %s: %d bytes" % (sys.argv[1], len(a), sys.argv[2], len(b)))
n = min(len(a), len(b)); offs = [i for i in range(n) if a[i] != b[i]]
bits = sum(bin(a[i] ^ b[i]).count("1") for i in offs)
print("  differing bytes %d, bits %d" % (len(offs), bits))
if offs:
    print("  first offsets:", offs[:8], " last:", offs[-3:])
    best = min(((len({(o - base) // 372 for o in offs}), base) for base in range(0, 372, 4)))
    print("  frames (93 words) containing a difference: ~%d" % best[0])
