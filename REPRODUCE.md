# Reproducing the results

Results fall into three groups: (1) checks that run on any machine with Python 3.12 from files in this repository, (2) checks that need cluster-only bitstreams, (3) Vivado, `v++` and card runs that need the RCE cluster and the course submission gate. Paths are relative to the repository root.

## 1. Environment

| Item | Value |
|---|---|
| Local | Linux, `/usr/bin/python3.12` (standard library for the bitstream tools; numpy, pandas for drift/model code; torch for training; matplotlib optional for plots). RTX 3070 Ti for training. No script installs a package. |
| Cluster | `ssh fpga` (rce.iiit.ac.in, campus network or VPN only), Slurm `-A cs2401 -p debug -x node04,node05` (GPU nodes fail for Vivado jobs), never run tools on the login node. Vivado/Vitis 2025.1 at `/home/Xilinx/2025.1/`, `LM_LICENSE_FILE=2100@rce.iiit.ac.in`. Cluster Python is 3.6 (the bitstream tools run under 3.6 and 3.12). Quota 20 GB. |
| Environment script | `~/lutnn_r0/smoke/env.sh` on the cluster (sources Vivado/Vitis settings); it is not part of this repository. Scripts under `template/smoke/` are the original smoke test. |
| Device | Part `xcu50-fsvh2104-2-e`, platform `xilinx_u50_gen3x16_xdma_5_202210_1`; R0 feasibility runs used `xcvu9p-flgb2104-2-i`. |

## 2. Cluster directory names

Scripts contain paths such as `~/lutnn_r2/bitmap`. These are real directories on the cluster, named after the project phases in which they were created, and are kept unchanged. The scripts in this repository are copied there before use (`deploy.sh` does this for the model flows).

| Cluster directory | Repository directory it was copied from | Contents |
|---|---|---|
| `~/lutnn_r0/smoke`, `~/lutnn_r0/kan`, `~/lutnn_r0/hw` | `template/`, `hw/checkpoint1/` | smoke test, R0 template flow, first card run |
| `~/lutnn_r1/hw`, `~/lutnn_r1/drift` | `hw/`, `drift/pilot_trades/` | OpenML/CERNBox links (`_x_<tag>`), xclbins, gate files |
| `~/lutnn_r2/bitmap`, `~/lutnn_r2/rq1` | `bitpatch/`, `families/simplified/` | map learning, template bitstreams, family cost builds |
| `~/lutnn_r3/bitmap`, `~/lutnn_r3/fam`, `~/lutnn_r3/rtw` | `bitpatch/`, `families/faithful/`, `baselines/lutram_cfglut5/` | difference bitstream, L, faithful models, runtime-writable builds |

Local work directories outside the repository: `~/rq1_work` (IR files and model directories of the simplified families), `~/fam_work` (faithful models and checkpoints), `~/rtw_work` (runtime-writable model directories), `~/data/lob` (Binance trades, pilot), `~/data/binance_1s` (1 s klines, about 10 GB), `~/jsc_data` (KANELE copy of OpenML JSC), `~/jsc_cernbox` (official JSC file).

## 3. Checks that run from the repository alone

```
python3.12 baselines/amortise.py                                   # self-check OK; rewrites baselines/amortise_table.txt and amortise.png
python3.12 bitpatch/mkarch.py --check                              # arch.json src_sha256 c090c97a...7bd4
cd baselines/lutram_cfglut5 && python3.12 selftest.py poly_w6 dwn_md1 L poly_w12     # needs ~/rq1_work/ir/*.npz for the R2 models
cd families/simplified && python3.12 selftest.py poly_w6 dwn_sm neura_w12b3
cd families/faithful  && python3.12 -P selftest.py                 # fast == literal PolyLUT, golden == float, EFD == brute force
cd drift/klines && python3.12 feat.py --selftest && python3.12 walk.py --selftest      # about 30 s on CPU
cd drift/klines && python3.12 analyze.py --recompute BTCUSDT 10 ft_1h mcc              # one CI from the stored CSV/NPZ
cd drift/pilot_trades && python3.12 bars.py --selftest
cd families/simplified && python3.12 tables.py results_pr          # per-model table from summary.csv
cd baselines/lutram_cfglut5 && python3.12 capacity.py L            # capacity table from stored reports
```

Regenerable items (not stored or not kept): `__pycache__`, `template/gen_scale_*` and `template/gen_sweep` (`gen_scale.py`, `gen_sweep.py`; git-ignored), `baselines/amortise_table.txt` (by `amortise.py`).

## 4. Bitstream tools (need cluster-only template bitstreams)

Template bitstreams are the `BITSTREAM` section of the `v++` xclbins (`xclbinutil --dump-section BITSTREAM:RAW:tmpl.bit`). Copy them from the cluster work directories (`~/lutnn_r2/bitmap/work/`, `~/lutnn_r3/bitmap/work/`), then:

```
cd bitpatch
python3.12 bitpatch.py --selftest tmpl_t3.bit maps/t3.npz                      # SELFTEST PASSED
python3.12 bitpatch.py tmpl_t3.bit maps/t3.npz ../template/gen_openml/patch_A.txt -o out.bit --timing
python3.12 verify.py golden_t3_A.bit out.bit                                    # BYTE-IDENTICAL (header differs only in c,d)
python3.12 bitdiff.py tmpl_t3.bit maps/t3.npz ../template/gen_openml/patch_A.txt -o diff.bit --pads maps/t3.pads.json --verify golden_t3_A.bit --selftest
xclbinutil -i kan_t3.xclbin --replace-section BITSTREAM:RAW:out.bit -o kan_t3A_bp.xclbin
```

CERNBox: template `tmpl_cbt1.bit`, map `maps/cbt1.npz`, patch `../template/gen_cernbox/patch_A.txt`. Large model: `maps/L.npz`, `L/arch.json`, `mkL.py`, `mkT.py` (see the usage line at the top of each script); `run_e2.sh <scratch>` repeats the difference-bitstream checks for t3 and cbt1. `learn_generic.sh` / `learn_generic.tcl` are the generalised map-learning job (`learn.sh` / `learn.tcl` are the original, per-template ones); a new map needs about 30 `write_bitstream` runs: `sbatch learn.sh t3` (after `genruns.py`), copy the `.bit` files, `harvest.py <dir> h.pkl`, `learn.py h.pkl cells_info.txt <patch_dir> maps/t3.npz <template.bit>`, `mkcache.py <template.bit> maps/t3.crc.npz`. Golden held-out bitstreams (`golden_t3/`, `golden_cbt1/`) stay on the cluster.

Cluster-only artifacts (sha256 as recorded in the evidence logs):

| Artifact | sha256 |
|---|---|
| t3 template bitstream | `a3c98d5ea7aea0705d9a2086fdaa89f5545f57f292c3d21d5c69372ed4fe038f` |
| cbt1 template bitstream | `061c42db1ae29a88c21dc44f83446fbf5182f6b48f1e91985bc51e31b3a9407a` |
| `maps/t3.npz` | `e742b100c1db85c4ac2e12851864d17c5750406532ef7245cf23c4753f5aa61d` |
| `maps/cbt1.npz` | `ed752e4d1e7034acc64412936a4cd411e4a20f5d6d63daa743923abc36c8ace5` |
| `maps/L.npz` | `3943552e...` (full value in `bitpatch/maps/L.npz.sha256`) |
| `kan_t3A_bp.xclbin` (30,562,020 B) | `ee5945a82a5532d7c8c1ef3946bf9fd950463133ec9e04d950dad99eae7eaa23` |
| `bp_t3A.bit` | `f1245ac6215ca74db48bf73ada169b07104730cf41a31db71b656acd9ba0bc60` |
| `kan_cbt1A_bp.xclbin` (30,780,095 B) | `7d79d6db68c6d725e1b9135fc0b755d224543afbe6955a35dc8d7f600dce1c4d` |
| `bp_cbt1A.bit` | `b78ee7fb4c1448b231068e1db245d313e778b19739e109d62d7e836b7a1e50fb` |
| L template xclbin (33,061,014 B) / bitstream (32,987,176 B) | prefixes `9b7102b0...` / `a0a857fc...` |
| Card xclbins and hosts of the R3 card folders | [`bitpatch/results/card_sha256.txt`](bitpatch/results/card_sha256.txt) |
| byteman binary (commit 24752871, built locally) | `c42ff64fe5c90de4d449a806ccd717153d0c8af28a703dd0c02f0b451dd53dea` |

Cluster locations: `~/lutnn_r1/hw/kan_t3.xclbin`, `kan_cbt1.xclbin`, `kan_t3A.xclbin`, `kan_cbA.xclbin`, routed checkpoints `_x_<tag>/link/vivado/vpl/prj/prj.runs/impl_1/level0_wrapper_routed.dcp` (about 650 MB per link; `v++` deletes them unless `--save-temps`); `~/lutnn_r2/bitmap/xclbin_bp/`; `~/lutnn_r3/bitmap/work/kan_Lt1.xclbin`, `tmpl_L.bit`. The reorganisation of this repository deleted no cluster artifact.

## 5. Vivado and `v++` flows

All steps go through Slurm; see the header of each script for usage.

| Goal | Scripts | Notes |
|---|---|---|
| Template build and patch (xcvu9p, R0) | `template/gen_kanele.py`, `tmpl.py`, `build.tcl`, `patch_kan.tcl`, `patch_bit.tcl`, `run_*.sh` | needs the KANELE firmware directories (github.com/duchstf/KANELE); `template/gen_cernbox`, `gen_openml` hold the generated sources and patch files |
| U50 kernel: HLS movers, packaging, link | `hw/hls.sh`, `hw/pack.sh`, `hw/pack.tcl`, `hw/link.sh` (`sbatch link.sh <xo> <tag>`), `hw/link.cfg`, `hw/lock.tcl` (opt_design pre-hook, pin locks), `--save-temps` | wrapper `hw/kan_axis.v` (`kan_axis_c.v`: 128-bit input); first-run variants in `hw/checkpoint1/` |
| Golden simulation | `hw/gen_io.py <bits> <prefix>`, `hw/sim.sh`, `hw/tb_axis.v`, `hw/hex2bin.py` | random gaps and back-pressure, seeds 11, 22, 33 |
| Vivado patch path | `hw/patch.sh`, `hw/patch_hw.tcl` | open checkpoint, set INIT, `write_bitstream -cell level0_i/ulp`, `xclbinutil --replace-section` |
| Family cost builds | `families/simplified/build.tcl`, `patch.tcl`, `xsim.sh`, `job.sh`, `deploy.sh <job> <model>...`; `families/faithful/` equivalents | `train_fams.py` (simplified), `train.py`, `dwn.py`, `run_dwn.sh` (faithful) train on the local GPU; `jsc.py`/`get_data.sh`, `data.py` fetch data |
| Clean link pair | `families/simplified/c5/c5_run.sh` (copies of `link.sh`, `pack.sh`, `pack.tcl`, `lock.tcl`, `link.cfg`) | one job, four sequential links; `c5_parse.py` parses the logs |
| L build pair | `bitpatch/buildpair.sh`, `bitpatch/pairparse.py results/pair` | trained against template link |
| Runtime-writable builds | `baselines/lutram_cfglut5/deploy.sh <model> <lutram8|lutram|cfglut>`, `job.sh`, `gen_*.py`, `collect.py`, `tables.py`; card kernel in `hw/` of that directory | `rtwlib.py` needs the IR files in `~/rq1_work/ir` |

## 6. Card runs

The card is reachable only through the course gate. Run `fpga-submit --check <xclbin> host ...` first, then one submission per folder (the folder scripts `submit.sh`, `expect.txt` are in [`bitpatch/results/card_expect/`](bitpatch/results/card_expect/) and [`baselines/lutram_cfglut5/card_lutram_poly_w10/`](baselines/lutram_cfglut5/card_lutram_poly_w10/)). Rules learned: the gate places the xclbin as `design.xclbin`; reference files are passed by bare name (the host prefixes `inputs/`); the host exits 1 whenever any reference mismatches, which one of the two always does; the host in `hw/host.cpp` loads the xclbin (timed), runs 1 warm-up and 10 timed runs and compares with each expected file. Host build: the g++ line in `~/fpga-client/fpga-client/README.md` on a compute node (`bitpatch/buildhost.sh`, `build_swap.sh`). Results of the runs reported here are in the `results/card*` directories listed in [REPORT.md section 3.4](REPORT.md).

## 7. Data and drift

```
cd drift/klines                                                    # RQ3 on 1 s klines (about 10 GB in ~/data/binance_1s)
python3.12 fetch.py ; python3.12 feat.py BTCUSDT                   # data and features
python3.12 walk.py init BTCUSDT 10 ; python3.12 walk.py grid BTCUSDT 10 ft_1h rt_7d oracle_ft ...
python3.12 walk.py choose BTCUSDT 10
python3.12 walk.py test BTCUSDT 10 never ft_1h placebo:ft_1h ...
python3.12 baselines.py BTCUSDT 10 ; python3.12 analyze.py BTCUSDT 10
cd ../pilot_trades                                                 # pilot, needs the three Binance parquet months per asset in ~/data/lob/trades/binance/ASSET/
python3.12 bars.py --selftest ; python3.12 bars.py SOLUSDT ; python3.12 walk.py SOLUSDT 0,1,2 ; python3.12 analyze.py ; python3.12 sens.py
```

The pilot takes about 30 to 40 min for 3 seeds per asset, three assets in parallel on one GPU. `drift/klines/cproj_s17.diff` is a historical patch against a project log that no longer exists; it is kept because the evidence ledger of the klines work cites it.

## 8. Historical logs

Raw logs under `results/` and `logs/` directories are unchanged records of the runs and still mention the phase names (`r1/`, `r2/`, `~/lutnn_r2/...`) and old file names from when they were written. The mapping to the current layout is the table in section 2 and the repository map in [README.md](README.md).
