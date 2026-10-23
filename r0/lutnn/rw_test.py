# RapidWright test (Jython): can ConfigArray.updateUserStateBits patch LUT INITs of a routed design's bitstream?
# argv: dcp  base.bit  patch.txt  out_prefix
import sys, java.lang.System as S
from com.xilinx.rapidwright.design import Design
from com.xilinx.rapidwright.bitstream import Bitstream
t0 = S.currentTimeMillis()
def lap(msg):
    global t0
    t = S.currentTimeMillis(); print "TIMING %s %d ms" % (msg, t - t0); t0 = t
dcp, bit, patch, out = sys.argv[1:5]
d = Design.readCheckpoint(dcp); lap("read_dcp")
print "DESIGN part", d.getPartName(), "cells", d.getCells().size()
bs = Bitstream.readBitstream(bit); lap("read_bitstream")
ca = bs.configureArray(); lap("configureArray")
# round trip without changes: plumbing check
bs.updatePacketsFromConfigArray(); bs.writeBitstream(out + "_roundtrip.bit"); lap("write_roundtrip")
idx = {}
for c in d.getCells():
    n = c.getName(); idx[n.split("/")[-1]] = c
lines = [l.split() for l in open(patch) if l.strip()]
print "PATCH lines", len(lines), "cells found", sum(1 for l in lines if l[0] in idx)
changed = 0; noprop = 0
for name, val in lines:
    c = idx.get(name)
    if c is None: continue
    p = c.getProperty("INIT")
    if p is None:
        noprop += 1
        from com.xilinx.rapidwright.edif import EDIFValueType
        c.addProperty("INIT", val, EDIFValueType.STRING)
    else:
        if str(p.getValue()).upper() != val.upper(): changed += 1
        p.setValue(val)
    ca.updateUserStateBits(c)
lap("update_%d_cells(changed=%d, no INIT prop=%d)" % (len(lines), changed, noprop))
bs.updatePacketsFromConfigArray(); bs.writeBitstream(out + "_patched.bit"); lap("write_patched")
print "DONE"
