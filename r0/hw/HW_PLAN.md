# Checkpoint 1 hardware run: plan (deadline: results by 22:30 IST, 23 Oct 2026)

Goal: run the updatable-LUT template of the KANELÉ JSC-OpenML model on the real U50 card,
then patch its LUT contents to the trained model A **without recompiling** and run that too.

- **Run 1:** template as built (dense random contents "Brand"). The card output must equal
  golden Brand and must differ from golden A.
- **Run 2 (headline):** same routed design, LUT INITs patched to model A, new bitstream
  swapped into the xclbin. The card output must equal golden A and must differ from golden Brand.

## Environment (must-know)
- Local repo: `/home/abhishekg/Documents/FPGA_Proj` (git, branch main, remote `fpga_project`).
  This plan and the kernel sources: `r0/hw/`. R0 flow for reference: `r0/lutnn/`
  (`patch_kan.tcl`, `common.tcl`, `simk.sh`). R0 results: `feasibility_study.md`.
- Cluster: `ssh fpga` (rce.iiit.ac.in, user cs2401.13). SSH is flaky, so wrap calls in retry
  loops (`for i in 1 2 3; do ssh -o ConnectTimeout=15 fpga '...' && break; sleep 5; done`).
- **Never run Vivado/v++/xsim/g++ on the login node.** Use Slurm:
  - interactive: `srun -A cs2401 -p debug -c 8 --mem=16G --time=01:00:00 -x node04,node05 bash -c '...'`
  - batch: `sbatch -A cs2401 -p debug -c 8 --mem=32G --time=04:00:00 -x node04,node05 ...`
  - always exclude node04 and node05 (Vivado jobs fail there).
- Toolchain: `source ~/lutnn_r0/smoke/env.sh`. It sets Vitis 2025.1, XRT, PLATFORM=xilinx_u50_gen3x16_xdma_5_202210_1,
  and LM_LICENSE_FILE=2100@rce.iiit.ac.in. For plain Vivado: `source /home/Xilinx/2025.1/Vivado/settings64.sh`
  and `export LM_LICENSE_FILE=2100@rce.iiit.ac.in`.
- Disk quota: 20 GB, ~7.6 GB used. Delete `hw_emu`/scratch dirs when done. Keep the routed DCP and the xclbins.
- Model files on the cluster: `~/lutnn_r0/kan/gen_openml/`
  - `orig/` (KANELÉ RTL + `memA/`, `memBrand/` ROM .mem files) is the golden reference;
  - `tmpl_Brand/` is the template RTL with dense random placeholder contents (this is what gets built);
  - `patch_A.txt` holds 781 lines `<leafcellname> 64'h<INIT>`, which take template → model A.
- Card submission kit: `~/fpga-client/fpga-client/` (README.md, AGENTS.md, host.cpp skeleton).
  - Check first: `./fpga-submit --check X.xclbin host [--input F]...`.
  - Then submit: `./fpga-submit X.xclbin host --input F ... -- ARGS`.
  - The result lands in `fpga-results-*/` (`meta/status`, `meta/stdout.txt`, `out/`).
  - Limits: 5 min per job, 2 queued, a few per hour.
  - The vadd example ran OK today, so the pipeline works.
- **Forbidden:**
  - using the course GEMM grader or `~/token.txt`;
  - probing or attacking the gate;
  - `git push`;
  - adding any "Co-Authored-By"/AI trailer to commits.

## Already written (in `r0/hw/`, copy to `~/lutnn_r0/hw/` on the cluster)
- `kan_axis.v`: AXIS wrapper with ports ap_clk, ap_rst_n, s_axis (128 b), m_axis (32 b).
  - It contains the input register `din` and instantiates VHDL entity `top` (din_flat 96 b → dout_flat 30 b).
  - The KAN core is free-running with latency D=7 (from the RTL: table reg, s1, sum, layer reg, table reg, s1, sum).
  - A 64-deep FIFO with a credit limit of 40 handles backpressure.
- `tb_axis.v`:
  - streams `in.hex` (N 128-bit words, `$readmemh`) with random gaps and random backpressure, and writes `out.hex`;
  - plusargs `N=`, `SEED=`.
- `io.cpp` + `hls_mm2s.cfg`, `hls_s2mm.cfg`: HLS data movers `mm2s` (m_axi → axis 128) and `s2mm` (axis 32 → m_axi).
- `pack.tcl`:
  - packages kan_axis + `$TMPL/*.vhd` into `kan_axis.xo` (ap_ctrl_none RTL kernel);
  - run from a dir containing kan_axis.v, with env TMPL set.
- `lock.tcl`: opt_design pre-hook that sets LOCK_PINS on the template LUT6 cells (expect 781).
- `link.cfg`: nk + stream_connect mm2s_1 → kan_axis_1 → s2mm_1.

All of it is untested. Fix whatever breaks, keeping changes minimal.

## Steps

### S1. Inputs + golden (≈30 min, compute node)
1. Write a small `gen_io.py` (python3.6-compatible, or run it locally). Fix N=65536 and seed=1, with random 96-bit
   inputs. Write:
   - `in.bin`: N × 16 bytes, little-endian 128-bit, upper 32 bits zero;
   - `in.hex`: one 32-hex-digit line per word, MSB first, for `$readmemh`.
2. Golden sim with the original KANELÉ RTL (as in `r0/lutnn/simk.sh`):
   - copy `orig/memX/*.mem` into the sim dir;
   - `xvhdl PkgKAN PkgLUT LUT_0 LUT_1 KAN top`, `xvlog kan_axis.v tb_axis.v`;
   - `xelab -L xpm tb -s sim`, `xsim sim -runall -testplusarg N=65536 -testplusarg SEED=..`.
   - Do this for X = Brand and X = A, and convert `out.hex` → `expected_Brand.bin`, `expected_A.bin` (uint32 LE).
3. **Latency check:** rerun golden Brand with a different SEED (different gap/backpressure pattern).
   - Outputs must be identical; if D were wrong, they would depend on the gap pattern.
   - Also check golden A ≠ golden Brand.
4. Template sim: `xvhdl` the `tmpl_Brand/*.vhd` files (order: PkgKAN PkgLUT tables KAN top), `xelab -L unisim`.
   Its output must equal golden Brand.

### S2. Kernels + hardware build (start by ~18:15, build takes 1.5–3 h)
1. `v++ -c --mode hls --config hls_mm2s.cfg --work_dir build/hls_mm2s` (same for s2mm) → `.xo`.
2. `TMPL=~/lutnn_r0/kan/gen_openml/tmpl_Brand vivado -mode batch -source pack.tcl` → `kan_axis.xo`.
   Check the printed BUSIFS include s_axis, m_axis and ap_clk.
3. sbatch the link, timing it with `/usr/bin/time` and recording the start/end clock time:
   ```
   v++ -l -t hw --platform $PLATFORM --config link.cfg \
     --vivado.prop run.impl_1.STEPS.OPT_DESIGN.TCL.PRE=$PWD/lock.tcl \
     --temp_dir _x -o kan.xclbin build/hls_mm2s/mm2s.xo build/hls_s2mm/s2mm.xo kan_axis.xo
   ```
   Confirm LOCKPINS_SET 781 in the impl logs.
4. Optional, in parallel: a hw_emu link plus a host run, as a safety net
   (`emconfigutil`, `XCL_EMULATION_MODE=hw_emu`). Skip it if time is short.

### S3. Host (while the build runs)
- Start from `~/fpga-client/fpga-client/host.cpp`.
- Args: `xclbin expected1.bin [expected2.bin ...]`.
- Read `inputs/in.bin` (N from the file size).
- Time `device.load_xclbin`.
- Kernels `mm2s`, `s2mm`; `kan_axis` is ap_ctrl_none, so the host does not touch it.
- Per run, start s2mm(out, n) first, then mm2s(in, n), and wait for both.
- Do 1 warm-up run plus 10 timed runs and take the median.
- Compare the output with each expected file and report the mismatches for each one.
- PASS (exit 0) means expected1 has 0 mismatches.
- Write `out.bin` and `metrics.txt`, and print a `RESULT:` line.
- Build it on a compute node with the README's g++ command.

### S4. Card run 1 (as soon as kan.xclbin exists)
```
./fpga-submit --check kan.xclbin host --input in.bin --input expected_Brand.bin --input expected_A.bin
./fpga-submit kan.xclbin host --input in.bin --input expected_Brand.bin --input expected_A.bin \
    -- kan.xclbin inputs/expected_Brand.bin inputs/expected_A.bin
```
Expect 0 mismatches vs Brand and many vs A.

### S5. Patch → model A without recompiling (start as soon as the build finishes)
1. Find the routed DCP under `_x/link/vivado/vpl/prj/prj.runs/impl_1/` (`*_routed.dcp`).
   Find out exactly how v++ wrote the bitstream there (`runme.log`, the impl tcl, the `write_bitstream` command:
   expect a partial bitstream for the dynamic region / `-cell level0_i/ulp`). Then check how that
   .bit ends up in the xclbin:
   - `xclbinutil --info -i kan.xclbin`;
   - `xclbinutil -i kan.xclbin --dump-section BITSTREAM:RAW:orig_bs.bit`;
   - compare it byte-for-byte with the .bit in impl_1.
2. Write `patch_hw.tcl`, modelled on `r0/lutnn/patch_kan.tcl`:
   - open_checkpoint;
   - index the LUT6 cells under `*kan_axis_1/*` by leaf name;
   - set INIT from `patch_A.txt`;
   - read back all 781 INITs, route_summary (0 unrouted) and WNS (`report_timing_summary`);
   - write the same bitstream as v++ did.
   Time each step: open, set INIT, write_bitstream.
3. Sanity check: running the same write_bitstream on the **unpatched** DCP should reproduce the v++ .bit
   (byte-identical, or identical apart from a timestamp/header). Note the result.
4. `xclbinutil -i kan.xclbin --replace-section BITSTREAM:RAW:patchedA.bit -o kanA.xclbin`, then time it.
   - If XRT might skip reloading because the UUID is the same, the outputs self-verify (A vs Brand).
   - If run 2 returns Brand outputs, give kanA a new UUID: patch the header uuid bytes; find the offset by
     searching for the uuid bytes shown by `xclbinutil --info`.

### S6. Card run 2
Same as run 1, with kanA.xclbin and the expected files in the order (A, Brand).
Expect 0 mismatches vs A.

### S7. Results + write-up (by 22:30)
- Put the result folders (meta + metrics, small files only), logs and timings in `r0/hw/results/` locally.
- Write `r0/hw/hw_checkpoint1.md` as a concise report in an **impersonal voice** (no I/we/our/you). Cover:
  - setup;
  - what ran on the card;
  - pass/fail with mismatch counts;
  - card metrics (load time, kernel time, throughput);
  - the build timing vs the patch-path timing (v++ link wall time vs open+INIT+bitgen+xclbinutil);
  - the routed-design checks (INIT readback, unrouted=0, WNS);
  - what failed or was skipped.
- Append §16 "Hardware run (Checkpoint 1)" to `CProj_research.md`.
- Commit locally with a plain message and no trailer. Do not push.

## Fallbacks (decide quickly, don't sink time)
- **v++ link fails on the RTL kernel packaging:** read the error, fix pack.tcl (interface inference,
  clock association, reset polarity), relink.
- **Repackaging is not accepted by XRT/gate, or run 2 fails:** report run 1 plus a patched-DCP
  post-route netlist sim vs golden A (as in R0, `write_verilog -mode funcsim` + tb). Clearly state that the
  card was not shown running patched contents.
- **Build not finished by 21:30:** report S1/S3 and the partial status honestly. Do not fabricate.
