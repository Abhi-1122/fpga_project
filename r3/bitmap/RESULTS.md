# R3 Track E: difference bitstream, frame census, FFFF rule, large template L

Date: 1 Nov 2026. Cluster directory `~/lutnn_r3/bitmap/`. Track E made no `fpga-submit` call of any kind and prepared the card runs only as folders. Every number below comes from a file under `r3/bitmap/results/` (paths in the claims ledger) or from the command given there. Impersonal voice.

## 1. Summary

| Item | Result |
|---|---|
| Architecture `L` (`L/arch.json`) | 156/57/18/5 kept neurons, 45,632 table LUT6 (plan expected 70k to 90k), `src_sha256` `c090c97a50471b04b3534909ca7e207525841554b0022b682e127f21707c7bd4` |
| L template link | `v++` link at 300 MHz, WNS +0.050 ns, WHS +0.009 ns, 0 failing endpoints, 1 h 23 min 42 s, 45,632 cells pin-locked; no 200 MHz fallback needed |
| L map (R2 procedure) | 29 Vivado `write_bitstream` runs (2.73 h session), 2,920,448 of 2,920,448 logical INIT bits mapped, 114,944 stored twice (SLICEM), 0 inconsistent ECC equations |
| L held-out byte identity against fresh Vivado | 9 of 10 sets identical: HA, HB, HC, V1, V2, V4, H20, Brand and the trained L of Track F (`T`). V3 was refused by the writer (limit, section 6) |
| E2 `bitdiff.py` | checks 1, 2, 4 and the selftest pass for t3, cbt1 and L (6 file/set combinations); frame set is a subset of Vivado's `-reference_bitfile` difference bitstream with equal content |
| Difference bitstream size | t3 0.76 MB, cbt1 0.91 MB, L 2.08 MB (full files 30.5, 30.7, 33.0 MB; Vivado's difference files 2.18, 2.41, 3.89 MB) |
| Patch + `xclbinutil`, median of 5, cluster node01 at load 15 to 18 | `bitpatch.py` with read-back 3.11 s (t3), 3.27 s (cbt1), 8.00 s (L); without read-back 2.05, 2.03, 4.63 s; `bitdiff.py` 1.89, 2.17, 4.23 s |
| FFFF rule inverted (t3 V2) | frame image identical to Vivado's, bytes differ; reason for Vivado's behaviour not found |
| Card (main session, 1 Nov, section 5) | `swap_full` PASS (full bitpatch xclbin, load 3,949.0 ms, downtime 3,962.4 ms); `swap_diff` PASS (`bitdiff.py` difference xclbin, 0.76 MB bitstream, load 2,374.3 ms, downtime 2,392.7 ms), both 0 mismatches against the expected output of their model |
| E5.9 build-time pair (section 7) | traditional trained-L link 89.1 min against template links 83.2 and 83.7 min (+7.1%, +6.5%); the sign is opposite to R2's 7% (kernel synthesis of the trained netlist takes 31 min against 5.3 min) |
| Not done / not measured | card runs of `L_brand`, `L_trained`, `L_random_A`, `ffff_inv`, `swap_diff_viv` (main session, after this report); E5.9 see section 7 |

## 2. Architecture L (`L/arch.json`)

`mkarch.py` builds `TableNet("poly", F=4, beta=3, hidden=[256,128,64], obits=4, deg=2, N=8, seed=11)` of `r2/rq1/train_fams.py` on the CPU, converts it to the IR, tags each neuron with its index and prunes with `r2/rq1/ir.py prune`. Only connectivity matters here.

| Item | Value |
|---|---|
| Neurons per layer, unpruned / pruned | 256, 128, 64, 5 / 156, 57, 18, 5 |
| Address bits, output bits per neuron | 12 in every layer; 3, 3, 3, 4 |
| Input / output bits | 48 / 20 |
| Table LUT6 | 45,632 |

**sha256 definition** (also in the `mkarch.py` docstring and in `arch.json`): SHA-256 over the concatenation, for l = 0..3 of the pruned network, of the ASCII header `b"layer %d %d %d %d\n" % (l, n_l, k_l, nb_l)` followed by the pruned `src` matrix `[n_l, k_l]` as little-endian int32 in C order. Row = kept neuron in kept order; entry j = index of the previous layer's output bit that drives address bit j (layer 0 indexes the 48 input bits, feature f bit b at f*3+b; layer l>0 indexes neuron*nb+bit). `python3.12 mkarch.py --check` recomputes it from the stored lists. Re-running `mkarch.py` reproduced a byte-identical `arch.json`. Track F reports the same sha256 for its trained L (`r3/fam/L/MANIFEST.txt`); `mkT.py` asserts it again.

**Template contents.** The L template is `ir.random_like(<pruned L IR>, seed 1101)` ("Brand"), not the seed-7 template of `r2/rq1/mk_model.py`: L was not built through `mk_model.py`. Held-out content sets use other seeds (HA 2002, HB 2003, HC 2004). Neuron and cell names follow `ir.patch_lines` (`t_<layer>_<neuron>_b<bit>_l<slice>` over the pruned neurons).

## 3. E1 frame census (`census.py`, offline)

Frames that hold any table INIT bit, and the frames that change for real patches. "Brand" is the template's own contents for all three templates, so "A versus Brand" is the patch A and "Bpert versus Brand" the patch Bpert.

| Template | Full ULP file | Frames in the frame sections | LUT-INIT frames | Patch | INIT bits changed | Frames changed | Runs | Frame data | With run framing | Share of full file |
|---|---|---|---|---|---|---|---|---|---|---|
| t3 | 30,488,512 B | 77,185 | 180 | A | 25,077 | 180 | 15 | 66,960 B | 73,020 B | 0.240% |
| t3 | | | | Bpert | 25,102 | 180 | 15 | 66,960 B | 73,020 B | 0.240% |
| t3 | | | | Brand2 | 25,018 | 180 | 15 | 66,960 B | 73,020 B | 0.240% |
| cbt1 | 30,706,688 B | 77,256 | 600 (24 + 576) | A | 173,534 | 600 | 50 | 223,200 B | 243,400 B | 0.793% |
| cbt1 | | | | Bpert | 173,508 | 600 | 50 | 223,200 B | 243,400 B | 0.793% |
| L | 32,987,176 B | 77,270 | 3,504 (132 + 3,372) | A (HA) | 1,461,001 | 3,504 | 292 | 1,303,488 B | 1,421,456 B | 4.309% |

Every real patch changes every LUT-INIT frame (dense random contents), so the minimal update is the set of LUT-INIT frames. The held-out L sets with sparse changes (H20, V1) change 3,416 and 3,444 frames (`results/L/heldout_L.log`, `frames_touched`). Minimal data for L: 1.30 MB of 33.0 MB. Evidence: `results/census_t3_cbt1.log`, `results/L/census_L.log`.

## 4. E2 difference bitstream (`bitdiff.py`)

### Structure

The template's header and command skeleton are kept: the same 10 DESYNC-delimited sections, and in every section the same IDCODE, COR0, MASK, CTL0, CTL1, RCRC, CRC-check, GRESTORE, LFRM, START and DESYNC packets. In every frame section the frame-write packets (FAR, WCFG, FDRI, multi-frame-write groups) are removed and the changed frames are written as plain runs (FAR, `CMD WCFG`, NOP, FDRI of k+1 frames, the last all-zero as in Vivado's runs), followed by `CMD NULL`. A run joins only ranks that are consecutive and have consecutive addresses. Per-frame ECC is the learnt one (`bitpatch.py` columns). The six configuration CRC check words are recomputed over the written words (CRC-32C model of R2); **a correct CRC is written, the check is not disabled**. `SW_CRC` and the length field of the header are recomputed. Sections are found by packet syntax only; the layout model of `relayout.py` is not used.

Padding blocks (type-2 write of 0xFFFFFFFF words to register 30, sections 1, 4, 6, 8) have the lengths of Vivado's own difference bitstream of the same template (`maps/<tag>.pads.json`): they equal the template's lengths except block 6 (2.78 M words in the template, 37,751 / 37,923 / 37,407 words in Vivado's difference files for t3 / cbt1 / L). Why the padding exists and what fixes its length was not established; Vivado's length for a larger frame set (about 5,000 to 8,400 frames) is used for a smaller set (176 to 3,504 frames). The option `--keep-small` keeps the frame events of frame sections that contain no changed frame (Vivado's difference bitstream keeps them); the default drops them.

### Frame addresses (`farwalk.py`, evidence `results/farwalk_loo.log`)

The streams state explicit addresses (rank, FAR) for 43,905 frames of the big section (union of both R2 templates). FAR is strictly increasing with rank; two anchors in one column differ by the same amount in rank and minor and a column change between rank-adjacent frames lands on minor 0; both are asserted in `Geo.__init__`, so the run logged in `results/farwalk_loo.log` passed them on all anchors (an earlier exploration counted 42,430 same-column pairs and 1,171 column changes, no exception; not logged). Column sizes come from rank-adjacent anchors across a column boundary (422 distinct columns, none disagreeing between rows). A frame address is accepted only if walking from the nearest lower anchor to the frame and on to the next higher anchor reproduces that anchor exactly. All LUT frames of the big section were certified (t3: 167 walked + 13 exact of 180; cbt1: 570 + 6 of 576; L uses the merged anchors of the two R2 maps, `--anchors`). Leave-one-out on 8,000 random anchors: 7,953 reproduced, 0 wrong, 47 not certifiable (`results/farwalk_loo.log`, `farwalk_loo.py`). The sections 1 (cbt1, L) use their own anchors with the column sizes of the big section. Run starts and contents are also checked against Vivado's own difference bitstream (check 3).

### Validation (`bitdiff.py --verify GOLDEN --selftest`, logs `results/e2_*.log`, `results/L/e2_L_*.log`)

Golden = fresh Vivado `write_bitstream -cell level0_i/ulp` of the same contents. The maps were not learnt from these sets.

| Check | t3 A | t3 V2 | cbt1 A | cbt1 V2 | L A | L V2 | L T (trained) |
|---|---|---|---|---|---|---|---|
| 1 frame-image simulator (independent decoder `framedec.py`; template image plus the writes of `diff.bit`, against the decoded golden): frames written / compared / mismatches | 180 / 77,185 / 0 | 176 / 77,185 / 0 | 600 / 77,256 / 0 | 600 / 77,256 / 0 | 3,504 / 77,270 / 0 | 3,496 / 77,270 / 0 | 3,504 / 77,270 / 0 |
| 2 CRC checks recomputed (`readback.scan`, `bitpatch.crc_ok`): checks, bad | 6, 0 | 6, 0 | 6, 0 | 6, 0 | 6, 0 | 6, 0 | 6, 0 |
| header length and `SW_CRC` valid | yes | yes | yes | yes | yes | yes | yes |
| 4 negative test (one data word of a written frame flipped, CRCs and header made consistent): check-1 mismatches | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| `--keep-small` variant passes 1, 2, 4 | yes | yes | yes | yes | not run | not run | not run |
| `diff.bit` size | 762,064 B | 760,576 B | 908,976 B | 908,976 B | 2,075,144 B | 2,072,960 B | 2,075,144 B |
| `diff.bit` with `--keep-small` | 1,864,380 B | 1,862,892 B | 1,592,416 B | 1,592,416 B | | | |
| Vivado `-reference_bitfile` file | 2,181,672 B | 2,179,496 B | 2,406,924 B | 2,406,924 B | 3,893,948 B | 3,890,640 B | none made |

Check 2 uses the CRC model reproduced in R2 over the words written. The addresses in check 1 come from `farwalk.py`, which `bitdiff.py` also uses, so check 1 does not test addresses; the contents, the run structure and the ECC are tested (the written ECC fields equal Vivado's). Addresses are tested by check 3.

**Check 3 (`checkdiff.py`, frame set against Vivado's difference bitstream for the same patch):**

| | t3 A | t3 V2 | cbt1 A | cbt1 V2 | L A | L V2 |
|---|---|---|---|---|---|---|
| Frames ours / Vivado | 180 / 5,103 | 176 / 5,099 | 600 / 5,570 | 600 / 5,570 | 3,504 / 8,380 | 3,496 / 8,376 |
| Same address, equal content | 180 | 176 | 600 | 600 | 3,504 | 3,496 |
| Only ours | 0 | 0 | 0 | 0 | 0 | 0 |
| Only Vivado: equal to the template frame / different / not addressable by the model | 2,086 / 0 / 2,837 | 2,086 / 0 / 2,837 | 2,165 / 0 / 2,805 | 2,165 / 0 / 2,805 | 2,166 / 0 / 2,710 | 2,170 / 0 / 2,710 |

Every frame we write is also written by Vivado at the same address with the same content (0 frames only ours, 0 with different content, in all six cases). Vivado's file is a superset (about 4,900 more frames); its extra frames that could be addressed equal the template frame; the unaddressable ones (in small sections whose anchors do not follow the column model) were not verified.

### xclbin and UUID

`xclbinutil --replace-section BITSTREAM:RAW:<diff.bit>` was used. The xclbin UUID (axlf header bytes 416 to 432) is regenerated by `xclbinutil`: R1 `kan_t3.xclbin` `3d5ca336...`, R1 `kan_t3A.xclbin` `3d331fb7...`, R2 `kan_t3A_bp.xclbin` `e85ac370...`; the new difference xclbin `kan_t3_diffA.xclbin` has `1fa38aa7...` and `kan_t3_diffA_keep.xclbin` `f639756d...` (`results/e3_build_xclbins.log`). The earlier R1 card log shows the gate printing the UUID of the xclbin it loads and that the card keeps the previous xclbin across jobs. Whether XRT skips a load for an unchanged UUID was not tested; the UUIDs differ, so the question does not arise.

Card load of the difference bitstream: done by the main session after pre-submission checks, PASS (section 5). `swap_diff_viv` (keeps the unchanged small sections) was not run.

## 5. E3 downtime host and card folders

`swap_host.cpp` (derived from `r1/hw/host.cpp`): loads `design.xclbin` (argv 1), runs 11 times, compares with the first expected file, releases the kernels and buffers, loads `inputs/<next>` (argv 2), re-creates kernels and buffers, runs, compares with the second expected file. It prints and writes (`metrics.txt`) release, load, re-setup and run-0 times and their sum ("last first output to first second output"); `metrics_first.txt` is written before the swap so the first result survives a failed second load. Exit 0 only if both mismatch counts are 0. UUIDs are formatted and compared by hand (libuuid is not on the gate build line; the first build with `to_string` failed at link time). Built on a compute node with the README g++ line (`results/e3_build_swap.log`: BUILD OK; needs GLIBC up to 2.28, under the node08 limit of 2.31).

| Folder (`~/lutnn_r3/bitmap/card/`) | `design.xclbin` | `next.xclbin` | Prints on PASS | Size |
|---|---|---|---|---|
| `swap_full` | R1 t3 template (Brand) | R2 bitpatch-built t3 to A (already card-tested alone) | `FIRST ... mismatches=0`, `SECOND ... same_uuid_as_first=0 ... mismatches=0`, `RESULT: PASS`, exit 0; ran on the card, PASS | 60 MB |
| `swap_diff` | R1 t3 template | `kan_t3_diffA.xclbin` (0.84 MB, difference bitstream) | same; ran on the card, PASS | 32 MB |
| `swap_diff_viv` | R1 t3 template | `kan_t3_diffA_keep.xclbin` (1.94 MB, `--keep-small`) | same; **ask the user first** | 33 MB |
| `ffff_inv` | `kan_t3_V2inv.xclbin` | none (R1 host) | `RESULT: PASS ... mismatches[expected_V2.bin]=0 mismatches[expected_Brand.bin]=65528` | 31 MB |
| `L_brand` | L template (Brand) | none | `... mismatches[expected_Brand.bin]=0 mismatches[expected_A.bin]=65536` | 34 MB |
| `L_trained` | L template patched by `bitpatch.py` to Track F's trained L | none | `... mismatches[expected_T.bin]=0 mismatches[expected_Brand.bin]=65536` | 34 MB |
| `L_random_A` (optional) | L template patched to the random set A | none | `... mismatches[expected_A.bin]=0 mismatches[expected_Brand.bin]=65536` | 34 MB |

Every folder has `submit.sh` (starts with `fpga-submit --check`; the exact command line), `expect.txt` (PASS and failure appearance; `swap_diff` and `swap_diff_viv` describe a failed load: stdout stops after `FIRST`, `host error` with exit code 3 and `metrics_first.txt`, or the old design still running, or a hang to the 5-minute cap; the card may then need re-programming before a good xclbin loads), `host` or `swap_host`, `in.bin`, expected files. Copies of the `expect.txt` and `submit.sh` files and the sha256 of every xclbin and host are in `results/card_expect/` and `results/card_sha256.txt`. ### Pre-submission checks and card results (main session)

`precheck_diff.py` (written by the main session, model-free) on the t3 to A difference bitstream, log `results/precheck_diff_t3A.log`: the skeleton equals Vivado's difference bitstream; the register-30 (SLR) packets are identical to Vivado's, including the padding lengths 37,690, 37,751, 52,258, 42,748; the 180 changed frames are all in section 2 and all are written, with changed contents; 180 of 180 frames are equal to the Vivado difference bitstream at the same address, and all 15 runs are covered.

`swap_host.cpp` was edited by the main session after this track's build: a 10 s timeout on both kernel waits (binary sha256 prefix `c66c03b85aeccd75`, copied into `swap_full` and `swap_diff`; the source in this directory is the edited one).

Card runs of 1 Nov, 22:05 and 22:06 IST (result folders `results/card/fpga-results-20261101-220516-*` and `-220612-*`; the gate health was ok after both):

| Folder | Second xclbin | Bitstream | FIRST load (ms) | FIRST mismatches | SECOND load (ms) | Release (ms) | Re-setup (ms) | Run 0 (ms) | Last first output to first second output (ms) | SECOND mismatches vs own / vs first model | Status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `swap_full` | `kan_t3A_bp.xclbin` (UUID `e85ac370...`) | full, 30.5 MB | 3,469.9 | 0 | 3,949.0 | 0.30 | 7.02 | 6.07 | **3,962.4** | 0 / 65,533 | PASS |
| `swap_diff` | `kan_t3_diffA.xclbin` (UUID `1fa38aa7...`) | `bitdiff.py`, 0.76 MB | 3,585.9 | 0 | 2,374.3 | 0.24 | 9.60 | 8.52 | **2,392.7** | 0 / 65,533 | PASS |

Both second designs gave the expected output of model A (0 mismatches over 65,536 samples) and differ from the Brand output in 65,533 words; `same_uuid` 0. So a partial stream that writes only the 180 changed frames (plus the template's skeleton and Vivado's padding lengths) loads and takes effect on the U50 through XRT. The kernel median was unchanged (0.303 and 0.311 ms; 0.307 and 0.313 ms). Observation from two runs, not a measured breakdown: the load time falls only from about 3.9 s to about 2.4 s for a bitstream 40 times smaller (0.76 MB against 30.5 MB), so most of the load time is fixed XRT/shell overhead and not bitstream transfer. Run-to-run spread of the load time was not measured.

The t3 expected files `expected_A.bin`, `expected_Brand.bin` are those of R1/R2; `expected_V2.bin` comes from an RTL simulation of the t3 template RTL with the V2 INITs (`sim_t3.sh`, 65,536 inputs); the same flow with the A INITs reproduced R1's `expected_A.bin` byte for byte (md5 `efd126c5...`, `results/simt3_A.log`).

## 6. E5 large template L

### Build and map

| Item | Value | Evidence |
|---|---|---|
| Template RTL, wrapper | `top.v`/`neurons.v` from `ir.emit_rtl` (45,632 LUT6, 12-bit tables, MUXF7/F8 plus LUT mux tree), `L/hw/kan_axis.v` (48-bit in, 20-bit out, D = 5) | `mkL.py`, `L/hw/` |
| Link | R1 flags and `lock.tcl`, 300 MHz, 1 h 23 min 42 s, exit 0, node01, load 15 to 18 | `results/L/link_summary.txt` |
| Timing | WNS +0.050 ns, WHS +0.009 ns, TNS 0, 448,222 endpoints | `results/L/link_summary.txt` |
| LUT6 cells seen by `learn.tcl` | 48,490 (45,632 table cells plus 2,858 other) | `results/L/learn_sessions.txt` |
| Template xclbin / bitstream | 33,061,014 B (sha256 `9b7102b0...`) / 32,987,176 B (sha256 `a0a857fc...`) | cluster `work/kan_Lt1.xclbin`, `work/tmpl_L.bit` |
| Map learning | training sets: T0, Z, 22 code runs C00 to C21, O, S50, S90, Rnd3, S1 (29 streams, one Vivado session, 9,810,864 ms = 2.73 h, one write 305 to 366 s); held-out session 9 writes, 4,037 s; trained L write 451 s | `results/L/learn_sessions.txt`, `results/L/learnT_run.txt` |
| Map content | 3,035,392 positions with code, 0 rejected; 2,920,448 of 2,920,448 logical bits mapped; 114,944 stored twice in 1,796 SLICEM cells; 2,880 ECC columns by elimination, 0 inconsistent equations, 392,448 lane fields verified with 0 mismatches; 3,504 LUT frames (132 in section 1, 3,372 in section 2) | `results/L/learn.log` |
| Map files | `maps/L.npz` 1,038,829 B (sha256 `3943552eb129b77f23a72a99ec6c45dcd44d45370d079ff1089176100b8cabb5`), `maps/L.crc.npz` 522,731 B; under 20 MB, kept in the repo | `maps/L.npz.sha256` |

Against R2: 29 learning runs (R2: 22 to 23 per template plus held-out), 2.73 h of session time for the training streams (R2: 2.3 h for t3, 3.1 h for cbt1 including their held-out and difference runs). One write took 305 to 366 s for L; R2's t3 and cbt1 writes took about 277 s and 349 s.

### Held-out check against fresh Vivado (`heldout_L.py`, `results/L/heldout_L.log`, `results/L/heldout_L_T.log`)

**Sets used for learning:** T0, Z, C00 to C21, O, S50, S90, Rnd3, S1. **Sets never used for learning:** HA, HB, HC, V1, V2, V3, V4, H20, Brand, T. The goldens are `write_bitstream -cell level0_i/ulp` of the same contents from the same routed checkpoint, in a separate session after the map was frozen (T, the trained L, in a third session run after the file `maps/L.npz` existed).

| Set | Description | Frames touched | Layout regenerated | `bitpatch.py` wall | Result |
|---|---|---|---|---|---|
| HA | random IR set, seed 2002 (card "A") | 3,504 | no | 3.43 s | byte-identical (header time field only) |
| HB | random IR set, seed 2003 | 3,504 | no | 3.47 s | byte-identical |
| HC | random IR set, seed 2004 | 3,504 | no | 3.40 s | byte-identical |
| V1 | 30% of the cells all-ones, rest Brand | 3,444 | yes | 2.68 s | byte-identical |
| V2 | cell-wise pick from {0, ones, HA, Brand} | 3,496 | yes | 3.45 s | byte-identical |
| V3 | structured half-word patterns (frames whose word 0 is FFFF) | none | | | **refused**: `NotImplementedError: patched frame may change class in section 1` |
| V4 | HA with 40% Brand | 3,484 | no | 2.73 s | byte-identical |
| H20 | 20% of the cells zeroed | 3,416 | no | 2.11 s | byte-identical |
| Brand | empty patch (template) | 0 | no | 1.04 s | byte-identical |
| T | trained L, Track F (`r3/fam/L/L_trained.npz`, test accuracy 74.22%, validation 74.61%, per Track F) | 3,504 | no | 3.83 s (with `--timing`) | byte-identical |

9 of 10 sets identical. V3 is a failure of the writer, stated as such: 132 LUT frames lie in section 1, which has no layout model; the writer cannot show that a patched frame there stays literal and refuses rather than guessing. V3 is a deliberately structured set that makes many frames equal to each other; the random and trained sets never hit this. For `bitdiff.py` this limit does not apply (it writes literal frames and needs no class model). The cluster-built L-to-A bitstream (Python 3.6) is also byte-identical to the Vivado golden (`out_L/p_verify.bit`, header time field only; command in the session, not logged in a file).

### Golden outputs and RTL simulation

The goldens are `ir.golden_bits` of the pruned L IR with the content set, on the 65,536 random 48-bit inputs of `in.bin` (`mkL.py`, `mkT.py`): `expected_Brand.bin`, `expected_A.bin` (HA), `expected_HB.bin`, and `expected_T.bin` for Track F's trained L (the IR of `r3/fam/L/L_trained.npz`, unpruned, pruned by `ir.prune`; `mkT.py` asserts that the pruned wiring has the sha256 of `arch.json` and that the cell names equal the template's). All pairs differ in all 65,536 words. An xsim run of the template RTL (unisim LUT6) through `kan_axis.v` and the R1 testbench (random input gaps, output back-pressure, seed 11) compared the first 2,048 outputs with the golden: Brand 0 mismatches (2,045 distinct output words), trained T 0 mismatches (1,968 distinct) (`results/L/simL_Brand.log`, `results/L/simL_T.log`). The full 65,536-vector simulation was not run (elaboration alone takes 25 minutes on the loaded node); the 2,048-vector prefix covers the wrapper latency (D = 5) and the table mapping.

### Timing, median of 5 (`bpt.sh`, `results/bpt_*.log`)

One job, cluster node01 (Python 3.6.8), load average 15 to 18, patch plus `xclbinutil --replace-section`. Larger than R2's table because the node was more loaded (R2: 3.17 and 3.32 s on node01 at load 4.4).

| Template | `bitpatch.py` + read-back (patch / `xclbinutil` / total) | `bitpatch.py --no-verify` | `bitdiff.py` | Total range, read-back |
|---|---|---|---|---|
| t3 | 2.93 / 0.19 / **3.11 s** | 1.86 / 0.18 / 2.05 s | 1.70 / 0.19 / 1.89 s | 3.07 to 3.77 s |
| cbt1 | 3.09 / 0.19 / **3.27 s** | 1.84 / 0.19 / 2.03 s | 1.98 / 0.19 / 2.17 s | 3.27 to 3.82 s |
| L | 7.81 / 0.19 / **8.00 s** | 4.44 / 0.18 / 4.63 s | 4.04 / 0.18 / 4.23 s | 7.88 to 8.61 s |

The cost grows with the number of changed bits (25 k, 174 k and 1.46 M INIT bits) and with the larger file. Against building: the L template link took 83.7 min.

## 7. E5.9 build-time pair (trained L, traditional link against template link)

`buildpair.sh` (Slurm job 114394, node01, no `--exclusive`; the node was shared with other tracks' jobs, 1-min load 11 to 78, mean 29 over 35 samples taken every 5 minutes, `results/pair/uptime_114394.log`). Flow = `hw/link.sh` (R1 flags, `lock.tcl` pre-hook, `--save-temps`), the same movers and wrapper. Two links in sequence: `Ltr` = the trained L as a traditional netlist (`ir.emit_rtl(..., "trained")`: one `neuron_rom` case table per neuron, packed with `pack.tcl` and the same `kan_axis.v`; no pin-locks, `LOCKPINS_SET 0`), then `Lt2` = the L template again. The IP cache (`.ipcache`) was removed before each, so each link synthesised all IPs and the kernel from scratch (as `Lt1` did, which was run alone earlier on the same node). Trained tables are Track F's `r3/fam/L/L_trained.npz` (test accuracy 74.22%); the template link uses `Lt2` = the random Brand template.

| link | design | node | load at start | load at end | v++ wall time | exit |
|---|---|---|---|---|---|---|
| Lt1 | L template (random Brand, 45,632 locked LUT6) | node01.local | 6.75 | 9.49 | 1:23:43 (83.7 min) | 0 |
| Ltr | trained L (traditional, neuron_rom RTL) | node01.local | 15.89 | 17.36 | 1:29:05 (89.1 min) | 0 |
| Lt2 | L template (random Brand, 45,632 locked LUT6) | node01.local | 17.36 | 12.92 | 1:23:09 (83.2 min) | 0 |

| link | link_design s | opt_design s | place_design s | phys_opt_design s | route_design s | write_bitstream s |
|---|---|---|---|---|---|---|
| Lt1 | 359 | 102 | 1297 | 45 | 605 | 419 |
| Ltr | 335 | 96 | 1236 | 43 | 597 | 414 |
| Lt2 | 355 | 104 | 1272 | 44 | 609 | 415 |

uptime samples uptime_114394.log (every 5 min): n=35, 1-min load mean 29.02, max 77.54, min 11.27

| Link | Kernel `synth_design` elapsed | Routed WNS / WHS (ns) | Output xclbin |
|---|---|---|---|
| Lt1 | 320 s | +0.050 / +0.009 | 33,061,014 B |
| Ltr | 1,858 s | +0.055 / +0.009 | 32,252,609 B |
| Lt2 | 330 s | +0.050 / +0.009 | 33,061,014 B |

(`results/pair/phases_*.txt`, `timing_*.txt`, `time_*.txt`, `time_v_*.txt`.) Observations:

* The traditional link of trained L took 89.1 min against 83.2 min (Lt2) and 83.7 min (Lt1) for the template: the **traditional link is 5.9 min (7.1%) slower than Lt2, 5.4 min (6.5%) slower than Lt1**. The two template links differ by 0.5 min. This is the opposite sign to R2's finding for the 781-LUT OpenML kernel, where the template link was 3.6 min (7%) slower than the traditional one (`r2/rq1/RESULTS.md` section 9); the magnitude is similar.
* The difference comes from the kernel synthesis: 31.0 min for the trained netlist (45,632 ROM tables folded into logic by Vivado) against 5.3 to 5.5 min for the template (the `DONT_TOUCH` LUT6 cells are not optimised). Placement and routing of the trained design were shorter (place 1,236 s against 1,272 and 1,297 s; route 597 s against 609 and 605 s). At 781 table LUT6 synthesis of the trained kernel is negligible, so R2's placement and routing cost of the pin-locked cells decides there; at 45,632 table LUT6 the synthesis cost of the trained kernel decides.
* One traditional link and two template links: the traditional figure has no repeat, so its spread is unknown; the two template links agree within 0.5 min. Load on the node varied strongly during the pair (mean 29), and `Lt1` ran in a different session at lower load; the conclusion rests on a 5.4 to 5.9 min difference against a 0.5 min repeat spread of the template, and is not a measurement of a distribution.
* The template path for a new trained model (`bitpatch.py` + `xclbinutil`, 8.0 s with read-back, 4.6 s without; section 6) replaces the whole 89-minute link; the one-off cost of the template is the link (83 min) plus the map (29 + 9 Vivado writes, about 4 h of Vivado session time, section 6).


## 8. E4 FFFF rule (t3 V2)

`ffff_inv.py` loads `r2/bitmap/relayout.py` in memory with the one line `blocked = (newc[r][0] & 0xffff) == 0xffff` replaced by `blocked = False` (nothing in `r2/` edited) and runs `bitpatch.main()` (`results/ffff_t3_V2.log`).

| Item | Result |
|---|---|
| Rule R2 as in `r2/bitmap` versus fresh Vivado V2 | byte-identical (header date and time only) |
| Inverted rule output | 30,488,032 B instead of 30,488,344 B; read-back check passed inside `bitpatch.py` |
| Byte comparison, inverted output versus Vivado V2 | differs (13.1 M bytes after the first layout change, expected: a different grouping) |
| Frame image, independent decoder (`imgcmp.py`), inverted output versus Vivado V2 | IMAGE-EQUAL: 77,185 frames compared, 0 differ; 6 of 6 CRC checks valid in both; `SW_CRC` valid in both |
| Card folder `ffff_inv` | built (section 5); expected output from an RTL simulation of the V2 INITs |

Vivado's V2 stream writes the 3 patched frames of column 68 (minors 5, 6, 7, content with word 0 = `0000ffff`) as their own multi-frame group of 3 and leaves the template's group of 2 (column 164, minors 5 and 7, same content) alone; the inverted rule makes one group of 5. The frame contents are the same.

**Why Vivado does this: not found** (about 40 minutes spent, limit 2 h). Observations: frames whose word 0 low half is `FFFF` do merge elsewhere (3 contents in the t3 template are shared by several frames); equal-content frames are often written as several groups in the template (for example all-zero frames at column 0/122/222, minors 5 and 7, and at columns 74/240, minor 4 are separate groups), so equal content alone is not Vivado's grouping criterion; the R2 FFFF rule may be a proxy for another property (candidates: column or minor of the frame). A web search of UG570 and prjuray found no statement on when frames may share a multi-frame write (search of the prjuray repository for MFWR: no hits). Not tested with further Vivado runs.

## 9a. Card runs of L and of the inverted FFFF rule (main session, 1 Nov 2026, 23:02 to 23:04 IST)

Each run: `fpga-submit --check`, then one submission from the folder under `~/lutnn_r3/bitmap/card/`. The host loads `design.xclbin`, runs 65,536 vectors and compares the output with both expected files. The gate reported health ok after each run.

| Folder | design.xclbin | xclbin load ms | kernel median ms | mismatches vs own expected | mismatches vs other expected | Result |
|---|---|---|---|---|---|---|
| `L_brand` | L template, Brand contents | 3,678.7 | 0.269 | 0 (`expected_Brand.bin`) | 65,536 (`expected_A.bin`) | PASS |
| `L_trained` | L template patched by `bitpatch.py` to Track F's trained L | 3,587.3 | 0.330 | 0 (`expected_T.bin`) | 65,536 (`expected_Brand.bin`) | PASS |
| `ffff_inv` | t3 V2 written with the FFFF rule inverted | 3,577.3 | 0.330 | 0 (`expected_V2.bin`) | 65,528 (`expected_Brand.bin`) | PASS |

`L_random_A` and `swap_diff_viv` were not submitted.

## 9. Deviations, failures and open points

* The L template contents are `random_like(seed 1101)`, not the R2 `mk_model.py` seed 7 (section 2).
* L plan expected 70k to 90k table LUT6; the pruned L has 45,632.
* V3 for L is refused by `bitpatch.py` (section 6): 9 of 10 held-out sets identical, not 10 of 10.
* E2 check 1 does not test frame addresses (section 4); check 3 does, for the frames Vivado writes.
* The padding length of the difference bitstream is copied from Vivado's file for the same template, not derived. The t3 difference bitstream with these lengths loaded on the card; whether shorter padding would also work, and whether the padding is needed at all, was not tested.
* Track E made no card run; the main session ran `swap_full` and `swap_diff` (section 5), both PASS.
* `xclbinutil` (not Vivado/v++) ran twice on the login node (`--help`, and `--dump-section` of `kan_Lt1.xclbin`); g++ and all other tools ran under Slurm.
* The first RTL simulation attempts of L failed (missing timescale, then cancelled to free a slot); the later ones pass.
* Disk: `~/lutnn_r3/bitmap/` 1.7 GB after cleanup (budget 3 GB); `_x_*` link directories and learning bitstreams deleted after use. The `.ll` file of Vivado (`-logic_location_file`, 514 MB) was written once for t3 and deleted: it does not list LUT-as-logic INIT bits (no line for the LUT frame 0x00042201), so it cannot give LUT frame addresses.

## 10. Reproduce

```
python3.12 mkarch.py && python3.12 mkarch.py --check
python3.12 mkL.py <outdir>                                   # RTL, patch files, run lists, inputs, goldens for L
python3.12 mkT.py ../fam/L/L_trained.npz <gen dir> <outdir>  # trained L: patch file, expected_T.bin, trained RTL
python3.12 bitdiff.py <template.bit> <map.npz> <patch.txt> -o diff.bit --pads maps/<tag>.pads.json [--anchors <t3.npz> <cbt1.npz>] --verify <golden.bit> --selftest
./run_e2.sh <scratch dir>                                    # E2 logs for t3 and cbt1
python3.12 farwalk_loo.py <tmpl_t3.bit> <t3.npz> <tmpl_cbt1.bit> <cbt1.npz> 8000
python3.12 census.py <tag> <template.bit> <map.npz> A=<patch.txt> ...
python3.12 heldout_L.py <tmpl_L.bit> maps/L.npz <patch dir> <golden dir> <log> HA=<patch_A.txt> HB ...
python3.12 ffff_inv.py <template.bit> <map.npz> <patch.txt> -o out.bit ; python3.12 imgcmp.py golden.bit out.bit
learn: sbatch hw/learn.sh L <routed.dcp> manifest_train.txt ; harvest.py, learn.py of r2/bitmap (unchanged) ; mkcache.py
```
Cluster scripts are in `hw/`-style copies listed in this directory (`learn.sh`, `learn.tcl`, `diffll.*`, `bpt*.sh`, `buildpair.sh`, `sim*.sh`, `chain*.sh`, `mkfolders*.sh`, `cards_t3.sh`, `build_swap.sh`).

## Claims ledger

| Claim | Evidence |
|---|---|
| `src_sha256` `c090c97a...7bd4`; 156/57/18/5 kept neurons; 45,632 table LUT6 | `L/arch.json` (`src_sha256`, `pruned_neurons`, `table_lut6`); `python3.12 mkarch.py --check` |
| Trained L has the same wiring hash | `mkT.py` assert; `r3/fam/L/MANIFEST.txt` |
| L link: 300 MHz met, WNS +0.050, WHS +0.009, 1:23:42, exit 0 | `results/L/link_summary.txt` |
| 45,632 cells pin-locked | `results/L/link_summary.txt` (`LOCKPINS_SET 45632`) |
| 48,490 LUT6 cells indexed; session and write times | `results/L/learn_sessions.txt` |
| Map: 2,920,448 of 2,920,448 mapped; 114,944 doubly stored; ECC 0 inconsistent, 0 mismatches on 392,448 lane fields | `results/L/learn.log:2-5` |
| Map sha256 `3943552e...` | `maps/L.npz.sha256` |
| 9 of 10 held-out L sets byte-identical; V3 refused | `results/L/heldout_L.log` (`HELD-OUT SUMMARY L: 8 of 9`), `results/L/heldout_L_T.log` (T identical) |
| `diff.bit` passes checks 1, 2, 4 and selftest (t3 A/V2, cbt1 A/V2, L A/V2/T) | `results/e2_t3_A.log`, `e2_t3_V2.log`, `e2_cbt1_A.log`, `e2_cbt1_V2.log`, `results/L/e2_L_A.log`, `e2_L_V2.log`, `e2_L_T.log` (`check 1/2`, `check 4`, `SELFTEST PASSED`) |
| Card: `swap_full` PASS 3,962.4 ms, `swap_diff` PASS 2,392.7 ms, 0 mismatches each | `results/card/fpga-results-20261101-220516-*/out/metrics.txt` and `meta/stdout.txt`; `results/card/fpga-results-20261101-220612-*/out/metrics.txt` and `meta/stdout.txt` |
| Difference stream equals Vivado's skeleton and SLR packets, 180/180 frames at the same address | `results/precheck_diff_t3A.log` |
| Frame set versus Vivado reference difference bitstream | same logs, `check 3` block; Vivado files on the cluster (`dl_*/diff_*.bit`, deleted after use), jobs 114166 and 114377 |
| Census rows | `results/census_t3_cbt1.log`, `results/L/census_L.log` |
| Address model leave-one-out 7,953 / 0 wrong / 47 | `results/farwalk_loo.log` |
| Timing medians | `results/bpt_t3.log`, `bpt_cbt1.log`, `bpt_L.log` (medians of the `total_s` column, runs 1 to 5 per mode) |
| RTL simulation of L: 0 mismatches in 2,048 outputs (Brand, trained) | `results/L/simL_Brand.log`, `results/L/simL_T.log` |
| t3 sim flow reproduces R1 `expected_A.bin` | `results/simt3_A.log` (last line) |
| E5.9: wall times, phases, load | `results/pair/pair_table.md`, `results/pair/time_*.txt`, `phases_*.txt`, `time_v_*.txt`, `uptime_114394.log` (`python3.12 pairparse.py results/pair`) |
| FFFF: R2 output identical, inverted output image-equal | `results/ffff_t3_V2.log` |
| swap_host built | `results/e3_build_swap.log` |
| xclbin UUIDs and sizes of the t3 difference / inverted xclbins | `results/e3_build_xclbins.log` |
| Card folder contents, hashes | `results/card_sha256.txt`, `results/card_expect/` |
| `.ll` file lacks LUT-as-logic INIT bits | session check of `dl_t3/T0.ll` (grep of frame `0x00042201`: 0 lines); file deleted |
| No `fpga-submit` call | this report; no command of the session used it |
| L template (Brand) on the card: 0 mismatches of 65,536 | `results/card/fpga-results-20261101-230210-338bf31c8cdddea63a1215badb3dc098/meta/stdout.txt` |
| bitpatch.py trained L on the card: 0 mismatches of 65,536 | `results/card/fpga-results-20261101-230310-2be51888461131222c7af131b11605d3/meta/stdout.txt` |
| inverted-FFFF-rule t3 V2 on the card: 0 mismatches of 65,536 | `results/card/fpga-results-20261101-230408-37548a8c8acd4b930c5f77b3bdd8dc3e/meta/stdout.txt` |
