"""serialize.py: write the body events of one phase of a section (runs + multi-frame-write groups) as bitstream words."""
import struct
NOP = 0x20000000

def hdr1(reg, n): return 0x30000000 | (reg << 13) | n

def fdri(words_len):
    """packet header words for an FDRI write of words_len words"""
    if words_len < 2048: return [hdr1(2, words_len)]
    return [hdr1(2, 0), 0x50000000 | words_len]

def event(first_far, payload, mfw_fars=None, gap=2, first_gap=12, mid_nop=1):
    """payload: list of words (frames incl. trailing buffer/pad frame).  mfw_fars: None for a plain run, else the group's FARs"""
    out = [hdr1(1, 1), first_far, hdr1(4, 1), 1, NOP]
    out += fdri(len(payload)) + list(payload)
    if mfw_fars is None: return out
    out += [hdr1(4, 1), 2] + [NOP] * 62
    for i, f in enumerate(mfw_fars):
        out += [hdr1(1, 1), f] + [NOP] * (first_gap if i == 0 else mid_nop) + [hdr1(10, 14)] + [0] * 14 + [NOP] * gap
    out += [hdr1(4, 1), 0, NOP]
    return out
