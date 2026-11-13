#!/usr/bin/env python3
"""mk_crc_cache.py <template.bit> <out.crc.npz> : contribution to the configuration CRC of every distinct frame content of the template
(used by readback.py to recompute the CRC checks of an output quickly).  Needs numpy."""
import sys, hashlib
import numpy as np
import bitparse as bp, readback as rb
raw = open(sys.argv[1], 'rb').read(); hf, ps = bp.split_header(raw)
cache = rb.build_cache(raw[ps:])
keys = np.array(sorted(cache), np.uint64); c = np.array([cache[k] for k in sorted(cache)], np.uint32)
np.savez_compressed(sys.argv[2], key=keys, c=c, template_sha256=np.array([hashlib.sha256(raw).hexdigest()]))
print('frame contents cached:', len(keys))
