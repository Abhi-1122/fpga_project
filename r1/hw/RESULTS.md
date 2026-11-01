# R1 Track B: repeat builds, traditional baseline and CERNBox scaling (Alveo U50)

Date: 26 Oct 2026. Flow, scripts and gate rules as in `r0/hw/hw_checkpoint1.md`; scripts copied and generalised here (`link.sh`, `pack.sh`/`pack.tcl`, `patch.sh`, `sim.sh`, `kan_axis_c.v`). Cluster work dir `~/lutnn_r1/hw`. Everything ran through Slurm (`-x node04,node05`).

## Status in one paragraph

All builds, golden simulations, patches and routed-design checks were completed. The course submission gate rejected the first 6 CERNBox bundles on 26 Oct (gate-side sandbox failure, `bwrap: Creating new namespace failed: nesting depth or /proc/sys/user/max_*_namespaces exceeded`, status `error:sandbox-setup`; result folders in `results/gate_rejected/`). **After the gate was fixed, the CERNBox card runs passed on 31 Oct** (section B2a): the template card output matches Brand with 0 of 65,536 mismatches, and the patched xclbin (no recompile) matches model A with 0 of 65,536 mismatches.

## B1 Link times: template versus traditional, with node and load

All four links of this session ran at the same time on the same node (node01) together with golden simulations, so the times include contention and are only comparable among themselves. Times are the whole `v++ -l` wall time (HLS about 50 s and packaging about 1 min not included). `uptime` load average is the 1-minute value.

| Link | Design | Node | Start | Load at start | Load at end | Wall time |
|---|---|---|---|---|---|---|
| t3 | OpenML **template** (Brand contents, 781 pin-locked LUT6) | node01 | 19:57:51 | 14.5 | 4.2 | **1 h 13 min 46 s** |
| o1 | OpenML **traditional**, model A (original KANELÉ RTL, xpm ROMs from `memA/*.mem`) | node01 | 19:58:52 | 16.0 | 8.0 | **1 h 09 min 25 s** |
| o2 | same as o1 | node01 | 19:58:52 | 16.0 | 8.4 | **1 h 09 min 52 s** |
| cbt1 | CERNBox **template** (Brand, 5,416 pin-locked LUT6) | node01 | 20:07:42 | 45.6 | 10.6 | **59 min 25 s** |
| Checkpoint 1, build 1 | OpenML template | not recorded | 17:40 (23 Oct) | not recorded | | 1 h 01 min 33 s |
| Checkpoint 1, build 2 | OpenML template | not recorded | | not recorded | | 40 min 41 s |

- The traditional design is the original KANELÉ RTL with the `.mem` paths made absolute in `KAN.vhd` (reachable by synthesis on the shared home), packaged with the same wrapper and movers (`pack.sh orig_A`). No fall-back to template RTL was needed. `lock.tcl` found 0 cells to lock in this design (expected) and 781 / 5,416 in the templates.
- OpenML template link time over three builds: 40.7, 61.6, 73.8 min (mean 58.7 min); traditional model-A links: 69.4 and 69.9 min. **A template-versus-traditional difference in link time is not visible**: the spread between identical template builds (40.7 to 73.8 min) is larger than the difference between template and traditional (73.8 versus 69.4 and 69.9 min, run side by side). The two traditional links, run under the same load, differ by 27 s; the two xclbins are not byte-identical (first differing byte 297, not analysed further); both have WNS +0.055 ns and identical endpoint counts.
- All four routed designs meet timing at 300 MHz: WNS +0.055 ns, WHS +0.009 ns, 0 failing endpoints.
- The link time depends mainly on machine load, not on the design variant: at the same 300 MHz kernel and with the same shell, the 7x larger CERNBox template was not slower than the OpenML ones in this session.

## B2 CERNBox on the U50

Design: `gen_cernbox` template, 16 inputs x 8 bit = 128-bit data word, 5 outputs x 6 bit = 30-bit result, 5,416 table LUT6, 2 layers. Wrapper `kan_axis_c.v` is `kan_axis.v` with the input register widened to 128 bits (`sed` of two lines).

**Latency D = 7.** Derived from the generated `KAN.vhd`: the pipeline has the same stages as OpenML (table register, first adder level, sum register, layer-0 output register, table register, first adder level, sum register), i.e. 7. Confirmed with the two-seed xsim check: golden Brand output for gap/backpressure seeds 11 and 22 is bit-identical (same md5), so the latency is right.

**Pre-hardware simulation checks (all 65,536 random 128-bit words, `sim.sh`):**

| Check | Result |
|---|---|
| golden Brand, seed 11 versus seed 22 | identical (0 / 65,536 differ) |
| template RTL (`tmpl_Brand`, unisim) versus golden Brand | 0 / 65,536 mismatches |
| golden A versus golden Brand | 65,531 / 65,536 differ (the two models are distinguishable on the card) |

**Patch path (routed checkpoint of `cbt1`, run concurrently with the OpenML patch on node01):**

| Step | OpenML (t3, 781 INITs) | CERNBox (cbt1, 5,416 INITs) | Checkpoint 1 (OpenML) |
|---|---|---|---|
| open routed checkpoint | 150.4 s | 152.5 s | 136.0 s |
| index cells + set INITs | 0.1 s + 0.7 s | 0.2 s + 4.9 s | 0.08 s + 0.46 s |
| write partial bitstream (`-cell level0_i/ulp`) | 373.0 s | 382.9 s | 316.0 s |
| `xclbinutil --replace-section` | 0.5 s | 0.9 s | 0.38 s |
| **Patch path total** | **524.7 s (8.7 min)** | **541.4 s (9.0 min)** | 453 s (7.5 min) |
| INIT readback / route check / timing check (extra) | 30 s | 34 s | 24 s |
| INIT readback | 781 / 781 | 5,416 / 5,416 | 781 / 781 |
| Routing (patched checkpoint) | 265,905 nets, 0 unrouted, 0 errors | 268,043 nets, 0 unrouted, 0 errors | 265,905 nets, 0 unrouted |
| WNS (checkpoint timing, 300 MHz) | +0.055 ns | +0.055 ns | +0.055 ns |

The WNS equals the v++ routed value in all builds, so the worst path lies outside the patched table LUTs.


## B2a CERNBox card runs (31 Oct 2026)

Run from `~/lutnn_r1/hw/cb` with `fpga-submit <xclbin> host --input in.bin --input expected_A.bin --input expected_Brand.bin -- design.xclbin expected_A.bin expected_Brand.bin` (`fpga-submit --check` passed first). The host prefixes `inputs/` itself, so the reference files are passed by bare name; the first 31 Oct submission passed `inputs/expected_A.bin`, and the host stopped with `cannot open inputs/inputs/expected_A.bin` (exit 3, before touching the kernel). The host exits 1 ("FAIL") whenever any reference file mismatches, which one of the two always does.

| Run | xclbin (sha256 prefix) | mismatches vs A | mismatches vs Brand | xclbin load | kernel median | gate status |
|---|---|---|---|---|---|---|
| template | `kan_cbt1.xclbin` (f298345c) | 65,531 | **0** | 3,577 ms | 0.265 ms | exit 1 (expected, see above) |
| patched to A, no recompile | `kan_cbA.xclbin` (749ce88b) | **0** | 65,531 | 3,582 ms | 0.311 ms | completed |

n = 65,536 output words per run. 65,531 is the number of words in which A and Brand differ in simulation (`results/cbsim_*.log`), so both card runs match their own model on every word and differ from the other model exactly where the models differ. The gate log of the patched run records the template's xclbin UUID (`aefe7e11...`) as loaded before the run; the patched xclbin keeps that UUID, and the A-matching output shows the patched bitstream was loaded. Result folders: `results/card_cb/`.

## Patch path versus link, and scaling with model size

| Design | Link wall time | Patch path | Ratio |
|---|---|---|---|
| OpenML (781 table LUT6) | template 73.8 min (this session), 40.7 and 61.6 min (Checkpoint 1); traditional 69.4 and 69.9 min | 8.7 min (this session), 7.5 min (Checkpoint 1) | 8.4x (template 73.8 min), 8.0x and 7.9x (traditional 69.9 and 69.4 min); Checkpoint 1: 5.4x and 8.1x |
| CERNBox (5,416 table LUT6, 6.9x more) | template 59.4 min (one build) | 9.0 min | 6.6x |

- Each link is compared with the patch path measured in the same session. The speed-up of the patch path over a full link is **5.4x to 8.4x for OpenML** (five links, two sessions) and **6.6x for CERNBox** (one build). The CERNBox ratio lies inside the OpenML range.
- **The patch path is almost flat in model size**: 8.7 to 9.0 min for 781 versus 5,416 LUTs (+3%), and 7.5 min in Checkpoint 1. Its cost is the checkpoint opening (about 150 s) and writing the partial bitstream of the whole dynamic region (about 375 s), neither of which depends on the table content; setting INITs grew from 0.7 s to 4.9 s.
- **The link time did not grow measurably with model size** in this data (59 min for CERNBox versus 41 to 74 min for OpenML), so the ratio does not grow either. With 6.9x more table LUTs inside a design dominated by the shell, the kernel is a small part of the implementation. The R0 full-chip results on xcvu9p (ratio 2.9x to 8.5x from 2k to 98k LUT6) remain the evidence that the ratio grows for much larger designs. One sample per design and uncontrolled load do not allow a stronger statement.

## What failed, was skipped or is open

- CERNBox card runs passed on 31 Oct (B2a). Not run on the card: the traditional design and the OpenML t3 builds (not requested; the OpenML patched xclbin `kan_t3A.xclbin` exists but was not submitted to keep within gate limits). 
- An attempt to substitute a post-route functional netlist simulation of the kernel cell (`write_verilog -cell`) was abandoned after 30 min: the simulation produced undriven upper bits and did not finish, and no conclusion was drawn from it. The evidence for the patched CERNBox design is therefore limited to the routed-design checks above (INIT readback, 0 unrouted, timing) plus the RTL golden and template simulations.
- Submissions: 6 rejected attempts to the gate, all with the same unpack error (attempts 1 to 4 at 21:14, 21:25, 21:26 and 21:28, attempt 5 at 21:52, attempt 6 at 22:31 IST; attempts 3 and 4 followed the previous one after only about 1 min and added nothing). No attempt reached the card, so the card state was not touched. The error text is in `results/gate_rejected/*/meta/unpack.stderr`; it points to a namespace limit on the gate host, which could not be fixed from the user side.
- Per-link time is a single sample with large contention effects (3 to 4 simultaneous builds on one node, load 14 to 46 at start). Repeating the template builds on an otherwise idle node would give cleaner link distributions.
- `v++` link time excludes HLS (about 50 s per kernel) and `pack.tcl` (about 1 min), as in Checkpoint 1.

## Files

- Local: `r1/hw/` scripts and `results/` (link time files `time_*.txt`, patch logs `patch_*.log`, CERNBox sim logs `cbsim_*.log`, `xclbinutil_cbA.log`, `gate_rejected/`).
- Cluster (`~/lutnn_r1/hw/`): `kan_t3.xclbin`, `kan_o1.xclbin`, `kan_o2.xclbin`, `kan_cbt1.xclbin`, patched `kan_cbA.xclbin` and `kan_t3A.xclbin`, `patched_cbA.bit`, `patched_t3A.bit`, golden outputs `cb_expected_{Brand,A}.bin`, routed checkpoints `_x_<tag>/link/vivado/vpl/prj/prj.runs/impl_1/level0_wrapper_routed.dcp` (about 650 MB per link directory; 12 GB of the 20 GB quota in use).

## Reproduce

`pack.sh <src dir> <out.xo> [wrapper.v]` (srun), `sbatch link.sh <xo> <tag>` (records node, uptime and wall time to `time_<tag>.txt`), `sbatch patch.sh <tag> <patch.txt> <out-tag>`, `sim.sh <gen> <wrapper.v> <in.hex> <A|Brand|tmpl> <seed> <prefix>`, then `xclbinutil -i kan_<tag>.xclbin --replace-section BITSTREAM:RAW:patched_<out>.bit -o kan_<out>.xclbin` and, in a directory holding `in.bin`, `expected_*.bin`, `host`, `fpga-submit` as in `r0/hw/hw_checkpoint1.md` (the gate names the xclbin `design.xclbin`).
