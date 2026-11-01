# Anatomy of the U50 ULP partial bitstream (xcu50-fsvh2104-2-e, Vivado 2025.1)

All statements below were obtained from the bitstreams written by Vivado for the two templates (OpenML `t3`, CERNBox `cbt1`) and for the learning runs of `learn.tcl`. Parser: `bitparse.py`, `framedec.py`; census and diff logs: `results/anatomy_census.txt`, `results/anatomy_diff_t3_A.txt`. No external database covers the part (prjuray, see `RESULTS.md`, A1), so every item was derived from data and checked by script.

## 1. File header

| Item | Value |
|---|---|
| Preamble | `00 09 0f f0 0f f0 0f f0 0f f0 00` then `00 01` |
| Field `a` (len16 + string) | `level0_wrapper;UniqueID=...;ParentID=...;UserID=0XFFFFFFFF;PARTIAL=TRUE;COMPRESS=TRUE;Version=2025.1;SW_CRC=xxxxxxxx` |
| Field `b` | part name `xcu50-fsvh2104-2-e` |
| Field `c` / `d` | date `YYYY/MM/DD` / time `HH:MM:SS` of the write (the only run-dependent fields) |
| Field `e` | 32-bit big-endian payload length in bytes, followed directly by the payload |
| Header size | 196 bytes (t3, cbt1) |
| Payload start | 16 dummy words `FFFFFFFF`, bus-width detect `000000BB 11220044`, two more `FFFFFFFF`, sync word `AA995566` (payload byte 80) |

* Compression is on (`COMPRESS=TRUE`), the file is a partial bitstream (`PARTIAL=TRUE`).
* `SW_CRC` is a plain CRC-32 of the payload (section 5). It does not depend on the date and time fields: a fresh Vivado write of the template and the bitstream inside the v++ xclbin have identical payloads and identical `SW_CRC` (`results/swcrc_check.log`).
* The payload of the Vivado write equals the BITSTREAM section of the v++ xclbin byte for byte (checked for t3 and cbt1 with `xclbinutil --dump-section`); only field `d` (time) differs.

## 2. Command sequence

The payload is a sequence of 9 DESYNC-delimited sections (`results/anatomy_census.txt`). Four of them carry configuration frames (the other five are the short IDCODE, SHUTDOWN/RCRC and 0xFFFFFFFF padding sections that frame the SLR sequence). Packets are type 1 (`0x3000....`, count in bits 10:0) or type 1 with count 0 followed by type 2 (`0x5000....`) for payloads longer than 2047 words. NOP is `0x20000000`.

| Step | Packets |
|---|---|
| Section start | dummy words, bus-width pattern, sync, NOPs, `CMD RCRC`, NOPs |
| Device setup | `IDCODE`, `COR0`, `MASK`, `CTL0`, `CTL1` |
| Frame data | repeated `FAR`, `CMD WCFG`, NOP, `FDRI` (see section 3) |
| Section end | `MASK`/`CTL1` writes, `FAR 07FC0000`, `CRC` check word, `CMD DESYNC` (13), then a type-1 write to register 30 followed by a type-2 packet of `FFFFFFFF` words |
| Big section only | `CMD GRESTORE`, `CMD LFRM`, `CMD START` before the end |

The big section (73,416 frames for both templates) holds the whole user region and, in it, all LUT frames of t3. cbt1 has LUT frames in two sections (24 frames in a 1,532-frame section, 576 in the big one).

## 3. Frames and compression

* Frame length 93 words (372 bytes). The device address (FAR) is `block type[25:23] | row[22:17] | column[16:7] | minor[6:0]`.
* An `FDRI` write of `(k+1)*93` words writes `k` frames to consecutive addresses; the last 93 words are not written, they stay in the frame buffer (the "pad"). A pad of zeros ends an ordinary run.
* **Multi-frame write (MFW).** `CMD MFW` (2), then for every target `FAR`, NOPs, one `MFWR` packet (14 zero words), NOPs. The frame buffer is written to every target. The buffer is either the pad of the run just written (run followed by group) or a separate 93-word `FDRI` (group alone).
* NOP counts are regular: 62 NOPs after `CMD MFW`, 12 before the first `MFWR`, 1 before the others, 2 after each `MFWR` and before `CMD NULL`; for block type 2 (BRAM) groups the gap after `MFWR` is 12. Every group ends with `CMD NULL` and one NOP. A run starts with `FAR`, `CMD WCFG`, one NOP, the `FDRI` header.
* **Class model (verified on every learning stream, `results/layout_check.log`).** Frames with the same content in the same (block type, row) form a class when they occur at least twice. A class is written once, at its first member in address order, as an MFW group listing all members sorted by address; all other frames are literal and are written in runs. Runs are cut where the successor address is not the next device address (84 such cuts in the t3 body, taken from the template); a class whose first member directly follows an open run without a cut takes that run's pad as its buffer. A small prologue (46 frames of special columns, written while `CTL0 = 0x400`) is outside this model and never changes.
* One empirical exception: patched LUT frames whose word 0 low half is `FFFF` are never merged with a template frame or class of equal content, although they form classes among themselves (derived from 9 of the 22 t3 training streams, where it changes the predicted classes; after it was fixed, the one independent set that exercises it, t3 V2, was reproduced byte for byte; the other 12 held-out and validation sets do not exercise it).
* Consequence for updates: a patch normally changes the data of literal frames in place. The layout changes only if a patched frame becomes equal to another frame (for example all-zero tables). In t3 the layout differs from the template in 20 of the 22 non-template training streams and in 6 of the 8 held-out and validation sets whose contents differ from the template (for the all-zero contents 10 of the 180 LUT frames become class members). In cbt1 all 34 streams (26 training, 4 held-out, 4 validation) have the same length, and the layout never changed.

## 4. Frame ECC

Words 45 and 46[15:0] of every frame hold four interleaved 12-bit check fields: bit `4j+L` of word 45 (`j` = 0..7) and bit `4j+L` of word 46 (`j` = 0..3), for lane `L = 0..3`. Lane `L` protects the data bits whose index in the frame is congruent to `L` modulo 4. The change of the check bits caused by a change of data bits is linear (XOR) over GF(2); the 12-bit column of every LUT data position was solved from the training streams with 0 inconsistent equations (`results/learn_t3.log`, `results/learn_cbt1.log`; 15,840 and 60,000 lane fields checked). The same 12-bit column applies to the same index within every lane. Flipping 32 aligned bits of one word leaves the ECC unchanged, which is why the first code run changed no ECC bit.

## 5. Checksums

| Item | Definition | Check |
|---|---|---|
| Configuration CRC | CRC-32C (reflected, polynomial `0x82F63B78`), initial state 0; every register write word is folded in (32 data bits LSB first, then the 5 register-address bits); `CMD RCRC` and each CRC check reset the state; NOPs and packet headers are not counted; the value is checked by a type-1 write to register 0 | recomputed for all 6 CRC checks of t3, cbt1, the A stream and all learning streams (`results/anatomy_census.txt`, `bitpatch.py --selftest`) |
| `SW_CRC` (header) | CRC-32, polynomial `0x04C11DB7`, MSB first, initial value 0, no final xor, over the payload zero-padded to a multiple of 16 bytes | recomputed for 71 streams, 0 mismatches (`results/swcrc_check.log`) |

Both are affine over GF(2). The writer therefore updates the configuration CRC by propagating the change of each patched frame to the end of its CRC segment, and recomputes `SW_CRC` with the C-speed `zlib` CRC (bit-reversed bytes, constants removed through the CRC of an all-zero buffer).

## 6. Template versus patched-to-A (t3, R1 stream `patched_t3A.bit`)

| Item | Result |
|---|---|
| Sizes | 30,488,512 and 30,488,636 bytes (payload 30,488,316 and 30,488,440) |
| Header differences | `SW_CRC` and `e` (length, because the layout changes), date and time |
| Frames that differ (only in the big section) | 180: 178 literal frames with changed data, 2 literal frames that become members of a new two-frame class |
| Bits that differ | 25,077 data bits and 4,079 ECC bits (frame level, after decoding) |
| Configuration CRC words | one of six changes |
| Layout | one run of 56 frames is cut into runs of 48 and 6 frames around a new multi-frame-write group of 2 frames: +2 tokens, +124 bytes |

A plain byte-wise comparison of the two files shows about 13 million differing bytes because everything after the first layout change is shifted by 124 bytes. The earlier statement of "7,699 differing bytes" was measured on a different device (xcvu9p full chip) and is not comparable.
