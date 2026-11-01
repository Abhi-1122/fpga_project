# R3 Track H: byteman and bitman against `bitpatch.py`

Date: 1 Nov 2026. Workstation (pop-os, Python 3.12, g++ 11.4.0, cmake 3.22.1). Nothing was run on the cluster or the card; no Vivado, no Slurm, no `fpga-submit`. Files: `r3/bytetools/` (glue scripts, this file, `logs/`). Clones, builds and bitstreams are in the scratch directory, not in the repository. All `Python` below is `/usr/bin/python3.12`.

## 1. Summary

| Question | Answer |
|---|---|
| Does byteman (FPT 2022, open source) handle the xcu50 ULP partial of the R2 template? | It recognises the part and reads the file, but it ignores multi-frame writes (all 42,128 class-member frames of the t3 template), and its image of the unchanged template is not equal to the template's frame image. |
| Can it set LUT INIT values? | No. It has word-level edits (`-change word`, with a mask) and no LUT, INIT, ECC or CRC code. With bit positions and ECC words supplied by `r2/bitmap` it edited the 180 LUT frames correctly (180 of 180 equal to the reference, 0 other frame changed in its image). With data bits only, 0 of 180 equal (all 180 differ in the ECC words 45 and 46 only). |
| Equivalent t3 to A update with byteman? | Not equal as a whole. Only the LUT frame edits are equal. The output is an uncompressed, clock-region-row-and-column rectangle (1,892 frames, 709,657 bytes) in a rewritten header; no configuration CRC check word; no difference stream. Not loaded on a card. |
| bitman (DATE 2017)? | Public source not found. A GitHub repository with prebuilt binaries and headers exists (2020). The binary was not run (execution of the unauditable prebuilt binary was blocked by the permission classifier in this session; not worked around). Static evidence only, section 4. |
| Time, t3 to A, workstation, median of 5 | byteman 0.065 s (partial) / 0.111 s (full) for the tool alone, with commands prepared beforehand; `bitpatch.py` 0.738 s without and 1.264 s with the read-back check, producing a stream byte-identical to Vivado's. |

## 2. H1: tools

| Item | Result | Evidence |
|---|---|---|
| byteman source | `https://github.com/FPGA-Research-Manchester/byteman`, commit `24752871a2616dfac36e2e96e27ef221b4413362` (20 Feb 2026, "Build #226"), version 1.3, Apache-2.0; cloned with `--depth 1` | `logs/h2_2d_counts_and_controls.log` (last line) |
| Build files read before building | `CMakeLists.txt`, `src/CMakeLists.txt`: plain `add_executable` and compile definitions; no custom commands, downloads or `execute_process`; `grep` of `src/` for `system(`, `popen`, `exec`, `socket`, `curl`, `fork(`, `getenv` found nothing | shell output at the time, no hit |
| Build | `cmake -DCMAKE_BUILD_TYPE=Release`, `make -j6`, 4.7 s wall, g++ 11.4.0, no install | `logs/byteman_build_make.log`; binary sha256 `c42ff64fe5c90de4d449a806ccd717153d0c8af28a703dd0c02f0b451dd53dea` |
| The prebuilt binaries in the byteman repository (`Binaries/`) | not used | |
| bitman source | none found. DATE 2017 page lists only the PDF. The authors' org (`FPGA-Research-Manchester`) lists three public repositories, none for bitman. `https://github.com/khoapham/bitman` (author Khoa Pham, last commit 27 Mar 2020) holds `bitman.h`, `devices.h`, `README.md`, a tutorial PDF and prebuilt `bitman_linux`, `bitman.exe`, `libbitman.a`, `bitman_linux.so`, but no `.c` files | `logs/h1_bitman_static.log` |
| bitman binary | not executed (see section 1) | |

## 3. H2: capability table, byteman, tested on the real t3 template

Template `tmpl_t3.bit` (sha256 `a3c98d5e...038f`, 30,488,512 bytes, header `COMPRESS=TRUE`, `PARTIAL=TRUE`, part `xcu50-fsvh2104-2-e`); golden A = Vivado `write_bitstream -cell level0_i/ulp` of the A contents, copied from `~/lutnn_r2/bitmap/golden_t3/A.bit` (read-only, scp); bitpatch t3 to A regenerated locally and checked byte-identical to the golden (`logs/h2_2d_counts_and_controls.log`).

| # | Item | byteman | Evidence |
|---|---|---|---|
| 1 | recognises xcu50 / VU35P | yes. Reads the part name, "Initialized device resource string for xcu50"; the device list names `XCU50` and `Alveo U50`; `XCU50()` is an alias of `XCVU35P()` | `logs/h2_1_device.log`; `XUSP_Devices.h:1270-1274`; README device list |
| 2 | parses the compressed multi-frame-write ULP partial | partial. Reads without error (0.04 s), but multi-frame writes are not applied: in `readBitstreamMain` only `WCFG` and `DESYNC` are handled, `MFW` and the `MFWR` register fall into the discard branch (`XCAP/inlineInput.h:312-325`). Measured: the template has 42,128 member frames in multi-frame-write groups (15,981 non-zero), none of which can be in byteman's image. The assembler/disassembler listing is wrong for this stream: 5,791 `FDRI` lines versus 3,878 real FDRI packets, 2,636 "Multiple Frame Write" versus 1,397, 106,676 "Bad instruction" lines (0x3001400E, the `MFWR` header) versus 42,128 `MFWR` packets, and re-assembling the listing fails with `Couldn't parse assembly command: "0X3001400E(BAD INSTRUCTION)"` | `logs/h2_2_assembly.log`, `logs/h2_2b_asm_roundtrip.log`, `logs/h2_2d_counts_and_controls.log` |
| 3 | single frames or bits | yes (word granularity). `-change word <Y>:<X> <blockType> <frameOffset> <wordOffset> <mask> <value>` writes `(mask & value) \| (~mask & old)`; a bit is a one-bit mask. No bounds check on the arguments (`XCAP/inlineChange.h:38-47`). Used: 2,923 commands for t3 to A | `logs/h3_1_byteman_change_full.log` |
| 4 | LUT INIT logical-to-physical map | no. No LUT, INIT, SLICE or ECC code in `src/` (the `LUT_` identifiers are resource-letter tables); an external map is needed. Here `r2/bitmap/maps/t3.npz` | `grep -rn -E "INIT\|LUT6\|SLICE\|ECC\|checksum\|polynom" src README.md` found nothing outside identifier tables |
| 5 | recomputes ECC and CRC | no. The output sequence writes `CMD RCRC` but never writes the `CRC` register (`XUSP_Output.cpp:29-128`), so the output stream has no configuration CRC check word; no ECC code. The header `SW_CRC` and `COMPRESS` fields are not produced (`designName` becomes `<file>;PARTIAL=TRUE;bytemanVersion=1.3:226`, `XCAP/inlineOutput.h:189-195`). Whether a card or `xclbinutil` accepts such a stream was not tested | `logs/h2_6_partial_out.log` (header), sources as cited |
| 6 | writes a partial or difference bitstream | partial: yes, but a rectangle of whole columns at clock-region-row granularity (60 CLB rows, `XUSP_Output.cpp:148-153`), uncompressed (no MFW writer). Difference bitstream: no such command in the help text (`-merge ... XOR` is a buffer operation). The part name in the header is rewritten to `xcu50-fsvh2104-2lv-e` (`XUSP_Devices.cpp:752`) | `logs/h2_6_partial_out.log` |

Side finding (R2 documentation): the FAR field layout in `r2/bitmap/ANATOMY.md` section 3 (block 25:23, row 22:17, column 16:7, minor 6:0) is one bit position off. In the 44,607 FAR values of the t3 template (run starts and multi-frame-write targets) bits 17 and 23 are never set; read as block 26:24, row 23:18, column 17:8, minor 7:0 (byteman's layout, `XUSP_Fabric.h:46-54`) the blocks are {0, 1} and the rows {0, 1, 2, 3}, read as in ANATOMY they are {0, 2} and {0, 2, 4, 6}. In 2,113 of 2,115 template runs whose first frame is unique in byteman's image, byteman's label (column, minor) equals the FAR fields under byteman's layout. `bitpatch.py` does not decode FAR fields, so it is unaffected; `relayout.py:124,179` tests `fars[0] >> 23 == 2` for block type 1, which agrees. Evidence: `logs/h3_4_farlayout_and_placement.log`. (R2 was not edited.)

## 4. bitman, static evidence only

| Item | Finding | Evidence |
|---|---|---|
| Device list in the binary | `strings -a bitman_linux` shows `XCKU025/035/040`, `XCVU9P`, `XCZU3EG`, `XCZU9EG`, "Kintex Ultrascale", "Zynq Ultrascale+"; no string matching `xcu50`, `vu35`, `vu37` or `u50` (0 matches) | `logs/h1_bitman_static.log` |
| LUT editing | README documents `-S COL ROW LUT value_h value_l` ("Set value in the 1 of 8 LUTs at the COL ROW"), with column/row coordinates by family; header declares `change_LUT_content`, `changeLutValueBit`, `Xilinx_Lut_Bit_Offset` | `README.md`, `bitman.h:28-29,` struct at top |
| CRC, ECC, compression, multi-frame write | the words `crc`, `ecc`, `compress`, `mfw`, `multiple` do not occur in `README.md` or `bitman.h` (header only, no source) | `logs/h1_bitman_static.log` |
| Everything else in the table | not tested | binary not run |

Rows 1 to 6 for bitman are therefore "not tested". The statement that bitman does not list xcu50 is limited to the strings of the 2020 binary.

## 5. H3: t3 to A with byteman

Procedure (glue in `r3/bytetools/`): byteman reads `tmpl_t3.bit`; `mkcmds.py` writes the `change word` commands; byteman applies them from stdin and writes its output. Frame labels (block, row, column, minor) come from byteman's listing of its own full output of the template (an uncompressed stream, so the listing is reliable: 152,200 labels, equal to the 152,200 frames decoded by `framedec.py`); each of the 180 LUT frames of the map is found in that listing by its content (unique for all 180). The commands use the map for positions. Two variants:

* V1 `data`: only the mapped INIT bit positions from `r2/bitmap/maps/t3.npz` (`fi_of`, `q_of`), 2,564 commands.
* V2 `full`: every changed word of the 180 frames, including the ECC words 45 and 46, taken from the `bitpatch.py` output (2,923 commands). The ECC columns therefore come from R2, not from byteman.

Contents are always decoded with `r2/bitmap/framedec.py`; no address is used for the multiset comparison (`cmpimg.py`). Control: `bitpatch.py` output versus golden A with the same comparator, `IMAGE EQUAL: True`.

| Check | V1 data only | V2 data + ECC words |
|---|---|---|
| 180 LUT frames equal to the reference frame at the same byteman position (`cmp180.py`) | 0 of 180 (all 180 differ only in words 45/46) | 180 of 180 |
| other frames of byteman's image changed by the edit | 0 | 0 |
| whole image versus golden A (non-zero frame multiset, `cmpimg.py`) | not equal (24,382 reference frames without a match, 12,032 extra) | not equal (24,202, 11,852) |
| same comparison for the unedited template read and written back by byteman | not equal (24,202, 11,852) | same |

The whole-image result is identical for the unedited template, so it is a property of byteman's reading and writing of this stream, not of the edit. Breakdown of the reference: 77,185 frames (35,057 literal, 42,128 multi-frame-write members), 51,034 non-zero (35,053 literal, 15,981 members). byteman's full output has 152,200 frames (two SLR images), 38,684 non-zero. Of the 35,053 non-zero literal frames, 7,666 have no identical frame anywhere in byteman's image (185 whole runs, mostly in rows 2 and 3, columns 328 to 427; at the expected position of the first such run the frames are zero), and 11,852 non-zero frames in its image have contents that do not occur in the stream. Cause not found. Tested and rejected: that the extra frames are run pad frames or multi-frame-write buffers (0 of 11,852, `logs/h3_7_extra_frames.log`). Not tested: FAR column range against byteman's xcu50 column count, SLR switching in its reader. The 15,981 non-zero member frames are explained by the source (section 3, row 2).

Partial output of the edit (`output logic 0:18 120:29`, rows 0 to 1, columns 18 to 46, the smallest rectangle that contains the 180 frames): 709,657 bytes, 1,892 frames (`framedec`: 1 section, complete). The Vivado ULP partial has 77,185 frames in 30.5 MB. The extra 1,712 frames of the rectangle are whole-column frames; whether the ULP stream contains them was not checked, so no claim is made about overwriting shell frames.

Timing, median of 5, workstation, load average 0.6 (`logs/h3_6_timing.log`; xclbin build step not included for either side):

| Step | Median | Runs |
|---|---|---|
| byteman: read template, 2,923 word edits, write partial (rectangle) | 0.065 s | 0.063 to 0.066 s |
| byteman: same, write full-device output (56.6 MB) | 0.111 s | 0.109 to 0.115 s |
| `bitpatch.py` t3 to A, `--no-verify` | 0.738 s | 0.717 to 0.740 s |
| `bitpatch.py` t3 to A, with the read-back check (default) | 1.264 s | 1.260 to 1.268 s |
| `mkcmds.py` (glue: decodes template, bitpatch A and byteman's full output to produce the commands) | 1.169 s | 1.161 to 1.183 s |

The byteman figure covers the tool only: the commands need positions and ECC words that byteman does not compute. In this experiment those came from R2's map and `bitpatch.py` output; no independent computation of the V2 words was written.

## 6. What `bitpatch.py` adds, and what it does not

Measured against byteman on this device and file, `bitpatch.py` adds: the INIT-bit map and the ECC columns for xcu50 (byteman has neither); the application of multi-frame-write groups and the class-layout regeneration when a patch changes a frame's class (byteman does not apply the groups, and its listing is wrong for the stream); the configuration CRC checks and `SW_CRC` of the output (byteman writes none); a compressed output with the template's header, byte-identical to a fresh Vivado write for 17 of 17 held-out sets (R2) and, for t3 to A, re-confirmed here against the golden file; a read-back check by an independent decoder. It does not add: a faster raw edit (byteman's word edits are about ten times faster for the tool alone, 0.065 s versus 0.738 s, with the commands prepared elsewhere); a general device model (a map is valid for one routed template, and building it took 28 Vivado runs in R2, 2.3 h, whereas byteman needs none for word edits); any claim for other devices. byteman's strengths (module cutting, merging and relocation in clock-region granularity for Series 7, UltraScale and UltraScale+) were not tested because they are not the update task. Whether byteman could do the update with a different workflow (decompress the template first, then edit, then recompress) was not tried.

## 7. Not done, doubts

* bitman was not executed; its rows are "not tested".
* No stream made with byteman was loaded on a card or passed to `xclbinutil`; acceptance of a stream without a CRC check word, without `SW_CRC`, with another part-name string, is unknown.
* The unexplained part of the whole-image mismatch (section 5) could be a defect in byteman's handling of this stream, a device-table mismatch for the U50, or a misuse by the commands used here (only `-i`, `-stdin`, `-o`); it was not isolated.
* The 180-frame comparison finds each frame by content in byteman's own output; a position error in byteman's reader that is also present in its writer would not show.
* V2 takes the ECC words from `bitpatch.py`, so V2 equality of the 180 frames says that byteman can write given words, not that it can derive them.
* The ANATOMY FAR-layout correction (section 3) rests on 44,607 FAR values of one template.

## Claims ledger

| Claim | Evidence |
|---|---|
| byteman v1.3 Build #226 at commit 24752871 builds with local g++/cmake in 4.7 s | `logs/byteman_build_make.log`; `logs/h2_2d_counts_and_controls.log` |
| byteman recognises xcu50-fsvh2104-2-e and initialises its device tables | `logs/h2_1_device.log` |
| `XCU50()` is an alias of `XCVU35P()` | `byteman/src/Devices/Xilinx/UltraScalePlus/XUSP_Devices.h:1270-1274` |
| byteman's reader ignores `CMD MFW` and `MFWR` | `byteman/src/Devices/Xilinx/XCAP/inlineInput.h:312-325` |
| The template has 3,878 FDRI packets, 1,397 `CMD MFW`, 42,128 `MFWR`; byteman's listing shows 5,791, 2,636 and 106,676 | `logs/h2_2d_counts_and_controls.log` |
| The byteman assembly of the template cannot be re-assembled | `logs/h2_2b_asm_roundtrip.log` |
| No LUT/INIT/ECC/CRC computation in byteman; output never writes the CRC register | `grep` on `src/` (no hit); `XUSP_Output.cpp:29-128` |
| byteman partial output is rectangular, clock-region-row granular, uncompressed | `XUSP_Output.cpp:148-153`, `XCAP/inlineOutput.h:77-127`; `logs/h2_6_partial_out.log` (1,892 frames, 709,657 bytes) |
| t3 to A with byteman V1: 0 of 180 frames equal (ECC words differ); V2: 180 of 180 equal; no other frame of its image changed | `logs/h3_5_cmp180.log` |
| byteman's image of the unedited template is not equal to the template's frame image (24,202 / 11,852) | `logs/h3_2_cmpimg.log` |
| Control: `bitpatch.py` t3 to A equals golden A (frame multiset and bytes) | `logs/h3_2_cmpimg.log` (first block); `logs/h2_2d_counts_and_controls.log` (`BYTE-IDENTICAL`) |
| Extra frames in byteman's image are not run pads or MFW buffers | `logs/h3_7_extra_frames.log` |
| Timing medians 0.065 s, 0.111 s, 0.738 s, 1.264 s, glue 1.169 s | `logs/h3_6_timing.log` |
| FAR bits 17 and 23 are never set in the template's 44,607 FAR values; byteman's layout fits | `logs/h3_4_farlayout_and_placement.log` |
| bitman: no public source found; binaries and headers at `khoapham/bitman`; no xcu50/VU35P string; not executed | `logs/h1_bitman_static.log`; WebFetch of the DATE 2017 page (no code link) |
| `bitpatch.py` t3 to A byte-identical to Vivado golden; 17 of 17 held-out sets (R2) | `logs/h2_2d_counts_and_controls.log`; `r2/bitmap/RESULTS.md` section 5 |
