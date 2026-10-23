# R0 Feasibility Study: updating LUT neural networks without re-synthesis, placement or routing

All experiments ran on the course RCE cluster (Vivado 2025.1, Slurm account `cs2401`). Target device **xcvu9p-flgb2104-2-i** (the device used by the KANELÉ/NeuraLUT papers) unless stated. Scripts, generated sources and raw logs are in `r0/` (`r0/lutnn` = code, `r0/results` = logs and tables). **No run on a physical FPGA was possible** (§8).

## 1. Questions

1. **Is it possible?** Can the truth-table contents of every LUT in an already placed-and-routed LUT neural network be replaced, with no re-synthesis, re-placement or re-routing, and produce exactly the network a fresh compile would give?
2. **How long does it take?** Update time vs. full recompile, per step, and how it scales with design size.

## 2. Method

**Template.** `tmpl.py` / `gen_kanele.py` take a KANELÉ firmware directory and replace every edge table (one `xpm_memory_sprom` ROM, 1-cycle read) with explicit `LUT6` cells (plus `MUXF7`/`MUXF8` for 7–8-bit addresses). Every table cell is `DONT_TOUCH`, named `t_<layer>_<in>_<out>_b<bit>_l<slice>`, and carries `LOCK_PINS {I0:A1 … I5:A6}` so the router cannot permute pins (logical INIT = physical INIT). Synthesis uses `-no_lc`. Adders, quantizers and registers are KANELÉ's unchanged RTL.

**Patch** (`patch_kan.tcl`, `patch_bit.tcl`): `open_checkpoint` on the routed design → `set_property INIT` on every table LUT → (optionally) `write_bitstream`.

**Checks:**
1. Read back every table LUT's INIT after patching (every entry of every table).
2. Placement (LOC/BEL of all cells), routing (ROUTE of all nets), utilization: identical before vs. after the patch.
3. Post-route netlist simulation (xsim, 20,000 random streaming input vectors) compared word-for-word with the **original KANELÉ RTL** (xpm ROMs) loaded with the same model: the golden reference.
4. Negative control: the patched netlist must differ from the golden output of the *old* model.
5. Bitstream: the bitstream from patching a routed template vs. the bitstream from a fresh compile of the same contents (byte comparison).

**Models.** KANELÉ's shipped pretrained **JSC-OpenML** (16→8→5, 83 tables, 781 table LUT6) and **JSC-CERNBox** (16→12→5, 184 tables, 5,416 table LUT6). Model A = trained model. Model B = same architecture, new tables: *Brand* (random contents, the hardest case), *Bpert* (≈10% of entries moved by ±1..3, mimics a small fine-tune), *Brand2* (second random model).
**Scaling networks.** Synthetic KAN-like networks (random 8-bit-address tables, pipelined, pseudo-random connectivity): small (64 tables, 2,048 LUT6), medium (768 tables, 24,576 LUT6), large (3,072 tables, 98,304 LUT6).

## 3. Feasibility results

### 3.1 Smoke test (two tables, 6- and 8-bit address)
Template built and routed once, then patched A→B, where B contains an **all-zero table** (normal synthesis deletes such a table entirely). After the patch: 0 unrouted nets, placement/routing/utilization identical, **exhaustive** post-route simulation (every address) 0 mismatches; negative control 470 mismatches; a traditional recompile of B also passes. The patch itself took 8 ms.

### 3.2 Real models: correctness (dense-placeholder template, see §4)

| | OpenML (781 LUT6) | CERNBox (5,416 LUT6) |
|---|---|---|
| Patch targets | real model A, Bpert | real model A, Bpert |
| INIT read-back | 781/781 correct | 5,416/5,416 correct |
| `LOCK_PINS` intact after patch | 781/781 | 5,416/5,416 |
| Routes, LOC/BEL, utilization before vs. after | identical | identical |
| Post-route netlist vs. original-RTL golden | identical, 20,040 words (both targets) | identical, 20,040 words (both targets) |
| Fresh traditional compile vs. golden (same model) | identical | identical |
| Negative control (old-model output must differ) | differs: 19,957 and 18,660 of 20,040 words (first run) | not run |

The template with the trained tables also reproduces KANELÉ's RTL exactly (20,040 words, OpenML).

### 3.3 Bitstream equivalence
Patching a routed template and writing the bitstream gives a bitstream **byte-for-byte identical** to the bitstream of a fresh compile of the same contents:

| Design (all xcvu9p, full-chip wrapper) | patched == fresh compile |
|---|---|
| small synthetic (2,048 LUT6) | identical |
| OpenML real network (781 LUT6), dense base → Brand2 | identical |
| medium synthetic (24,576 LUT6) | identical |
| large synthetic (98,304 LUT6) | identical |

(An earlier OpenML run built the template from the trained model A and compared with a fresh compile built from random contents; those differed by 31,699 bytes. Cause: different contents lead Vivado to a different placement, since timing depends on contents (§4). The controlled run with a dense base fixed this: same placement, identical bitstream.)

**How localized is an update** (bits that change between the two bitstreams; frame = 93 words on UltraScale+; estimated from byte diffs):

| Design | table LUT6 | changed bytes | changed bits | frames touched | share of ~215k frames |
|---|---|---|---|---|---|
| small synthetic | 2,048 | 18,074 | 71,804 | ≈301 | 0.14% |
| OpenML | 781 | 7,686 | 30,456 | ≈253 | 0.12% |
| medium synthetic | 24,576 | 206,135 | 827,432 | ≈1,729 | 0.80% |
| large synthetic | 98,304 | 819,876 | 3,291,184 | ≈6,121 | 2.84% |

## 4. Finding: the template must be built with dense contents

With the template built from the trained OpenML tables (model A), slack was +0.012 ns before and **−0.299 ns after patching**. A control (reopening the unpatched checkpoint: +0.012 ns) showed it is the contents: with A's contents some LUT inputs are logically irrelevant (e.g. INIT `FFFFFFFFFFFFFF00` ignores I0–I2) and Vivado's timing analysis ignores paths through irrelevant inputs. Random contents make all inputs relevant, so those paths become real.

**Fix: build the template with dense placeholder contents (random tables).** Then timing is content-invariant:

| Model | slack before patch | slack after patch (A / Bpert) | fresh traditional compile, same flow |
|---|---|---|---|
| OpenML (1.0 ns target) | −0.012 ns | −0.012 / −0.012 ns | 0.000 ns |
| CERNBox (1.0 ns target) | −0.069 ns | −0.069 / −0.069 ns | −0.164 ns |

So the template reaches ≈988 MHz (OpenML) and ≈936 MHz (CERNBox), the same range as a normal compile (KANELÉ paper: 987 and 870 MHz). A dense template is also the safe worst case: any real model has a subset of its timing arcs.

## 5. Timing results

Single runs, OOC or full-chip as stated; **node-to-node variation up to ≈50%**, so small differences are not significant.

### 5.1 Update path vs. recompile (full-chip with bitstream, xcvu9p)

| Design (table LUT6) | Template full build + bitstream | Fresh template(B) | **Traditional recompile + bitstream** | **Patch path total** | open checkpoint | set INIT | write bitstream | speed-up vs. traditional |
|---|---|---|---|---|---|---|---|---|
| small synthetic (2,048) | 214 s | 213 s | 224 s | **78.6 s** | 20.1 s | 0.4 s | 58.1 s | 2.9× |
| OpenML (781) | 262 s | 262 s | 285 s | **90.8 s** | 23.1 s | 0.2 s | 67.4 s | 3.1× |
| medium synthetic (24,576) | 365 s | 366 s | 699 s | **92.8 s** | 25.2 s | 4.8 s | 62.7 s | 7.5× |
| large synthetic (98,304) | 1,908 s | 1,851 s | 1,639 s | **191.7 s** | 57.7 s | 28.0 s | 105.7 s | 8.5× |

(Earlier OpenML run with the sparse template: patch path 97.6 s vs. traditional 314 s, 3.2×.) The patch path is dominated by two near-fixed costs: loading the device/checkpoint (20–58 s) and writing the 80 MB bitstream (58–106 s). The INIT-setting step itself grows linearly but stays small (0.2 s → 28 s). Traditional recompile time grows with design size, and its synthesis alone is 413 s for the medium and 854 s for the large network.

### 5.2 Without bitstream (out-of-context, 1.0 ns, OpenML / CERNBox)

| Flow | OpenML | CERNBox |
|---|---|---|
| Dense template full build (synth+opt+place+route+phys_opt) | 342 s | 364 s |
| Traditional recompile (KANELÉ flow) | 191 s | 465 s |
| Patch: open checkpoint | 25 s | 24 s |
| Patch: index + set INIT | 0.2 s | 1.4–1.8 s |
| Patch: route/timing check, write checkpoint | 0.8 s | 1.8 s |
| Table → INIT conversion (Python) | 7 ms | 47 ms |

The template needs the full flow **once**; every later update takes only the patch path. For small models the traditional recompile is already only a few minutes, so the benefit is modest (≈3×); it grows with design size (≈8× at 98k LUTs). The paper-reported multi-hour flows (e.g. 2.5 h place-and-route for a PolyLUT MNIST model) correspond to designs far larger than ours, where the gap would be correspondingly larger; we did not test that scale.

### 5.3 Partial (difference-based) bitstream
Vivado can write only the configuration frames that differ from a reference bitstream (`write_bitstream -reference_bitfile`). Measured on the OpenML network (dense template → Brand2, patched in the routed design):

| | size | time |
|---|---|---|
| Full bitstream | 80,159,268 bytes (80 MB) | 57.9 s |
| **Difference-based partial bitstream** | **105,240 bytes (.bit) / 105,080 bytes (.bin) ≈ 103 KB** | 41.9 s (after 21.1 s to open and patch) |

The size matches the touched-frame count (§3.3: ≈253 frames × 372 B ≈ 94 KB plus overhead): the update is 0.13% of the full bitstream. At the ICAP rate for this SSI device (125 MHz × 32 bit = 500 MB/s, UG909) loading it would take ≈ 0.2 ms; scaling with touched frames, ≈ 1.3 ms for the medium and ≈ 4.6 ms for the large network (estimates, not measurements). **Loading a partial bitstream was not tested** (no card access), and whether the Alveo shell allows such partial loads is unknown; the claim is limited to Vivado producing the small file.

## 6. Cost of updatability (area and speed)

**Width sweep** (single table, n = 8 data bits, post-synthesis LUT6 count, normal synthesis vs. template):

| k (address bits) | random: plain / template | smooth (tanh): plain / template |
|---|---|---|
| 4–5 | 4 / 8 (template 2×: one LUT6 per output bit where synthesis packs two outputs per LUT) | same |
| 6 | 8 / 8 | 7 / 8 (1.14×) |
| 8 | 40 / 32 | 24 / 32 (1.33×) |
| 10 | 144 / 136 | 77 / 136 (1.77×) |
| 12 | 584 / 544 | 191 / 544 (2.85×) |

Template cost doubles with every address bit (it must store every entry); synthesis cost does not for compressible (smooth) contents. For random (incompressible) contents the template matches or beats synthesis.

**Real KANELÉ tables** (10 per width, template/plain LUT ratio): OpenML L0 (k=6) 1.13× (per table 1.00–1.40), OpenML L1 (k=7) 1.06× (1.00–1.20), CERNBox L0 (k=8) 1.33× (1.07–2.00).

**Whole models with random contents:** OpenML template 1,299–1,314 CLB LUTs vs. 1,301 traditional (≈ equal), same registers and F7 muxes; CERNBox template 6,767 LUTs + 2,708 F7 + 1,354 F8 vs. 8,097 LUTs traditional (template 16% smaller in LUTs).
**Fmax:** §4 (0–1.2% below the traditional compile on OpenML; better on CERNBox).

## 7. RapidWright / bitstream-level patching

Goal: patch LUT contents directly in the bitstream (seconds instead of ≈80–190 s).
- RapidWright 2026.1.1 loads our routed checkpoint (1.8 s; the first load took 50 s because it asked Vivado to export a readable netlist) and bitstream (1.5 s), bundles the xcvu9p device database, and exposes frame-level read/write, CRC rewriting and `ConfigArray.updateUserStateBits(cell)`.
- Test: set `INIT` on all 781 table LUT cells (all changed), call `updateUserStateBits` on each (83 ms), write the bitstream (2.3 s). **The result is identical to RapidWright's own unmodified round trip (0 differing bytes)**, while Vivado's patch changes 7,699 bytes (≈254 frames). So `updateUserStateBits` does not write LUT-as-logic contents. This is a gap in RapidWright's API, not the cluster.
- RapidWright's round trip also re-encodes the file (910k differing bytes vs. Vivado's file), so byte comparison against Vivado output needs care.
- Consequence: a bitstream-level LUT patcher needs the LUT-INIT→configuration-bit mapping, which neither RapidWright's API nor this study provides. Vivado remains the only demonstrated path.

## 8. What was not done

- **No run on a physical FPGA.** The U50 host (node08) is drained in Slurm and SSH to it is refused; the card is only reachable through the course grader, which runs a fixed `gemm` host program and cannot run other kernels. Correctness evidence is therefore simulation plus bitstream equality with a fresh compile.
- **Loading anything onto the card** (full or partial bitstream), and runtime-writable LUTs (LUTRAM/CFGLUT5): not tested. Only the *generation* of the partial bitstream was measured. (The LUTRAM area/speed stretch benchmark was not run.)
- **U50 flow:** the Vitis/`.xclbin` packaging path was not tested; a bare xcu50 bitstream fails an HBM card-safety rule (DRC PPURQ-1) unless the CATTRIP pin is driven, so bitstream timing was done on xcvu9p.
- **Real fine-tuning** (GPU) and measured table-generation time: not done (no PyTorch environment locally, little disk). Table→INIT conversion of an existing model takes 7–47 ms; HGQ-LUT reports ≈100 ms to convert a 32×32 layer.
- **KANELÉ baselines (traditional compile of the trained models)** and the model-level overhead comparison with real contents: deferred by decision. Our model-level comparisons use random contents (worst case for compression).
- Timings are single runs (≈50% node variance). Simulation is functional (zero-delay netlist), not timing simulation.
- Tested networks are far smaller than the multi-hour-compile designs of the literature; the scaling trend is extrapolated.

## 9. Conclusion

**The idea is feasible at the design-flow level.** A LUT neural network built once as a content-independent template (explicit LUT6/MUXF cells, locked pins, dense placeholder contents) can have all its truth tables replaced in the routed design with no re-synthesis, re-placement or re-routing, and the result is exact:
- all table contents read back correctly (781/781 and 5,416/5,416 cells);
- placement, routing and utilization are unchanged;
- the post-route netlist matches the original KANELÉ RTL on 20,040 output words for every tested target model (real model A, a perturbed model, random models);
- the patched bitstream is byte-for-byte identical to a fresh compile, on a real network and on synthetic networks up to 98,304 table LUTs.

**It is faster, and the advantage grows with size.** The update path takes 79–192 s (loading the checkpoint plus writing the bitstream; setting the contents takes 0.2–28 s) against 224–1,639 s for a traditional recompile: 2.9× on the smallest design, 7.5× at 24.6k and 8.5× at 98k table LUTs. The template needs one full build, after which every update skips synthesis, placement and routing.

**What it costs depends on table width and on compressibility.** For narrow tables (≤ 8 address bits, which is what KANELÉ/HGQ-LUT-style networks use) and for random contents the area cost is small or zero (real KANELÉ tables: 1.06–1.33×; whole-model random contents: ≈ equal or smaller). For wide, smooth tables the template loses the compression that synthesis finds: up to 2.85× at 12 address bits. Timing is content-invariant once the template is built dense, and reaches about the same Fmax as a normal compile.

**Conditions and limits that shape the project:**
1. The template must be built with dense placeholder contents; building it from the trained tables gives a design that looks fast but fails timing when other contents are loaded (−0.299 ns vs. +0.012 ns on OpenML).
2. Connectivity, pruning masks and everything outside the tables must stay fixed between updates.
3. The demonstrated update path is Vivado's: ≈80–190 s to a full bitstream (dominated by fixed bitstream costs), or a ≈103 KB difference-based partial bitstream for OpenML (loadable in ≈ 0.2 ms by estimate, not tested). Direct bitstream patching with RapidWright does not work for LUT contents (verified). Own bit-mapping and runtime-writable LUTs remain open.
4. Nothing has run on a physical FPGA; hardware validation and the Vitis/U50 packaging path are the main remaining risks.

**Implications for the research questions.** RQ0 (feasibility) is answered yes for the Vivado flow. RQ1: overhead is small for narrow tables and grows exponentially with width for compressible contents, so architectures with narrow tables (KANELÉ/HGQ-LUT style) are naturally updatable while wide-table ones (LogicNets/PolyLUT/NeuraLUT) pay the full exponential cost. RQ2 (template-aware training) should focus on how much compressibility to give up vs. table width; the dense-template requirement shows contents affect timing, not only area. RQ3 (does fast updating help on drifting data) is untested in R0.
