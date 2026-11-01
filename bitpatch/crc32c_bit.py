"""Configuration-logic CRC of UltraScale+ (reflected CRC-32C, poly 0x82F63B78): every register write word
(32 data bits LSB first, then 5 register-address bits LSB first) is folded into the state; RCRC resets to 0.
Linear algebra form: s' = A(s) ^ g(d, a),  A = L^37.  Segment contribution c(seg) from state 0 combines as
s = A^n(s) ^ c.  stdlib only."""
POLY = 0x82F63B78

def _L(x):
    return (x >> 1) ^ POLY if x & 1 else x >> 1

def _Ln(x, n):
    for _ in range(n): x = _L(x)
    return x

_T32 = [[_Ln(v << (8 * k), 32) for v in range(256)] for k in range(4)]
_T5 = [[_Ln(v << (8 * k), 5) for v in range(256)] for k in range(4)]

def T32(x):
    t = _T32; return t[0][x & 255] ^ t[1][(x >> 8) & 255] ^ t[2][(x >> 16) & 255] ^ t[3][x >> 24]

def T5(x):
    t = _T5; return t[0][x & 255] ^ t[1][(x >> 8) & 255] ^ t[2][(x >> 16) & 255] ^ t[3][x >> 24]

def step(s, d, a):
    return T5(T32(s ^ d) ^ a)

def fold(s, words, a):
    """fold sequence of 32-bit words written to register a into state s"""
    t0, t1, t2, t3 = _T32; u0, u1, u2, u3 = _T5
    for d in words:
        x = s ^ d
        y = t0[x & 255] ^ t1[(x >> 8) & 255] ^ t2[(x >> 16) & 255] ^ t3[x >> 24] ^ a
        s = u0[y & 255] ^ u1[(y >> 8) & 255] ^ u2[(y >> 16) & 255] ^ u3[y >> 24]
    return s

# --- matrix power A^n on the state (columns as ints) ---
def _apply(cols, x):
    r = 0; i = 0
    while x:
        if x & 1: r ^= cols[i]
        x >>= 1; i += 1
    return r

def _mul(c1, c2):          # (c1 o c2): apply c2 first
    return [_apply(c1, c2[i]) for i in range(32)]

_A = [step(1 << i, 0, 0) for i in range(32)]
_pw = {0: [1 << i for i in range(32)], 1: _A}
_cache = {}

def Apow(n):
    """columns of A^n"""
    if n in _cache: return _cache[n]
    res = [1 << i for i in range(32)]; base = _A; k = n
    while k:
        if k & 1: res = _mul(base, res)
        k >>= 1
        if k: base = _mul(base, base)
    _cache[n] = res; return res

def combine(s, n, c):
    """state after a segment of n words with contribution c (from state 0), starting from s"""
    return _apply(Apow(n), s) ^ c

def bitwise(seq):
    """reference implementation, seq = [(addr, data)]"""
    crc = 0
    for a, d in seq:
        val = (a << 32) | d
        for _ in range(37):
            crc = (crc >> 1) ^ POLY if (crc ^ val) & 1 else crc >> 1
            val >>= 1
    return crc

if __name__ == '__main__':
    import random
    r = random.Random(1)
    seq = [(r.choice([0, 1, 2, 4, 10, 12]), r.getrandbits(32)) for _ in range(300)]
    s = 0
    for a, d in seq: s = step(s, d, a)
    assert bitwise(seq) == s
    # segment combination
    s1 = 0
    for a, d in seq[:100]: s1 = step(s1, d, a)
    c = 0
    for a, d in seq[100:]: c = step(c, d, a)
    assert combine(s1, 200, c) == bitwise(seq)
    print("crc32c_bit selftest ok")
