"""npzlite.py: read .npz (zip of .npy) with the standard library only (cluster python 3.6 has no usable numpy).
Supports little-endian integer/float arrays, C order, and 'U'/'S' string arrays are returned as lists of str."""
import zipfile, ast, struct, array, io

_TC = {'u1': 'B', 'i1': 'b', 'u2': 'H', 'i2': 'h', 'u4': 'I', 'i4': 'i', 'u8': 'Q', 'i8': 'q', 'f4': 'f', 'f8': 'd'}

def _npy(buf):
    assert buf[:6] == b'\x93NUMPY'
    major = buf[6]
    hl = struct.unpack('<H', buf[8:10])[0] if major == 1 else struct.unpack('<I', buf[8:12])[0]
    off = (10 if major == 1 else 12)
    hd = ast.literal_eval(buf[off:off + hl].decode('latin1')); data = buf[off + hl:]
    d = hd['descr']; shape = hd['shape']
    if d[1] in 'US':
        w = int(d[2:]) * (4 if d[1] == 'U' else 1)
        enc = 'utf-32-le' if d[1] == 'U' else 'latin1'
        return [data[i:i + w].decode(enc).rstrip('\x00') for i in range(0, len(data), w)]
    code = _TC[d[1:]]
    a = array.array(code); a.frombytes(data)
    if code != 'B' and code != 'b' and struct.pack('=H', 1) != struct.pack('<H', 1): a.byteswap()
    return a

def load(path):
    z = zipfile.ZipFile(path)
    return {n[:-4]: _npy(z.read(n)) for n in z.namelist() if n.endswith('.npy')}
