# R2 Track A: seconds-scale LUT updates without Vivado (U50, xcu50-fsvh2104-2-e, Vivado 2025.1)

Date: 31 Oct to 1 Nov 2026. Cluster work directory: `~/lutnn_r2/bitmap/`. Every number below comes from a file under `r2/bitmap/results/` or from the command given in the claims ledger at the end. Track A made no `fpga-submit` call of any kind; the card runs of section 9 were done afterwards by the main session.

## 1. Summary

A Python writer (`bitpatch.py`, standard library only) produces the ULP partial bitstream of an updated model directly from the routed template's bitstream. For both templates it matched a fresh Vivado `write_bitstream -cell level0_i/ulp` byte for byte from the first byte after the header to the end of the file, for all 17 content sets that were never used for learning. The header differs only in the date and time fields, which the writer copies from the template.

| Item | Result |
|---|---|
| A5.1 held-out byte identity, t3 (OpenML) | PASS: A, Brand, Bpert, Brand2 (the plan's sets) and 5 extra sets (H20, V1 to V4): 9 of 9 identical |
| A5.1 held-out byte identity, cbt1 (CERNBox) | PASS: A and Brand (plan) and 6 extra sets (Bpert, H20, V1 to V4): 8 of 8 identical |
| A5.2 map coverage | PASS: all 781 (t3) and 5,416 (cbt1) cells named in the patch files have all 64 INIT bits mapped |
| A5.3 timing, patch plus `xclbinutil`, median of 5 | with the read-back check (default): t3 3.17 s, cbt1 3.32 s; without it (`--no-verify`): 2.09 s and 2.07 s; same node, loaded (load average 4.4). An earlier run on a quiet node without the check gave 1.53 s for both. Vivado patch path 524.7 s and 541.4 s in R1: 166 to 261 times faster, depending on the figure used |
| A5.4 card runs | not run by Track A (no gate contact by the subagent). The main session ran both bitpatch-built xclbins on the U50 on 1 Nov: t3 to A and cbt1 to A both PASS with 0 mismatches against their expected output (section 9) |
| Read-back check (added after review) | ON by default in `bitpatch.py`; all 17 held-out sets still byte-identical with the check on; 3 negative selftests reject wrong streams (section 4) |
| A6 persistent session | per update 278.0 s (t3) and 353.2 s (cbt1) without reopening the checkpoint; difference bitstream works for a ULP cell write (2.18 MB, 224 s for t3); loading untested |
| A4 selftest | PASS for both maps (`results/selftest_t3.log`, `results/selftest_cbt1.log`) |
| CRC | reproduced exactly; the plan's fallback (`CRC Disable`) was not needed |
| xclbins for later card runs | built for t3 to A and cbt1 to A, paths and sha256 in section 8 |

Two kinds of "Brand" must be distinguished. Both templates were built with the Brand contents, so the plan's "t3 to Brand" and "cbt1 to Brand" are empty patches. They test that an update to the template's own contents is the identity, and they do. The informative held-out sets are A, Bpert, Brand2, H20 and V1 to V4.

## 2. A1: prjuray coverage

| Source | Finding |
|---|---|
| https://github.com/f4pga/prjuray | targets Kintex/Virtex UltraScale(+), Zynq UltraScale+; named parts ZU3EG, XCKU025/035/3P/5P, XCZU2EG to XCZU7CG, possible XCKU11P and XCVU13P; no xcu50, VU35P or VU37P; no LUT INIT, ECC or CRC documentation |
| https://github.com/f4pga/prjuray-db | only a `zynqusp` directory; no xcu50, VU35P, VU37P or xcvu9p |

The database does not cover the part. The plan's database-free route was used.

## 3. What was learnt, and how

All structural facts are in `ANATOMY.md`. The method:

| Step | What | Where |
|---|---|---|
| Learning runs | one persistent Vivado session per template (`learn.tcl`, `learn.sh`): open the routed DCP once, then for each content set run `set_property INIT` on the table cells and `write_bitstream -cell level0_i/ulp` | `results/vivado_session_*.log` |
| Content sets | all-zero (Z), 16 or 19 binary-code runs (C00 to C15 / C18: logical bit i = cell*64+bit is set to bit k of i+1 in run k), all-ones (O), S50 and S90 (50% and 90% of the cells zeroed), Rnd3 (random), S1 (one cell zeroed) | `genruns.py` |
| Map | a physical bit belongs to logical bit i if its flip pattern over the code runs equals i+1 and it flips in O | `learn.py` |
| ECC | four interleaved 12-bit check fields in words 45 and 46; the change of the check bits is linear in the data flips of the same lane; the column of every mapped position was solved by Gaussian elimination | `learn.py` |
| Layout | frames with equal content in the same block row form a multi-frame-write class; the writer regenerates the section body when a patched frame changes class | `relayout.py`, `layout.py`, `serialize.py` |
| CRC | configuration CRC (CRC-32C over data and register address, reset by RCRC and CRC checks) updated by linearity; `SW_CRC` header field recomputed (CRC-32, polynomial 0x04C11DB7, over the payload padded to 16 bytes) | `crc32c_bit.py`, `swcrc.py` |

Learning data used (training only; held-out streams were never read by `harvest.py`, `learn.py` or the layout rule):

| Template | Vivado streams used for learning | Logical bits mapped | Physical bits | ECC columns | LUT frames |
|---|---|---|---|---|---|
| t3 | 23 (T0, Z, C00 to C15, O, S50, S90, Rnd3, S1) | 49,984 of 49,984 | 49,984 | 1,472 solved, 0 inconsistent equations, 15,840 lane fields verified with 0 mismatches | 180 |
| cbt1 | 26 (T0, Z, C00 to C18, O, S50, S90, Rnd3, S1) | 346,624 of 346,624 | 359,680 (204 SLICEM cells store each INIT bit twice, 13,056 bits) | 2,752 solved, 0 inconsistent, 60,000 lane fields verified with 0 mismatches | 600 (576 + 24) |

Map files (`maps/t3.npz` 171 KB, `maps/cbt1.npz` 255 KB; well below the 20 MB limit, kept in the repo):

| File | sha256 |
|---|---|
| `maps/t3.npz` | `e742b100c1db85c4ac2e12851864d17c5750406532ef7245cf23c4753f5aa61d` |
| `maps/cbt1.npz` | `ed752e4d1e7034acc64412936a4cd411e4a20f5d6d63daa743923abc36c8ace5` |

A map is valid for one template bitstream only; the map stores the template's sha256 and `bitpatch.py` refuses another file. Template bitstreams (BITSTREAM section of the v++ xclbins, `~/lutnn_r2/bitmap/work/`): t3 `a3c98d5ea7aea0705d9a2086fdaa89f5545f57f292c3d21d5c69372ed4fe038f`, cbt1 `061c42db1ae29a88c21dc44f83446fbf5182f6b48f1e91985bc51e31b3a9407a`. A fresh Vivado write of the unpatched DCP has an identical payload (only the time field differs).

### Fixing the layout rule: training versus held-out

The class model matched all 23 t3 training streams exactly (`results/layout_check.log`, oracle test with the true LUT-frame contents of each stream). One part of it is empirical: a patched LUT frame whose word 0 low half is `FFFF` is never merged with a template frame of equal content (rule R2). R2 was derived from 9 of the 22 t3 training streams in which it changes the prediction, and then frozen. Of the 17 held-out and validation sets (both templates; 15 if the two empty patches are left out), only t3 V2 exercises it (`results/r2_exercise.log`); V2 was reproduced byte for byte. R2 is therefore supported by one independent case. The reason Vivado behaves this way was not found.

## 4. A4: writer and selftest

`bitpatch.py <template.bit> <map.npz> <patch.txt> -o out.bit [--timing] [--no-verify]` flips the mapped data bits (both copies for the SLICEM cells), updates the ECC fields, updates the configuration CRC checks by linearity, regenerates the section body when a patched frame changes class (t3 only; cbt1 never needed it), recomputes `SW_CRC` and the length field, and keeps the template header. `xclbinutil --replace-section BITSTREAM:RAW:out.bit` then builds the xclbin.

`bitpatch.py --selftest <template.bit> <map.npz>` fails if an empty patch does not reproduce the template, or if a single-INIT-bit patch does not flip exactly the mapped data bit(s) (two for SLICEM cells), change only ECC bits and the CRC check word(s), and leave all 6 configuration CRC checks and `SW_CRC` valid when recomputed from scratch.

**Read-back check (default on, `--no-verify` skips it; `readback.py`).** After the output is built and before any file is written, the output is checked with a decoder that does not use the layout or compression model of the writer:

1. The output payload (from the sync word on) and the template payload are each decoded by a separate small packet walker into a full per-frame image: every `FDRI` run frame and every multi-frame-write target is expanded and keyed by (section, rank), where rank is the position of the frame in the address-sorted order (number of multi-frame-write targets below its address plus the frames of runs starting below it). Frames are compared by content (md5 of 372 bytes).
2. Every frame the patch does not touch must equal the template frame.
3. Every touched frame must equal the template frame with exactly the mapped data bits set to the new INIT values and the ECC fields recomputed from the learnt ECC columns (the expected flips are derived again from the new INIT values and the map, not taken from the writer).
4. All configuration CRC checks of the output are recomputed from the written words (frames whose content occurs in the template use a cached CRC contribution, `maps/<tag>.crc.npz` made by `mkcache.py`; other frames and all other writes are folded word by word; the cache is built in about 3 s if the file is missing). The header length field and `SW_CRC` must match the payload.
5. Outside frame data and CRC check words the stream must equal the template (same length), or differ in one contiguous stretch inside a body phase of the template (layout regeneration); the address-to-rank mapping must be consistent between output and template.

On any mismatch the program exits with `READ-BACK CHECK FAILED, nothing written`. The check shares the packet and frame-address definitions and the ECC and CRC models with the writer, so it closes the layout-class gap but cannot find an error in those models; the ECC and CRC models were checked separately against Vivado output (section 3). The selftest contains three negative tests: a one-bit stream corruption with consistent header (1c), the output of one patch checked against another patch (1d), a stream with consistent CRCs and a wrong ECC field (1e),; all pass for both maps. Results of the 17 held-out sets with the check on: all byte-identical (`results/heldout_*.log`, each has a `readback` entry). Cost: section 7.

| Map | Empty patch | Single-bit patches | Log |
|---|---|---|---|
| t3 | template reproduced (30,488,512 bytes) | 3 of 3 pass, each also passes the read-back check; 1c, 1d, 1e rejected as intended | `results/selftest_t3.log` |
| cbt1 | template reproduced (30,706,688 bytes) | 4 of 4 pass, including a doubly stored bit (2 data bits, 18 ECC bits, 2 CRC words), each also passes the read-back check; 1c, 1d, 1e rejected as intended | `results/selftest_cbt1.log` |

## 5. A5.1: held-out byte identity

Golden file = fresh Vivado `write_bitstream -force -cell level0_i/ulp` of the same contents, written in the same persistent session after all training streams. `verify.py` compares header fields and then the payload (from the first dummy word, which includes the sync word, to the end of the file). Result line for every set: `BYTE-IDENTICAL (header differs only in c,d)`; the differing fields are the date (`c`) and time (`d`), nothing else. "Layout" tells whether the section body had to be regenerated; ECC, CRC and `SW_CRC` are always updated.

| Template | Content set | Role | Table bits that differ from the template | Layout regenerated | Output bytes | `SW_CRC` | Result | Log |
|---|---|---|---|---|---|---|---|---|
| t3 | A | plan | 25,077 | yes (+1 class) | 30,488,636 | 9067921c | identical | `heldout_t3.log:7` |
| t3 | Brand | plan (empty patch) | 0 | no | 30,488,512 | 17ccf043 | identical | `heldout_t3.log:14` |
| t3 | Bpert | plan | 25,102 | yes (+1 class) | 30,488,636 | 0546123a | identical | `heldout_t3.log:21` |
| t3 | Brand2 | plan | 25,018 | no (CRC updated in place) | 30,488,512 | 57bc4f7c | identical | `heldout_t3.log:28` |
| t3 | H20 | extra | 4,488 | yes (zero-frame joins) | 30,487,636 | c3208bd2 | identical | `heldout_t3.log:35` |
| t3 | V1 | extra, frozen model | 7,316 | no | 30,488,512 | 62c7aa65 | identical | `heldout_t3_valid.log:7` |
| t3 | V2 | extra, exercises R2 | 18,515 | yes | 30,488,344 | e8ef6f15 | identical | `heldout_t3_valid.log:14` |
| t3 | V3 | extra | 24,857 | yes | 30,488,300 | ae9a8e9f | identical | `heldout_t3_valid.log:21` |
| t3 | V4 | extra | 14,061 | yes | 30,488,636 | 90bfaf22 | identical | `heldout_t3_valid.log:28` |
| cbt1 | A | plan | 173,534 | no | 30,706,688 | c8671064 | identical | `heldout_cbt1.log:7` |
| cbt1 | Brand | plan (empty patch) | 0 | no | 30,706,688 | 43748fc7 | identical | `heldout_cbt1.log:14` |
| cbt1 | Bpert | extra (plan optional) | 173,508 | no | 30,706,688 | 8983de10 | identical | `heldout_cbt1.log:21` |
| cbt1 | H20 | extra | 33,730 | no | 30,706,688 | f7b8544e | identical | `heldout_cbt1.log:28` |
| cbt1 | V1 | extra | 54,062 | no | 30,706,688 | 63b206de | identical | `heldout_cbt1_valid.log:7` |
| cbt1 | V2 | extra | 130,392 | no | 30,706,688 | 855bf1c8 | identical | `heldout_cbt1_valid.log:14` |
| cbt1 | V3 | extra | 173,178 | no | 30,706,688 | 046b8fa4 | identical | `heldout_cbt1_valid.log:21` |
| cbt1 | V4 | extra | 102,959 | no | 30,706,688 | cf403da2 | identical | `heldout_cbt1_valid.log:28` |

("Table bits that differ" is the number of logical INIT flips reported by `bitpatch.py`, which for cbt1 counts the second copy of doubly stored bits separately.)

Further checks:

* The t3 to A output also equals the R1 patch-path file `patched_t3A.bit` (made by the 9-minute Vivado path on 26 Oct) except for the time field (`results/cluster_built_check.log`).
* H20 and V1 to V4 are generated, not taken from the repository: `genruns.py` (H20, seed 777) and `genvalid.py` (seed 20261031). sha256 (first 16 hex digits) of the generated files: t3 H20 `f854f8b9a5a66fe7`, V1 `43b23ce1ef658ea6`, V2 `e0fdbd51cc17722d`, V3 `0c6ac145ee750b52`, V4 `10c2ff835328a825`; cbt1 H20 `2994aa604844861b`, V1 `959e0e577dc7a917`, V2 `6209bacce98136fb`, V3 `e6aebcbb5b10557d`, V4 `49f50cb4caebbb17`.
* Golden held-out bitstreams are kept on the cluster in `~/lutnn_r2/bitmap/golden_t3/` and `golden_cbt1/` (all other scratch bitstreams, `.Xil` and `hd_visual` were deleted; the directory uses 0.77 GB of the 4 GB budget).
* The V1 to V4 sets were generated and run after the maps and the layout rule were frozen, so they are an independent confirmation, not part of the plan's list.

## 6. A5.2: map coverage

| Template | Cells | Logical INIT bits | Mapped | Distinct physical bits | Cells in each patch file that have all 64 bits mapped |
|---|---|---|---|---|---|
| t3 | 781 | 49,984 | 49,984 | 49,984 | A 781 of 781, Brand 781, Bpert 781, Brand2 781; 0 missing |
| cbt1 | 5,416 | 346,624 | 346,624 | 359,680 | A 5,416 of 5,416, Brand 5,416, Bpert 5,416; 0 missing |

Logs: `results/coverage_t3.log`, `results/coverage_cbt1.log`. No physical bit is controlled by two logical bits (maximum 1). The 204 SLICEM cells of cbt1 store every INIT bit in two frames (13,056 doubly stored bits); both copies are patched. The kernel contains further LUT6 cells (89 in t3, 334 in cbt1) that are not table cells and are not in the patch files; they are untouched.

## 7. A5.3: timing

Patch plus `xclbinutil --replace-section`, five consecutive runs per setting on cluster node01 (Python 3.6.8, `sbatch bp_time.sh`, `results/bp_time_cluster.log`), with the read-back check (default) and with `--no-verify`, in the same job. node01 was loaded (load average 4.4 at start), so absolute times are higher than in the earlier run below; the with/without comparison is within one job. The first run of each setting is slower because the files are not yet cached.

| Template | Setting | Patch (median of 5) | `xclbinutil` (median of 5) | Total (median of 5) | Total range | R1 Vivado patch path | Speed-up |
|---|---|---|---|---|---|---|---|
| t3 (OpenML, 781 LUT6) | read-back check on | 2.968 s | 0.197 s | 3.165 s | 3.132 to 3.739 s | 524.7 s (8.7 min) | 166 times |
| t3 | `--no-verify` | 1.890 s | 0.198 s | 2.088 s | 2.082 to 2.392 s | 524.7 s | 251 times |
| cbt1 (CERNBox, 5,416 LUT6) | read-back check on | 3.128 s | 0.198 s | 3.323 s | 3.317 to 3.866 s | 541.4 s (9.0 min) | 163 times |
| cbt1 | `--no-verify` | 1.874 s | 0.197 s | 2.072 s | 2.038 to 2.362 s | 541.4 s | 261 times |

The read-back check costs 1.08 s (t3) and 1.25 s (cbt1) on the cluster, 0.9 to 1.1 s on the workstation, so it is under 2 s and complete (all frames decoded, all CRC checks recomputed). The two settings write identical bitstreams (`bp_time_cluster.log`: "outputs identical").

Earlier run, before the check existed (node06, load average about 1, `results/bp_time_cluster_before_readback.log`): total 1.526 s (t3) and 1.533 s (cbt1), range 1.523 to 2.346 s, 344 and 353 times faster than the R1 path. The difference to the `--no-verify` rows above (2.09 s) is node load, not a change of the code path.

Breakdown of one run on the workstation (Python 3.12, `--timing`, t3 to A): load and parse the template 0.36 s, flips 0.01 s, frames and ECC 0.06 s, class check 0.37 s, write (body regeneration, CRC) 0.70 s, `SW_CRC` and file write 0.14 s, total 1.2 s without and 2.1 to 2.2 s with the read-back check (0.9 to 1.0 s). The time hardly depends on the model size (1.2 s for 25,077 flips, 1.2 to 1.8 s for 173,534 flips).

Cost of building a map (one-off per template): 28 (t3) and 30 (cbt1) Vivado `write_bitstream` runs for learning and held-out references plus 4 validation runs each, 2.3 h and 3.1 h of Vivado session time (`results/vivado_session_*.log`: `TIMING session_total` 8,191 s and 11,150 s, which includes the difference-bitstream test).

## 8. Bitpatch-built xclbins for the later card runs (not submitted)

Built on the cluster by `bp_time.sh` from the template xclbins of R1 by `xclbinutil --replace-section BITSTREAM:RAW:...`. The BITSTREAM section of each was extracted again and equals the writer output (`bp_time_cluster.log`; section check done on the cluster). Writer output versus the fresh Vivado A bitstream: byte-identical (`results/cluster_built_check.log`). The xclbins listed here are the ones built before the read-back check was added; they are the ones that were run on the card (section 9). `bp_time.sh` was run again with the check on and wrote the same bitstreams (same `bp_*A.bit` sha256, `bp_time_cluster.log`); the container of the re-made xclbins differs in a few header bytes (xclbinutil writes non-deterministic metadata), so the original xclbins were put back and their sha256 is unchanged.

| Item | Path (cluster) | sha256 |
|---|---|---|
| t3 to A xclbin | `~/lutnn_r2/bitmap/xclbin_bp/kan_t3A_bp.xclbin` (30,562,020 bytes) | `ee5945a82a5532d7c8c1ef3946bf9fd950463133ec9e04d950dad99eae7eaa23` |
| t3 to A bitstream | `~/lutnn_r2/bitmap/xclbin_bp/bp_t3A.bit` | `f1245ac6215ca74db48bf73ada169b07104730cf41a31db71b656acd9ba0bc60` |
| cbt1 to A xclbin | `~/lutnn_r2/bitmap/xclbin_bp/kan_cbt1A_bp.xclbin` (30,780,095 bytes) | `7d79d6db68c6d725e1b9135fc0b755d224543afbe6955a35dc8d7f600dce1c4d` |
| cbt1 to A bitstream | `~/lutnn_r2/bitmap/xclbin_bp/bp_cbt1A.bit` | `b78ee7fb4c1448b231068e1db245d313e778b19739e109d62d7e836b7a1e50fb` |

The R1 xclbin `kan_t3A.xclbin` is 5 bytes longer than `kan_t3A_bp.xclbin`; the BITSTREAM sections have the same size and equal payloads, and the difference was not analysed (xclbin container metadata). The card evidence is in section 9.

## 9. A5.4: card runs, and independent reference check

Track A made no card run and no `fpga-submit` call. The main session ran both bitpatch-built xclbins afterwards. The gate's result folders are copied to `results/card/` (the gate's `meta/` does not record the xclbin hash; the link to the xclbins of section 8 is the main session's report).

| Design | Result folder (`results/card/`) | Load | Kernel median | Samples | Mismatches vs expected output of its own model | Mismatches vs the other model | Status |
|---|---|---|---|---|---|---|---|
| `kan_t3A_bp.xclbin` (OpenML, model A) | `fpga-results-20261101-001410-53e4b18ca4b0349308525a6f56ebb83e` | 3,473.2 ms | 0.305 ms | 65,536 | 0 (`expected_A.bin`) | 65,533 (`expected_Brand.bin`) | PASS |
| `kan_cbt1A_bp.xclbin` (CERNBox, model A) | `fpga-results-20261101-001610-088dec8efffeaf8893239c08c25456ac` | 3,571.7 ms | 0.301 ms | 65,536 | 0 (metrics key `expected_A.bin`; the file is the CERNBox `cb_expected_A.bin`, per the main session) | 65,531 (`expected_Brand.bin`) | PASS |

(`out/metrics.txt` and `meta/stdout.txt` of each folder.) The OpenML result equals the R1 Checkpoint 1 outcome for a Vivado-patched xclbin (0 and 65,533 mismatches); the CERNBox result equals the 31 Oct card run of the Vivado-patched `kan_cbA.xclbin` (0 and 65,531 mismatches, `r1/hw/RESULTS.md` section B2a), whose bitstream differs from the bitpatch-built one only in 4 header date/time bytes (section 9).

### Independent reference check

The BITSTREAM sections of the bitpatch-built `xclbin_bp/kan_t3A_bp.xclbin` and `kan_cbt1A_bp.xclbin` (dumped with `xclbinutil --dump-section BITSTREAM:RAW`) were compared with the Vivado-written files of R1 (`~/lutnn_r1/hw/patched_t3A.bit` and `patched_cbA.bit`, made on 26 Oct by the 9-minute patch path, not produced by Track A). The check was re-run for this report (`results/r1_reference_check.log`).

| Pair | Size (bytes) | Differing bytes (`cmp -l`) | Offsets (1-based) |
|---|---|---|---|
| bitpatch t3 to A versus R1 `patched_t3A.bit` | 30,488,636 and 30,488,636 | 4 | 186, 187, 189, 190 |
| bitpatch cbt1 to A versus R1 `patched_cbA.bit` | 30,706,688 and 30,706,688 | 4 | 186, 187, 189, 190 |

All eight differing bytes are ASCII digits of the header time field `d` (HH:MM:SS: the t3 pair reads `21:10:44` versus `21:23:23`). In addition, `work/tmpl_t3.bit` is byte-identical to the BITSTREAM section of R1's `kan_t3.xclbin` (30,488,512 bytes), and `work/tmpl_cbt1.bit` to that of `kan_cbt1.xclbin` (30,706,688 bytes).

Skipped steps: `sinfo -n node08` and `fpga-submit --check` were not part of Track A (the main session did the card runs).

## 10. A6: secondary speed baselines (same Vivado session)

| Item | t3 | cbt1 |
|---|---|---|
| Open routed checkpoint (once) | 130.6 s | 146.7 s |
| Update with the checkpoint kept open: set INIT, median of the later runs | 0.46 s | 4.67 s |
| Update with the checkpoint kept open: `write_bitstream -cell`, median of the later runs (range) | 277.5 s (275.3 to 281.5) | 348.5 s (340.9 to 379.6) |
| First write after opening | 321.2 s | 371.3 s |
| Per update, persistent session | 278.0 s | 353.2 s |
| R1 patch path (open, set, write, swap) | 524.7 s | 541.4 s |
| `write_bitstream -cell level0_i/ulp -reference_bitfile <template.bit>` (contents A) | works, 223.7 s, 2,181,672 bytes | works, 285.6 s, 2,406,924 bytes |

Evidence: `results/vivado_session_t3.log:258` onward (RUN lines), `:1000` (DIFFBIT), `results/vivado_session_cbt1.log:1089`. The 28 and 30 runs span more than three consecutive updates; no slowdown was seen. The difference bitstream is a valid stream (6 of 6 CRC checks and `SW_CRC` recompute correctly, `results/diffbit_check.log`), is 7.2% (t3) and 7.8% (cbt1) of the full file, and still carries the three small frame sections in full next to a reduced big section; it saves 19% (t3) and 18% (cbt1) of the write time against a full ULP write. It was not loaded on a card, so its usability is unknown. The persistent session removes the 130 to 150 s open and is 1.9 times (t3) and 1.5 times (cbt1) faster than the R1 path and still about 180 (t3) to 230 (cbt1) times slower than the Python writer.

## 11. What did not work, was skipped, or is limited

| Item | Status |
|---|---|
| Card runs (A5.4) | not run by Track A; run by the main session afterwards (section 9) |
| Loading a bitpatch-built xclbin on the U50 | done by the main session, both pass (section 9); a difference bitstream was not tried |
| Reason for rule R2 | not found; the rule is empirical (section 3) |
| Prologue frames (46 frames of special columns written first) | taken unchanged from the template; never a LUT frame, so never patched |
| Unsupported patches | the writer raises an error instead of guessing when: a section without a layout model could change class (cbt1 section 1, any new frame equal to a template frame), two sections change layout, or a frame address needed for regeneration is unknown. A class change that its layout model mispredicts is now caught by the read-back check (output is not written); the model was tested on 23 training and 9 held-out/validation streams (t3) and 26 + 8 (cbt1) only |
| Template requirement | the template must be built with dense table contents (R0 finding); with sparse templates many LUT frames are class members and the in-place path does not apply |
| Map reuse | a map is tied to one routed template (cell to site assignment); a new template needs a new set of about 30 Vivado runs (2.3 to 3.1 h) |
| R1 dates | held-out goldens were written on 31 Oct to 1 Nov; the template header keeps the R1 date and time (26 Oct) |
| Python 3.12 code and cluster Python 3.6 | the writer was run under both (3.6 for the timing table and xclbins); the learning scripts need numpy and were run locally |

## 12. Reproduce

Re-check one held-out byte identity (t3 to A, workstation, about 2 s):

```
scp fpga:lutnn_r2/bitmap/work/tmpl_t3.bit /tmp/tmpl_t3.bit
scp fpga:lutnn_r2/bitmap/golden_t3/A.bit /tmp/golden_t3_A.bit
cd r2/bitmap
/usr/bin/python3.12 bitpatch.py /tmp/tmpl_t3.bit maps/t3.npz ../../r0/lutnn/gen_openml/patch_A.txt -o /tmp/out_t3_A.bit --timing
/usr/bin/python3.12 verify.py /tmp/golden_t3_A.bit /tmp/out_t3_A.bit
```

The same for CERNBox: template `work/tmpl_cbt1.bit`, golden `golden_cbt1/A.bit`, map `maps/cbt1.npz`, patch `../../r0/lutnn/gen_cernbox/patch_A.txt`. Selftest:

```
/usr/bin/python3.12 bitpatch.py --selftest /tmp/tmpl_t3.bit maps/t3.npz
/usr/bin/python3.12 swcrc.py /tmp/golden_t3_A.bit
```

Skip the read-back check with `--no-verify`. The CRC cache for the check is made by `mkcache.py <template.bit> maps/<tag>.crc.npz` (optional; about 3 s slower without it). Rebuild a map (needs the learning streams on the cluster, deleted after use): `sbatch learn.sh t3` (after `genruns.py`), copy the `.bit` files, `harvest.py <dir> h.pkl`, `learn.py h.pkl cells_info.txt <patch_dir> maps/t3.npz <template.bit>`.

## Claims ledger

| Claim | Evidence (file:line or command) |
|---|---|
| prjuray and prjuray-db do not cover xcu50, VU35P or VU37P | the two GitHub URLs in section 2 (fetched 31 Oct 2026) |
| Fresh Vivado write of the unpatched DCP equals the v++ xclbin bitstream except the time field | `results/template_vs_fresh.log` (both templates) |
| `SW_CRC` = CRC-32 (0x04C11DB7, MSB first, init 0) of the payload padded to 16 bytes, 71 of 71 streams | `results/swcrc_check.log` (71 lines, 0 MISMATCH); `python3.12 swcrc.py <file>` |
| Configuration CRC reproduced; all 6 checks of both templates and A valid | `results/anatomy_census.txt` ("CRC check ... OK" lines); `bitpatch.py --selftest` verifies 6 checks after each single-bit patch (`results/selftest_t3.log:2`) |
| Header/sync/section/command structure, compression on, frame length 93 | `results/anatomy_census.txt:1-30`; `ANATOMY.md` sections 1 to 3 |
| Template-versus-A decode: 180 frames differ (178 data, 2 become class members), 25,077 data bits, 4,079 ECC bits, 1 of 6 CRC words, +124 bytes | `results/anatomy_diff_t3_A.txt` (python3.12 diffclass.py tmpl_t3.bit xA_t3.bit) |
| All 49,984 (t3) and 346,624 (cbt1) INIT bits mapped; 13,056 doubly stored in cbt1 | `results/learn_t3.log:2`, `results/learn_cbt1.log:2` |
| ECC columns solved with 0 inconsistent equations and 0 mismatches on training | `results/learn_t3.log:3-5`, `results/learn_cbt1.log:3-5` |
| Layout model reproduces 23 of 23 t3 training streams exactly | `results/layout_check.log:24` |
| Rule R2 is empirical; exercised by one independent set (t3 V2) | `results/r2_exercise.log:8`; `results/heldout_t3_valid.log:14` |
| t3 held-out A, Brand, Bpert, Brand2, H20 byte-identical | `results/heldout_t3.log:7,14,21,28,35,36` |
| t3 validation V1 to V4 byte-identical | `results/heldout_t3_valid.log:7,14,21,28,29` |
| cbt1 held-out A, Brand, Bpert, H20 byte-identical | `results/heldout_cbt1.log:7,14,21,28,29` |
| cbt1 validation V1 to V4 byte-identical | `results/heldout_cbt1_valid.log:7,14,21,28,29` |
| All 34 cbt1 streams have the same size (layout never changes) | `ls -l` of the 34 streams (26 training, 4 held-out, 4 validation): one size, 30,706,688 bytes; `results/heldout_cbt1*.log` ("relayout: False") |
| Selftests pass, including the read-back check and its negative tests 1c, 1d, 1e | `results/selftest_t3.log` (last line `SELFTEST PASSED`), `results/selftest_cbt1.log`; `grep 'selftest 1' results/selftest_*.log` |
| Read-back check on for all 17 held-out sets, all byte-identical | `results/heldout_*.log` (`grep -c readback`: 17; `HELD-OUT SUMMARY` lines) |
| Read-back check costs 1.08 s (t3) and 1.25 s (cbt1) on the cluster | `results/bp_time_cluster.log` rows `verify` versus `noverify` (medians of the `total_s` column) |
| Card: t3 to A PASS, 0 mismatches vs expected_A, 65,533 vs expected_Brand, load 3,473.2 ms, kernel median 0.305 ms | `results/card/fpga-results-20261101-001410-53e4b18ca4b0349308525a6f56ebb83e/out/metrics.txt` |
| Card: cbt1 to A PASS, 0 mismatches vs expected_A, 65,531 vs expected_Brand, load 3,571.7 ms, kernel median 0.301 ms | `results/card/fpga-results-20261101-001610-088dec8efffeaf8893239c08c25456ac/out/metrics.txt` |
| Bitpatch bitstreams differ from R1's Vivado-written ones only in 4 time-field bytes; templates equal the R1 xclbin bitstreams | `results/r1_reference_check.log` |
| Coverage: all named cells fully mapped | `results/coverage_t3.log`, `results/coverage_cbt1.log` |
| Timing medians with check 3.165 s (t3), 3.323 s (cbt1); without 2.088 s and 2.072 s | `results/bp_time_cluster.log:2-6,7-11` (t3), `:15-19,20-24` (cbt1); medians of the `total_s` column |
| Earlier timing before the check existed: 1.526 s (t3), 1.533 s (cbt1) | `results/bp_time_cluster_before_readback.log:2-6` (t3), `:10-14` (cbt1) |
| R1 Vivado patch path 524.7 s and 541.4 s | `r1/hw/RESULTS.md:49` |
| Cluster-built bitstreams are byte-identical to Vivado, xclbin sections equal the writer output | `results/cluster_built_check.log`; `results/bp_time_cluster_before_readback.log` (sha256 lines at the end); `bp_time_cluster.log:14,27` (same `bp_*A.bit` sha256 with the check on) |
| Persistent-session write medians 277.5 s and 348.5 s; set INIT 0.46 s and 4.67 s | `results/vivado_session_t3.log` and `results/vivado_session_cbt1.log` RUN lines (`grep '^RUN'`); medians of the `write_ms` and `set_ms` columns excluding the first run |
| Difference bitstream: works, 2,181,672 bytes, 223.7 s (t3); 2,406,924 bytes, 285.6 s (cbt1) | `results/vivado_session_t3.log:1000`, `results/vivado_session_cbt1.log:1089`; file sizes on the cluster before deletion |
| Track A made no `fpga-submit` call; card runs were done by the main session | this report, section 9; no command of the Track A session used `fpga-submit` |
