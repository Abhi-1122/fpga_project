# Track D: runtime-writable baselines (LUTRAM, CFGLUT5), Alveo U50 part, Vivado 2025.1

Date: 1 Nov 2026. Part `xcu50-fsvh2104-2-e`, out-of-context, clock target 3.333 ns, R2 flow (`build.tcl` is `r2/rq1/build.tcl` without the template additions). Slurm only (`-A cs2401 -p debug -x node04,node05`). No card, grader, gate or `fpga-submit` was used. Cluster directory `~/lutnn_r3/rtw` (129 MB at the last check). The cluster was unreachable for about 1.5 h in the middle of the session; this delayed jobs but changed no result.

## 1. Summary

- Three writable implementations of the R2 netlist (same `ir.py` `top_module`, wiring, input register, per-neuron output register, output format): **LUTRAM from explicit RAM64M8 (primary baseline)**, LUTRAM inferred from behavioural Verilog (kept for comparison), and CFGLUT5. Only the table implementation differs.
- **D4 holds for 19 builds** (6 R2 models x 3 implementations, plus `L` for CFGLUT5; the six RAM64M8 builds were redone after the packing change below). `L` with the cross-neuron RAM64M8 has no D4 run (the load takes 417,280 cycles, two loads were estimated at about 10 h of xsim; stage cancelled, `results/L_lutram8/stages.log`); the earlier per-neuron `L` RAM64M8 netlist did pass D4 (`results/old_perneuron/L_lutram8/funcsim.log`), but that is a different netlist: on the post-route funcsim netlist, load A gives 0 mismatches against golden A, rewrite to B gives 0 mismatches against golden B, and both negative controls mismatch on every vector (section 4).
- **Area (template = R2 template LUT count, same model; RAM64M8 with cross-neuron packing):** RAM64M8 1.21 to 1.33 times the template at every size (`poly_w6` 1.33, `poly_w8` 1.33, `poly_w10` 1.28, `poly_w12` 1.21, `poly_w12b3` 1.21, `dwn_md1` 1.26, `L` 1.27). CFGLUT5 is about 2.0 at every size (1.8 to 2.1). Inferred LUTRAM is 1.9 to 2.5 (2.4 for `dwn_md1`). Slices are packed across neurons within a layer, 7 per RAM64M8 (fill 92% for `poly_w6`, at least 97.5% for all other models). Earlier per-neuron packing (kept in `results/old_perneuron/`) gave 4.0 (`poly_w6`), 2.04 (`poly_w8`), 7.5 (`dwn_md1`) and 1.16 to 1.26 at k >= 10, with 64 cycles per neuron.
- **Timing:** at 3.333 ns, all R2-size builds meet timing with 0.07 to 1.9 ns slack. The large model `L` does **not** meet 300 MHz in any writable form: RAM64M8 WNS -0.268 ns (it was -0.019 ns with per-neuron packing), CFGLUT5 -0.009 ns, inferred LUTRAM -0.812 ns, against +0.188 ns for the `L` template built with the unchanged R2 flow (single placement each; -0.009 is within placement noise, the other two are not).
- **Update time at 300 MHz:** cross-neuron RAM64M8 writes the same row of 7 slices per cycle, 64 cycles per group, on a bus of 21 to 27 bits: 79 us (`poly_w10`) and 1.39 ms (`L`). This is the price of the dense packing: per-neuron packing needed 16 us and 50 us but 8 LUTs per mostly empty group at small k. The one-entry-per-cycle inferred LUTRAM needs 259 us (`poly_w10`) and 3.2 ms (`L`). CFGLUT5 needs 32 x longest chain cycles: 13.7 us (`poly_w10`), 54.6 us (`L`).
- **Capacity:** the device holds about 52.5 Mbit of template tables, RAM64M8 (cross-neuron) 22.6 Mbit, 19 Mbit inferred, 12.9 Mbit as CFGLUT5/SRL (linear extrapolation from `L`, section 5).
- **D6 (card):** the LUTRAM `poly_w10` kernel (inferred LUTRAM top, write stream) was built, linked (WNS +0.054 ns) and **run on the card by the main session on 1 Nov 20:44 IST: PASS**, 0 mismatches for A and B, controls 65536/65536 (section 6). The D6 kernel was not rebuilt after the RAM64M8 packing change.
- Dropped: `kan_openml` (section 7). Not done: see section 8.

## 2. What was built

| file | role |
|---|---|
| `rtwlib.py` | shared: model loading (R2 IR via `~/rq1_work/ir`; `L` from `r3/bitmap/L/arch.json`), top-level rewrite of `ir.top_module`, shared MUXF7/MUXF8/LUT mux tree, vectors and goldens, testbench text |
| `gen_ram64m8.py` | LUTRAM from explicit `RAM64M8` primitives (impl `lutram8`, primary) |
| `gen_lutram.py` | LUTRAM inferred (impl `lutram`; `P` write ports; `SP=1` single-port variant, impl `lutramsp`, generated, not built) |
| `gen_cfglut.py` | CFGLUT5, one chain per neuron |
| `selftest.py` | replays generated write words (inferred LUTRAM P = 1, 3, 7; RAM64M8 rows) and load words (CFGLUT5 chains) into Python models and checks that the IR tables are rebuilt (run: `poly_w6 dwn_md1 L poly_w12`: OK) |
| `check_arch.py` | regenerates `L` wiring (`train_fams.py` + `ir.prune`) and compares with Track E's `arch.json` |
| `build.tcl`, `common.tcl`, `xsim.sh`, `job.sh`, `deploy.sh`, `collect.py`, `tables.py`, `capacity.py` | flow, simulation, Slurm job, copy to cluster, results collection and tables, D5 |
| `build_tmpl.tcl`, `job_tmpl.sh`, `mk_Ltmpl.py` | unchanged R2 template flow for the `L` template reference (`results/Ltmpl_ref/`) |
| `host_rtw.cpp`, `gen_card.py`, `hw/`, `card_lutram_poly_w10/` | D6 (section 6) |

**RAM64M8 variant (primary LUTRAM).** Port semantics from UG974, RAM64M8 page (docs.amd.com/r/en-US/ug974-vivado-ultrascale-libraries/RAM64M8, v2026.1, fetched 1 Nov 2026; cited in the header of `gen_ram64m8.py`): 64-deep x 8-bit multi-port RAM in one SLICEM, `DOA`..`DOG` asynchronous read outputs addressed by `ADDRA`..`ADDRG`, `DIA`..`DIG` write data, **the write address of all eight data inputs is `ADDRH`**, `DOH`/`DIH` is the H port and its read address is also `ADDRH`, shared `WE` and `WCLK`. The page text is internally inconsistent in places (the instantiation template names `ADDRD` as the write address, and `DIH` is called 2-bit wide); the port table and the simulation model `RAM64M8.v` agree on `ADDRH`, which is what the generator uses. Use in the generator:
- Port H cannot hold an eighth slice: its read address equals the write address, but a slice is read at the neuron's input `a`. `DIH = 0`, `DOH` unused. So 7 slices per primitive, 8 LUTs.
- Packing (cross-neuron): a neuron's tables are split into slices c = b x 2^(k-6) + j (output bit b, 64-entry segment j). Within a layer all slices of all neurons (neuron-major, then c) form one flat list cut into groups of 7; a group may mix neurons because the read ports A..G have independent addresses. Only the last group of a layer can be partly empty. All 7 slices of a group are written in the same cycle at the same row (`ADDRH`) with their own `DI` bits.
- Write interface (one port): `wr_en`, `wr_grp` (global group id, 7 to 13 bits), `wr_row` (6 bits), `wr_data` (7 bits); one cycle writes row `r` of the 7 slices of one group, 64 cycles per group. The group write enable is `hi_dec[grp>>6] & lo_dec[grp&63]` (shared decoders, one LUT2 per group). Bus width 21 to 27 bits including the enable. A one-entry bus could not fill a group, because one entry touches only the nb <= 4 slices of one segment.
- `selftest.py` replays the group write words and rebuilds every neuron's table; it asserts every slice is in exactly one group and fill above 90%.
- Reads multiplex the 64-entry slices with the R2 template's MUXF7/MUXF8/LUT tree (a[6] first). No `DONT_TOUCH` or other constraint.

**Inferred LUTRAM.** Per neuron a `2^k x nb` array `(* ram_style = "distributed" *)`, asynchronous read at the neuron's input bits then the R2 output register, synchronous write `if (we && ws == ID) m[wa] <= wd`; shared bus `wr_en`, `wr_sel`, `wr_addr` (entry), `wr_data` (one entry).

**CFGLUT5.** One 32-entry x 1-bit leaf per `CFGLUT5` (O6). A 64-entry slice is 2 leaves + `MUXF7`, then `MUXF8` and the LUT mux tree. One chain per neuron (`CDO` of leaf c to `CDI` of leaf c+1, bit-major), common `CE`. **Shift order and bit meaning:** the UG974 CFGLUT5 page (docs.amd.com/r/en-US/ug974-vivado-ultrascale-libraries/CFGLUT5, v2026.1, fetched 1 Nov 2026) gives the ports and the cascade (CDO to CDI of the next LUT, 32 bits per LUT) but does **not** state the shift direction or bit order. The direction was taken from the Xilinx simulation model shipped with the tool, `/home/Xilinx/2025.1/Vivado/data/verilog/src/unisims/CFGLUT5.v`: `data <= {data[30:0], CDI}` on `CLK` with `CE`, `O6 = data[{I4..I0}]`, `CDO = data[31]`. The first bit shifted in ends at `INIT[31]`; a chain of L leaves needs 32 L cycles and the first 32 bits land in the last leaf (header of `gen_cfglut.py`).

**UG574 and the CFGLUT5 to SRLC32E retargeting.** The UG574 page "CLB Overview" (docs.amd.com/r/en-US/ug574-ultrascale-clb/CLB-Overview, fetched 1 Nov 2026) states that a SLICEM LUT can be "a 64 x 1 or 32 x 2 memory" (distributed RAM, combinable across the eight LUTs of a SLICEM) and "a 32-bit shift register (SRL32)". It does not mention CFGLUT5. No UG574 or UG974 text was found that says CFGLUT5 is implemented as an SRL. What was observed: Vivado 2025.1 expands the `CFGLUT5` macro (`unisim_comp.v:3131`) into `SRLC32E` cells, one per 32 entries, with no `CFGLUT5` cell left after synthesis. That is consistent with the documented structure (a CFGLUT5 is a 32-bit serial-loaded LUT whose read is a 5-bit address into the same 32 bits, which is the SRL32 structure in a SLICEM), but it is an inference from the tool behaviour, not a documented statement. The deviation stays flagged (section 7, item 3).

## 3. Primitive mapping (D1 check, "Primitives" section of `rw_util.rpt`)

| impl | what `report_utilization` shows | evidence |
|---|---|---|
| LUTRAM RAM64M8 | no `RAM64M8` reference name: each RAM64M8 appears as **8 `RAMD64E`** (`poly_w6`: 14 groups, 112 memory LUTs; `poly_w10`: 372 groups; `poly_w12`: 1,610; `L`: 6,520). The groups were checked in the routed design: every RAM64M8 parent has exactly 8 `RAMD64E` and all 8 sit in one SLICE (`RAMGROUPS parents=N in_one_slice=N with_8_RAMD64E=N` for N = 14, 73, 75, 372, 1,610, 1,665, 6,520: no group was split, so cross-neuron packing did not hurt placement) | `results/<model>_lutram8/rw_vivado.log.gz` (line `RAMGROUPS`); `ram_groups` column of `results/summary.csv` |
| LUTRAM inferred | `RAMD64E` only (no registers, no BRAM), one `RAMD64E` per 64 x 1 per port; two per dual-port 64 x 1 (`poly_w6`: 180 `RAMD64E` for 90 table LUT6) | `results/poly_w6_lutram/rw_util.rpt` section 9 |
| CFGLUT5 | `SRLC32E`, no `CFGLUT5` cell in the routed design (section 2) | `results/poly_w6_cfglut/rw_util.rpt` section 9; `rw_vivado.log.gz` lines 57-59 |

No BRAM and no DSP in any build. RAM64M8 costs 8 LUTs per 7 slices (56 bits per LUT at full groups); with cross-neuron packing the memory LUT count is within 8% of that bound for every model (`poly_w6`: 112 memory LUTs for 90 slices, fill 92%; `dwn_md1`: 584 for 500 slices). Cross-neuron groups cannot span layers here (a layer's read addresses come from different registers, which would be legal but was not done); only the last group of each layer is partly empty.

## 4. D3 and D4 results (`results/summary.csv`)

R2 reference numbers come from `r2/rq1/results_pr/summary.csv` (columns `template_lut`, `trained_lut`, `wns_template_patched`); for `L` the template is the R2 template flow run on `L` (`results/Ltmpl_ref/`, 48,484 LUT of which 45,632 table LUT6, WNS +0.188 ns). Models A = R2 trained tables (`L`: random contents seed 101), B = `ir.random_like(A, 7)` (`L`: seed 102). WNS from `report_timing_summary` of the routed design.

| model | impl | LUT | as logic | as memory | FF | F7 | F8 | SLICEM (CLBM) | WNS ns | place s | route s | R2 template LUT | x template | x trained | R2 template WNS ns |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| poly_w6 | LUTRAM RAM64M8 (primary) | 120 | 8 | 112 | 141 | 0 | 0 | 23 | 1.853 | 77 | 18 | 90 | 1.333 | 1.333 | 2.512 |
| poly_w6 | LUTRAM inferred | 222 | 42 | 180 | 137 | 0 | 0 | 45 | 1.714 | 94 | 18 | 90 | 2.467 | 2.467 | 2.512 |
| poly_w6 | CFGLUT5 | 180 | 0 | 180 | 161 | 90 | 0 | 49 | 1.875 | 93 | 17 | 90 | 2.0 | 2.0 | 2.512 |
| poly_w8 | LUTRAM RAM64M8 (primary) | 679 | 79 | 600 | 181 | 256 | 128 | 125 | 0.975 | 80 | 30 | 512 | 1.326 | 1.361 | 2.078 |
| poly_w8 | LUTRAM inferred | 1115 | 91 | 1024 | 179 | 432 | 216 | 167 | 0.738 | 96 | 20 | 512 | 2.178 | 2.234 | 2.078 |
| poly_w8 | CFGLUT5 | 1088 | 64 | 1024 | 222 | 512 | 256 | 226 | 0.648 | 95 | 18 | 512 | 2.125 | 2.18 | 2.078 |
| poly_w10 | LUTRAM RAM64M8 (primary) | 3516 | 540 | 2976 | 341 | 1296 | 648 | 672 | 0.325 | 89 | 24 | 2754 | 1.277 | 1.431 | 1.449 |
| poly_w10 | LUTRAM inferred | 5780 | 596 | 5184 | 332 | 2312 | 1156 | 728 | 0.34 | 118 | 37 | 2754 | 2.099 | 2.352 | 1.449 |
| poly_w10 | CFGLUT5 | 5508 | 324 | 5184 | 614 | 2754 | 1296 | 1166 | 0.523 | 100 | 23 | 2754 | 2.0 | 2.242 | 1.449 |
| poly_w12 | LUTRAM RAM64M8 (primary) | 14494 | 1614 | 12880 | 1221 | 5984 | 2992 | 2608 | 0.182 | 118 | 56 | 11968 | 1.211 | 1.408 | 0.291 |
| poly_w12 | LUTRAM inferred | 24813 | 2285 | 22528 | 1540 | 10456 | 5228 | 3212 | 0.04 | 282 | 116 | 11968 | 2.073 | 2.41 | 0.291 |
| poly_w12 | CFGLUT5 | 24432 | 1904 | 22528 | 1407 | 11968 | 5632 | 4522 | 0.182 | 125 | 43 | 11968 | 2.041 | 2.373 | 0.291 |
| poly_w12b3 | LUTRAM RAM64M8 (primary) | 15002 | 1682 | 13320 | 1252 | 6188 | 3094 | 2624 | 0.069 | 128 | 64 | 12376 | 1.212 | 1.531 | 0.593 |
| poly_w12b3 | LUTRAM inferred | 24747 | 8363 | 16384 | 1575 | 1456 | 728 | 3867 | 0.206 | 193 | 82 | 12376 | 2.0 | 2.525 | 0.593 |
| poly_w12b3 | CFGLUT5 | 25218 | 1922 | 23296 | 1368 | 12376 | 5824 | 4476 | 0.161 | 139 | 44 | 12376 | 2.038 | 2.573 | 0.593 |
| dwn_md1 | LUTRAM RAM64M8 (primary) | 746 | 162 | 584 | 674 | 0 | 0 | 109 | 0.918 | 81 | 213 | 592 | 1.26 | 1.275 | 1.35 |
| dwn_md1 | LUTRAM inferred | 1437 | 437 | 1000 | 686 | 0 | 0 | 500 | 0.488 | 101 | 21 | 592 | 2.427 | 2.456 | 1.35 |
| dwn_md1 | CFGLUT5 | 1085 | 85 | 1000 | 1154 | 500 | 0 | 208 | 1.02 | 98 | 19 | 592 | 1.833 | 1.855 | 1.35 |
| L | LUTRAM RAM64M8 (primary) | 61690 | 9530 | 52160 | 3831 | 24242 | 12121 | 9561 | -0.268 | 620 | 540 | 48484 (Ltmpl_ref) | 1.272 | n/a | 0.188 |
| L | LUTRAM inferred | 93471 | 31775 | 61696 | 3710 | 5704 | 2852 | 15112 | -0.812 | 1916 | 551 | 48484 (Ltmpl_ref) | 1.928 | n/a | 0.188 |
| L | CFGLUT5 | 98720 | 7456 | 91264 | 4573 | 48484 | 22816 | 16030 | -0.009 | 539 | 269 | 48484 (Ltmpl_ref) | 2.036 | n/a | 0.188 |

CARRY8 and BRAM/DSP are 0 in every build (`summary.csv`). `L` inferred LUTRAM: 1,916 s place + 551 s route.

**D4 functional check** (post-route funcsim netlist `rw_funcsim.v`, xsim, testbench `tb.v` from `rtwlib.tb_text`; 15,000 vectors (10,000 for `L`), tables all zero at the start of each simulation so the 0-mismatch results cannot come from initial values; behavioural RTL checks `beh_sim.log` for the earlier builds agree):

| model | impl | A vs golden A | A-loaded vs golden B (control) | B vs golden B | B-loaded vs golden A (control) |
|---|---|---|---|---|---|
| poly_w6 | LUTRAM RAM64M8 (primary) | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| poly_w6 | LUTRAM inferred | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| poly_w6 | CFGLUT5 | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| poly_w8 | LUTRAM RAM64M8 (primary) | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| poly_w8 | LUTRAM inferred | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| poly_w8 | CFGLUT5 | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| poly_w10 | LUTRAM RAM64M8 (primary) | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| poly_w10 | LUTRAM inferred | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| poly_w10 | CFGLUT5 | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| poly_w12 | LUTRAM RAM64M8 (primary) | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| poly_w12 | LUTRAM inferred | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| poly_w12 | CFGLUT5 | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| poly_w12b3 | LUTRAM RAM64M8 (primary) | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| poly_w12b3 | LUTRAM inferred | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| poly_w12b3 | CFGLUT5 | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| dwn_md1 | LUTRAM RAM64M8 (primary) | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| dwn_md1 | LUTRAM inferred | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| dwn_md1 | CFGLUT5 | 0/15000 | 15000/15000 | 0/15000 | 15000/15000 |
| L | CFGLUT5 | 0/10000 | 10000/10000 | 0/10000 | 10000/10000 |

`L` CFGLUT5 funcsim took 3.0 h (`SIMTIME run_s 10950`), Not run: `L` inferred LUTRAM (load of 966,656 cycles, `results/L_lutram/stages.log`) and `L` cross-neuron RAM64M8 (load of 417,280 cycles, `results/L_lutram8/stages.log`); both cancelled as impractically long in xsim.

## 5. D5 capacity, update time, bytes per update

**Device totals** (`results/poly_w6_lutram/rw_util.rpt`, section 1): 871,680 CLB LUTs, of which 403,200 can be LUT as memory (SLICEM, 46.3%). Capacity extrapolates linearly the LUT per table bit measured on `L` (`capacity.py L`, `results/capacity_L.csv`; also `capacity.py poly_w10`), whole device, OOC reports, no routing or congestion limit, not the Vitis dynamic region, the mux logic assumed to scale linearly.

| kind | LUT per 1,000 table bits (L) | binding resource | largest table payload (Mbit) | in units of the L payload (2.92 Mbit) |
|---|---|---|---|---|
| template (LUT6 INIT) | 16.60 | CLB LUTs | 52.5 | 18.0 |
| LUTRAM RAM64M8 (cross-neuron) | 21.12 | LUT as memory | 22.6 | 7.7 |
| LUTRAM inferred | 32.01 | LUT as memory | 19.1 | 6.5 |
| CFGLUT5 (SRLC32E) | 33.80 | LUT as memory | 12.9 | 4.4 |

CFGLUT5 is bound by 403,200 SLICEM LUTs x 32 bits. RAM64M8 holds 7 x 64 bits in 8 LUTs, 56 bits per LUT at full groups (per-neuron packing gave 19.29 LUT per kbit and 22.1 Mbit).

**Update time** (cycles from the generators' `meta.json`; us at 300 MHz = 3.333 ns; the R2-size builds meet 3.333 ns, `L` does not, section 1):

| model | impl | update cycles | write bus bits | us at 300 MHz | payload bytes |
|---|---|---|---|---|---|
| poly_w6 | LUTRAM RAM64M8 (primary) | 896 | 21 | 2.99 | 720 |
| poly_w6 | LUTRAM inferred | 2560 |  | 8.53 | 720 |
| poly_w6 | CFGLUT5 | 256 |  | 0.85 | 720 |
| poly_w8 | LUTRAM RAM64M8 (primary) | 4800 | 21 | 16.0 | 4096 |
| poly_w8 | LUTRAM inferred | 15104 |  | 50.35 | 4096 |
| poly_w8 | CFGLUT5 | 1024 |  | 3.41 | 4096 |
| poly_w10 | LUTRAM RAM64M8 (primary) | 23808 | 23 | 79.36 | 20736 |
| poly_w10 | LUTRAM inferred | 77824 |  | 259.41 | 20736 |
| poly_w10 | CFGLUT5 | 4096 |  | 13.65 | 20736 |
| poly_w12 | LUTRAM RAM64M8 (primary) | 103040 | 25 | 343.47 | 90112 |
| poly_w12 | LUTRAM inferred | 339968 |  | 1133.23 | 90112 |
| poly_w12 | CFGLUT5 | 16384 |  | 54.61 | 90112 |
| poly_w12b3 | LUTRAM RAM64M8 (primary) | 106560 | 25 | 355.2 | 93184 |
| poly_w12b3 | LUTRAM inferred | 241664 |  | 805.55 | 93184 |
| poly_w12b3 | CFGLUT5 | 16384 |  | 54.61 | 93184 |
| dwn_md1 | LUTRAM RAM64M8 (primary) | 4672 | 21 | 15.57 | 4000 |
| dwn_md1 | LUTRAM inferred | 32000 |  | 106.67 | 4000 |
| dwn_md1 | CFGLUT5 | 64 |  | 0.21 | 4000 |
| L | LUTRAM RAM64M8 (primary) | 417280 | 27 | 1390.93 | 365056 |
| L | LUTRAM inferred | 966656 |  | 3222.19 | 365056 |
| L | CFGLUT5 | 16384 |  | 54.61 | 365056 |

**Bytes per update:** the payload is `table_bits / 8` (last column). What the host must put on the RAM64M8 write bus is larger: cycles x bus bits / 8 = 68,448 B (`poly_w10`), 322,000 B (`poly_w12`), 1,408,320 B (`L`), 12,264 B (`dwn_md1`), where the bus carries enable, group id, row and 7 data bits (7 data bits per 21 to 27 bus bits). For CFGLUT5 the host sends one bit per chain per cycle, `longest chain x 32 x chains / 8` bytes with zero padding on shorter chains. In the D6 card format the inferred LUTRAM sends one 16-byte stream beat per entry, 1,245,184 B for `poly_w10` (`wr_A.bin`), 60 times the payload; a packed format would reduce this and was not built. Parallel write ports multiply the inferred LUTRAM speed (`L` at P = 32: 32,768 cycles, generator only, not built).

## 6. D6 card kernel (built; card run PASS)

Model `poly_w10`, **inferred LUTRAM top** (the plan's baseline; built before the RAM64M8 variant existed). The RAM64M8 variant needs a wider write stream and was not used for D6. Write path choice: an AXI-stream, a second instance of the R1 HLS `mm2s` mover (`nk=mm2s:2:mm2s_1.mm2s_w`), rather than an AXI-lite register file: the movers and the R1 `v++` flags are reused unchanged, DMA does the bulk write, and no AXI-lite slave RTL has to be written and verified. Kernel `rtw_axis` (`hw/rtw_axis.v.in`) is `r1/hw/kan_axis.v` with `top` replaced and the extra stream `s_wr_axis` (tready always 1; beat: address bits 15:0, table select 31:16, entry data 47:32).

| step | result | file |
|---|---|---|
| behavioural simulation of `rtw_axis` + `top`, write stream with random gaps, inputs with gaps and output backpressure, 2,000 vectors | `mismatches_A=0 mismatches_B=0 control_B_vs_A=2000` | `results/d6/wrap_sim.log` |
| package `rtw.xo` (3 stream interfaces) | `PACK exit 0`, 5 bus interfaces | `results/d6/pack.log` |
| one `v++ -l` link (R1 flags, no `lock.tcl`: no template cells) | exit 0, 82:51 min on node01 (load average 15 at start), router WNS +0.054 ns | `results/d6/time_rtw.txt`, `results/d6/time_v_rtw.txt` |
| host compiled (`g++ -std=c++17 ... -lxrt_coreutil`) | exit 0 | `results/d6/host_build.log` |
| compute-unit names in the xclbin (IP_LAYOUT) | `mm2s:mm2s_1`, `mm2s:mm2s_w`, `s2mm:s2mm_1`, `rtw_axis:rtw_axis_1` (as used by `host_rtw.cpp`) | `xclbinutil --dump-section IP_LAYOUT:JSON` on `design.xclbin` |

Card folder `~/lutnn_r3/rtw/card/lutram_poly_w10/` (34 MB): `design.xclbin` (sha256 prefix 0dc067b9), `host_rtw`, `in.bin`, `wr_A.bin`, `wr_B.bin`, `expected_A.bin`, `expected_B.bin`, `submit.sh`, `expect.txt` (copies of the last two in `card_lutram_poly_w10/`). Host sequence: load xclbin; write A (timed: host sync and stream run separately); run 65,536 vectors; compare with `expected_A.bin`; write B; run; compare with `expected_B.bin`. Exit 0 only if both have 0 mismatches.

### 6.1 Card result (main session, 1 Nov 2026 20:44 IST)

The main session ran the folder through the gate (`fpga-submit --check` first; this subagent never ran it). Before submitting it edited `host_rtw.cpp` to add a 10 s timeout on every `run.wait` (lambda `waitT`) and rebuilt `host_rtw` on a Slurm node (sha256 prefix 4248738450052ad9); the xclbin is unchanged. **The kernel is the inferred-LUTRAM one (one entry per beat), not the RAM64M8 variant, and it was not rebuilt after the packing change.** Raw gate output: `results/card/fpga-results-20261101-204409-272e718fca8dd7594a9ffb839062a9f9/` (`meta/stdout.txt`, `meta/gate-log.txt`, `meta/exit_code` = 0, `meta/status` = completed, `out/metrics.txt`).

| quantity | value (`out/metrics.txt`) |
|---|---|
| stdout line | `RESULT: PASS load=3798.1 ms write_A=3.771 ms (sync 0.534) write_B=0.341 ms (sync 0.439) n=65536 mismatches_A=0 mismatches_B=0 control_AonB=65536 control_BonA=65536` |
| mismatches A / B (65,536 vectors) | 0 / 0 |
| controls (A-run output vs expected_B, B-run output vs expected_A) | 65,536 / 65,536 (the rewrite changed every output) |
| xclbin load | 3,798.09 ms |
| table write A: host sync, stream run | 0.534 ms, 3.771 ms (77,824 entries, 1,245,184 B) |
| table write B: host sync, stream run | 0.439 ms, 0.341 ms (77,824 entries) |
| inference run A, B (65,536 vectors) | 0.405 ms, 0.349 ms |

`write_A` includes first-run overhead (first `run` object of the second `mm2s` instance and first use of the buffer); `write_B` (0.341 ms stream, 0.439 ms host sync) is the warm number and the one to quote. The stream time is host wall clock from `start` to `wait` and so includes the host round trip. 0.341 ms / 77,824 entries = 4.4 ns per entry, against 3.33 ns per entry if the kernel accepts one beat per 300 MHz cycle (259 us, section 5): consistent with one entry per cycle plus about 80 us of overhead. The kernel clock on the card was not read from the xclbin. Not verified: anything about the RAM64M8 variant on hardware.


## 7. Deviations and limits

| # | Item | Reason / effect |
|---|---|---|
| 1 | `kan_openml` dropped | The KANELE core is VHDL with one `xpm` ROM per table and signed adder trees (`kanele.py`, `mk_kanele.py`), not an IR model with one bit-addressed table per neuron; the generators work from the IR. D6 therefore uses `poly_w10`, as the plan allows. |
| 2 | Models A and B | A = R2 trained tables, B = `random_like(A, 7)` (equals the R2 template contents). `L` has random A and B (seeds 101, 102), as no trained `L` exists yet. |
| 3 | CFGLUT5 maps to `SRLC32E` | Section 2. The simulated netlist contains `SRLC32E`, so the post-route check validates the chain at that level; the `CFGLUT5` unisim model (same shift direction) is exercised only by the behavioural runs. The retargeting is observed tool behaviour, not documented. |
| 4 | UG974 CFGLUT5 page lacks the shift order; UG574 page lacks CFGLUT5 | Section 2. |
| 5 | RAM64M8 writes rows of 7 slices | Section 2; 64 cycles per group, so update time grows with the number of groups (dense packing trades update time for area). The per-neuron packing (1.16 to 1.26 times the template at k >= 10; 4.0 at k = 6; 7.5 for `dwn_md1`; update 16 us `poly_w10`, 50 us `L`) was replaced; its results are kept in `results/old_perneuron/`. |
| 6 | Inferred LUTRAM and cross-neuron RAM64M8 on `L` have no D4 run | Impractical simulation length (966,656 and 417,280 write cycles per load); the same generators pass D4 on the six R2 models. |
| 7 | Single placement per design, one seed | WNS differences below about 0.1 to 0.3 ns are not significant (as in R2). |
| 8 | Capacity is a linear extrapolation of the `L` build | Section 5. |
| 9 | Extra flip-flops from the write path | `we_r`, `ws_r`, `wa_r`/`wr_r`, `wd_r`, `cdi_r`, `ce_r` registers are not in the R2 netlists. |
| 10 | Card kernel uses the inferred LUTRAM variant, not rebuilt with RAM64M8 | Section 6.1. |
| 11 | `L` at 300 MHz | No writable `L` meets 3.333 ns (section 1); no 200 MHz rerun was made. |

## 8. State at stop

| item | state |
|---|---|
| D1 generators, selftest | done |
| D3, D4: `poly_w6/8/10/12/12b3`, `dwn_md1`, three implementations | done |
| `L`: CFGLUT5 (D3 + D4 with two random content sets), RAM64M8 and inferred LUTRAM (D3 only), template reference | done; D4 for `L` RAM64M8 not rerun after the packing change |
| D5 | done (`capacity_L.csv`, `capacity_poly_w10.csv`) |
| D6 | built, linked, run on the card by the main session: PASS (section 6.1) |
| single-port inferred variant | generated, not built |
| `kan_openml` | dropped |

## 9. Claims ledger

| claim | evidence |
|---|---|
| Wiring of `L` equals Track E's | `results/check_arch.txt:1-3` (identical sha256 `c090c97a...`) |
| Generated write/load words rebuild the IR tables (inferred LUTRAM P = 1, 3, 7; RAM64M8 rows; CFGLUT5 chains incl. shorter chains) | `python3.12 selftest.py poly_w6 dwn_md1 L poly_w12` |
| CFGLUT5 shift model | `/home/Xilinx/2025.1/Vivado/data/verilog/src/unisims/CFGLUT5.v` (always block `data[31:0] <= {data[30:0], CDI}`); header of `gen_cfglut.py` |
| RAM64M8 port semantics (ADDRH = write address) | header of `gen_ram64m8.py` (UG974 page fetched 1 Nov 2026); `/home/Xilinx/2025.1/Vivado/data/verilog/src/unisims/RAM64M8.v` |
| RAM64M8 mapped as groups of 8 `RAMD64E` in one SLICE | `results/*_lutram8/rw_vivado.log.gz` line `RAMGROUPS`; `ram_groups` column of `results/summary.csv`; `grep -h RAMGROUPS results/*lutram8/rw_summary.txt` |
| Inferred LUTRAM is `RAMD64E` only, CFGLUT5 becomes `SRLC32E` | section 9 of `results/<model>_<impl>/rw_util.rpt`; `prims` column of `results/summary.csv`; `zcat results/poly_w6_cfglut/rw_vivado.log.gz \| sed -n 55,65p` |
| UG574 states SLICEM LUT = 64 x 1 RAM or 32-bit shift register and does not mention CFGLUT5 | UG574 page "CLB Overview", fetched 1 Nov 2026 (section 2) |
| Area, timing, build-time table | `python3.12 tables.py`; `results/summary.csv`; `results/<model>_<impl>/rw_util.rpt`, `rw_timing.rpt`, `rw_summary.txt` |
| R2 reference numbers | `r2/rq1/results_pr/summary.csv` |
| `L` template reference 48,484 LUT, WNS +0.188 | `results/Ltmpl_ref/tp_util.rpt` (CLB LUTs), `results/Ltmpl_ref/tp_summary.txt` |
| D4 results | `grep RESULT results/<model>_<impl>/funcsim.log`; columns `sim_A`, `sim_negctl_AonB`, `sim_B`, `sim_negctl_BonA` |
| Device totals | `results/poly_w6_lutram/rw_util.rpt` section 1 |
| Capacity | `python3.12 capacity.py L`; `results/capacity_L.csv` |
| Update cycles, bus width, bytes | `meta.json` in each model dir (cluster `~/lutnn_r3/rtw/models/`, local `~/rtw_work/models/`), columns `load_cycles`, `write_bus_bits`, `us_at_300MHz`, `bytes_payload` of `results/summary.csv` |
| D6 wrapper simulation, pack, link, host build | `results/d6/*` |
| Card folder content | `ssh fpga ls ~/lutnn_r3/rtw/card/lutram_poly_w10`; `card_lutram_poly_w10/{submit.sh,expect.txt}` |
| Card run PASS, 0/0 mismatches, controls 65536/65536 | `results/card/fpga-results-20261101-204409-*/meta/stdout.txt:1`, `out/metrics.txt` (`mismatches_A 0`, `mismatches_B 0`, `pass 1`), `meta/exit_code` (0) |
| write_B 0.341 ms stream / 0.439 ms sync, write_A 3.771 ms (first run), load 3798.09 ms | `results/card/fpga-results-20261101-204409-*/out/metrics.txt` (`write_B_stream_ms`, `write_B_sync_ms`, `write_A_stream_ms`, `xclbin_load_ms`) |
| Card kernel is the inferred-LUTRAM `poly_w10`; host rebuilt with 10 s timeouts by the main session | `host_rtw.cpp` (`waitT`); coordinator message of 1 Nov (sha256 prefix 4248738450052ad9); `card_lutram_poly_w10/` |
| Cross-neuron RAM64M8 packing: groups of 7 slices across neurons within a layer, fill 92% to 99.98% | `meta.json` `slice_fill`; `selftest.py`; `gen_ram64m8.py` header and `groups()` |
| Cross-neuron groups placed whole (8 `RAMD64E` in one SLICE) | `RAMGROUPS` lines (section 3) |
| Old per-neuron RAM64M8 results kept | `results/old_perneuron/`, `results/old_perneuron/summary_before_cross_neuron.csv` |
| `L` inferred LUTRAM funcsim not run | `results/L_lutram/stages.log` last line |
| No card, grader, token, gate, `fpga-submit` run | the only occurrences of the word in this directory are in this file and `card_lutram_poly_w10/submit.sh` (the command for the main session); no script here invokes it |
