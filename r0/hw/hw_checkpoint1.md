# Checkpoint 1 hardware run: LUT contents patched without recompiling, on a real Alveo U50

Date: 23 Oct 2026. Model: KANELÉ JSC-OpenML (16 inputs x 6 bit, 5 outputs x 6 bit, 781 table LUT6). Card: Alveo U50 through the course submission gate.

## Result

| Run | xclbin | Contents | Mismatches vs expected | Mismatches vs the other model | xclbin load | Kernel time (median of 10) |
|---|---|---|---|---|---|---|
| 1 | build 1 (`kan.xclbin`) | template as built ("Brand", dense random) | 0 / 65,536 (Brand) | 65,533 (A) | 3,469 ms | 0.273 ms |
| 1b | build 2 (`kan2.xclbin`) | same, second build | 0 / 65,536 (Brand) | 65,533 (A) | 3,474 ms | 0.331 ms |
| 2 | `kan2A.xclbin` | **patched to model A, no recompile** | 0 / 65,536 (A) | 65,533 (Brand) | 3,476 ms | 0.320 ms |

Run 2 used the routed design of build 2 with 781 LUT INITs rewritten and the new bitstream swapped into the xclbin. The card output equals golden A and differs from golden Brand in 65,533 of 65,536 words, so the card demonstrably ran the patched contents. Throughput in run 2: 65,536 samples in 0.320 ms = 204 Msample/s (kernel time covers two XRT run launches and waits, so it includes launch overhead; min 0.297 ms).

## Setup

- Design: AXI-stream wrapper `kan_axis.v` (128-bit in, 32-bit out, free-running core, latency 7, credit-limited FIFO) around the template RTL `tmpl_Brand`, packaged as an `ap_ctrl_none` RTL kernel; HLS data movers `mm2s` and `s2mm` (`io.cpp`); `link.cfg` connects mm2s -> kan_axis -> s2mm. Kernel clock 300 MHz.
- Template LUTs pin-locked (`lock.tcl`, `LOCKPINS_SET 781` in the impl log) so a patch needs no re-route.
- Input: 65,536 random 96-bit words (seed 1), `gen_io.py`. Golden outputs from xsim of the original KANELÉ RTL (xpm ROMs) behind the same wrapper and testbench with random input gaps and random output backpressure.
- Pre-hardware checks (all passed): golden Brand identical for two different gap/backpressure seeds (latency 7 is correct); template RTL output identical to golden Brand; golden A differs from golden Brand in 65,533 of 65,536 words.
- Host (`host.cpp`): loads the xclbin (timed), starts s2mm then mm2s, 1 warm-up plus 10 timed runs, compares output with each expected file; pass means 0 mismatches against the first expected file.

## Build time versus patch-path time

| Path | Step | Time |
|---|---|---|
| v++ link, build 1 | whole link (synth + impl + bitstream) | 61 min 33 s |
| v++ link, build 2 (`--save-temps`) | whole link | 40 min 41 s |
| Patch path (on build 2) | open routed checkpoint | 136.0 s |
| | index cells + set 781 INITs | 0.08 s + 0.46 s |
| | write partial bitstream (`write_bitstream -cell level0_i/ulp`) | 316.0 s |
| | `xclbinutil --replace-section` | 0.38 s |
| | total (excluding checks) | about 453 s (7.5 min) |

The patch path was 5.4x shorter than the second link (8.1x than the first). The two links differ by 20 minutes with the same inputs, so the ratio depends on machine load. HLS (about 50 s each) and packaging (about 1 min) are not included in the link times. Writing the full partial bitstream dominates the patch path (70%); a difference-based bitstream (see `feasibility_study.md`) was not tried here. Checks that are not needed for the patch itself (INIT readback, route summary, timing) took a further 24 s.

## Routed-design checks (patched checkpoint, build 2)

- INIT readback: 781 / 781 correct (0 mismatches).
- Routing: 265,905 routable nets, 265,905 fully routed, 0 unrouted, 0 routing errors.
- Timing at 300 MHz (unchanged by the patch): WNS +0.055 ns; the v++ routed timing summary shows WNS +0.055 ns, WHS +0.009 ns, 0 failing endpoints.
- Control: the same `write_bitstream` on the unpatched checkpoint reproduced the v++ bitstream except 4 header bytes (bytes 186-190, the date/time field). The bitstream inside the v++ xclbin is byte-identical to the `level0_i_ulp_my_rm_partial.bit` written in impl_1, so the patch path writes the same kind of file that v++ ships. Patched bitstream: 30,488,636 bytes (unpatched 30,488,512, compressed partial bitstream).
- `xclbinutil` assigned a new xclbin UUID automatically, so XRT reloaded the design (the results self-verify: A output after the swap).

## What failed, was repeated or was skipped

- First host submission failed (exit 3, host error): the gate places the xclbin as `design.xclbin` in the working directory and the argument given was `kan.xclbin`. Fixed by passing `design.xclbin`. The failed job did not touch the card.
- v++ deletes the Vivado project directory on exit unless `--save-temps` is given, so the routed checkpoint of build 1 was lost. The link was repeated with `--save-temps` (build 2, same sources and options). Run 1 was executed on both builds; the patch was applied to build 2. The two builds' bitstreams are not byte-identical (they differ from byte 184 on); whether the placement differs was not analysed.
- Fix-ups before the build: `pack.tcl` (printing bus interfaces failed; now prints a count), `kan_axis.v` (added `timescale` for xsim), host uses `run.set_arg` and skips the stream argument.
- Skipped: hw_emu run, a card run of the xclbin made from the re-written unpatched bitstream (replaced by the byte comparison above), timing-variation study of the kernel time (0.273, 0.331 and 0.320 ms for three loads of nearly equal designs; no explanation was investigated).
- Gate use: 5 submissions in total: the course `vadd` example as a pipeline check (completed), then 4 for this design (1 failed host argument, runs 1, 1b and 2 completed).

## Files

- Local: `r0/hw/` (sources, `patch_hw.tcl`, `host.cpp`, `sim.sh`, scripts), `r0/hw/results/` (gate result folders `run1_brand_template`, `run1b_brand_template_build2`, `run2_patchedA`, link and patch logs).
- Cluster (`~/lutnn_r0/hw/`): `kan.xclbin`, `kan2.xclbin`, `kan2A.xclbin`, `patchedA.bit`, `unpatched.bit`, routed checkpoint `_x2/link/vivado/vpl/prj/prj.runs/impl_1/level0_wrapper_routed.dcp`.

## Reproducing

Run on the cluster in `~/lutnn_r0/hw/` (copy of `r0/hw/`). All Vivado/v++/xsim/g++ steps go through Slurm (`-A cs2401 -p debug -x node04,node05`), never the login node.

1. Inputs and golden outputs: `python3 gen_io.py` (writes `in.bin`, `in.hex`); `sim.sh golden Brand 11`, `sim.sh golden Brand 22`, `sim.sh golden A 11`, `sim.sh tmpl 33`; `hex2bin.py` converts `out_*.hex` to `expected_*.bin`.
2. Kernels: `hls.sh mm2s`, `hls.sh s2mm`, `pack.sh` (packages `kan_axis.v` + `tmpl_Brand` RTL into `kan_axis.xo`).
3. Template build: `link2.sh` (v++ link with `lock.tcl` as the opt_design pre-hook and `--save-temps`, so the routed checkpoint is kept at `_x2/link/vivado/vpl/prj/prj.runs/impl_1/level0_wrapper_routed.dcp`).
4. Host: build `host.cpp` on a compute node with the g++ command in `~/fpga-client/fpga-client/README.md`.
5. Patch: `patch.sh A` (runs `patch_hw.tcl`: open checkpoint, set INIT from `patch_A.txt`, readback, route/timing check, `write_bitstream -cell level0_i/ulp`), then `xclbinutil -i kan2.xclbin --replace-section BITSTREAM:RAW:patchedA.bit -o kan2A.xclbin`. `patch.sh U` re-writes the unpatched design as a control.
6. Card: `fpga-submit --check ...` first, then `fpga-submit kan2A.xclbin host --input in.bin --input expected_A.bin --input expected_Brand.bin -- design.xclbin inputs/expected_A.bin inputs/expected_Brand.bin` (the gate names the xclbin `design.xclbin`).

## Improving the numbers (next steps, largest expected gain first)

| Cost now | Idea | Expected effect | Notes |
|---|---|---|---|
| `write_bitstream` 316 s (70% of the patch path) | Patch the bitstream file directly: map each LUT INIT bit to its configuration-frame bit (learn it by patching single INIT bits and diffing bitstreams, `r0/lutnn/bitdiff.py`), then flip bits in the shipped `.bit` with a script | Patch path from minutes to seconds; no Vivado needed | Frame CRC/ECC must be recomputed or disabled; R0 found RapidWright cannot do this (`updateUserStateBits` changed 0 bits) |
| same | Difference-based partial bitstream (`write_bitstream -reference_bitfile`) | R0 on xcvu9p: 103 KB in 42 s instead of 80 MB | Unknown whether XRT/the gate accepts it inside an xclbin |
| `open_checkpoint` 136 s | Keep one Vivado session open with the routed checkpoint loaded and apply successive patches to it | Removes 136 s from every update after the first | Simple Tcl server or a loop reading patch files |
| 41-61 min baseline, single runs | Repeat the template link and a traditional link of model A (original KANELÉ ROM design) 2-3 times, recording node and load | Turns 5.4-8.1x into a measured range with variance | The two identical links differed by 20 min |
| Model size | Repeat with CERNBox (5,416 table LUTs) and the R0 synthetic scale nets | Shows how the ratio grows with model size | Patch path should stay nearly flat; link time should grow |
| xclbin load 3.47 s | Load only the changed frames | Milliseconds if partial loading were possible | XRT loads whole xclbins; needs a different shell or ICAP access, likely not available through the gate |
| Kernel 0.27-0.33 ms (ideal 0.218 ms at 300 MHz) | Larger N and more iterations to amortise launch overhead; `--kernel_frequency` above 300 MHz (the template met ~1 GHz on xcvu9p) | Higher measured throughput | Throughput is not the project's claim; low priority |
