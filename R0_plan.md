# R0 (updated 13 Oct 2026): Feasibility study and first benchmarks

**Questions R0 answers**

1. **Is it possible?** Can a LUT neural network be updated by rewriting only LUT contents in an already placed-and-routed design, with outputs identical to a fresh compile, and with no re-synthesis, re-placement or re-routing?
2. **How long does it take?** Update time compared with a full recompile, broken down by step.

**Ground rules after the access check**

- **No U50 card access.** The grader on node08 runs only `gemm_host` with the GEMM contract. Our own kernels can't run there, node08 is drained in Slurm, and SSH is refused.
- **What already works on the cluster:**
  - csim, csynth and cosim, and `hw_emu` with our own XRT host program (smoke test passed for N=1000).
  - `hw` bitstream builds, confirmed by the user. Not rebuilt here.
- **Verification is done without the card:**
  - post-route netlist simulation (exhaustive where possible);
  - Vivado route and timing reports;
  - byte-level bitstream equivalence.
- **Requested separately from the instructor:** access to the card, for later hardware demos.

---

## Steps

### Step 1: smoke test, "is it possible?" (go/no-go)
1. Build a tiny design with one 6-input and one 8-input table, as a **content-independent template**:
   - explicit LUT6 cells (plus MUXF7/F8 for the 8-input table);
   - `DONT_TOUCH` so nothing gets optimised away;
   - `LOCK_PINS` so the router can't swap pins;
   - no LUT combining;
   - fixed cell names.
2. Synthesise, place and route it once (xcvu9p, out of context).
3. **Patch** new random contents into the routed checkpoint with `set_property INIT`.
4. **Check:**
   - Vivado reports 0 unrouted nets and identical placement, timing and utilization;
   - the patched post-route netlist matches the reference on **every possible input** (exhaustive).
5. **Time** patching vs. a full rebuild.

**Fallback:** if Vivado won't patch a routed design, patch the checkpoint with RapidWright instead.

### Step 2: KANELÉ baselines (deferred)
Not part of feasibility. Building KANELÉ's models unchanged is only needed for the overhead comparison (a cost question), so it moves to the next phase. KANELÉ's RTL is still used in Steps 3–4 as the **correctness reference** (simulated, not built).

### Step 3: template version of the real models
- A small Python generator rewrites each KANELÉ ROM table as template LUT cells. Adders and quantizers stay unchanged.
- Build it and check it's bit-exact with KANELÉ's own RTL.
- Record the template's own area and Fmax for later comparison.

### Step 4: patch model A → model B and verify (the main feasibility result)
- **Model B,** with the same architecture:
  - **random** tables (hardest case);
  - **slightly perturbed** tables (mimics a fine-tune).
- Patch the routed template from A to B.
- **Check:** **0 mismatches** between the patched netlist and KANELÉ RTL running B, on **≥10k inputs** plus the shipped test vectors. Unchanged routing, timing and area.

### Step 5: bitstream path, "how long does it take?"
- **5a, Vivado:**
  - full design with a small I/O wrapper on xcvu9p;
  - time a full recompile vs. open checkpoint → patch → `write_bitstream`.
- **5b, RapidWright:**
  - patch LUT contents directly in the bitstream;
  - time it;
  - **compare it byte-for-byte with Vivado's bitstream** from 5a. Identical means bit-level patching is proven without hardware.
- **5c (optional):** the same patch inside the U50 Vitis flow (routed DCP from `v++ -l`, then `xclbinutil` to swap the bitstream), so a ready `.xclbin` exists for when card access comes.

### Step 6: first benchmarks (batch jobs alongside Steps 3–5)
- **B1, table-width sweep (tests the "wider tables cost exponentially more" argument):**
  - one table, 4–12 input bits;
  - random, smooth and KANELÉ-like contents;
  - normal synthesis vs. template LUT count.
- **B2, model-level overhead (deferred with Step 2).**
- **B3, update-time table:** full recompile vs. Vivado patch vs. RapidWright patch, plus fine-tune time and table-generation time from a real fine-tuned model B (KANELÉ checkpoint fine-tuned on the laptop RTX 3070 Ti with the pruning mask frozen).
- **B4 (stretch):** a LUTRAM (runtime-writable) variant, recording area and Fmax.

---

## Deliverables
1. **Feasibility verdict** with evidence: exhaustive and ≥10k-vector bit-exact checks, no re-routing, identical timing.
2. **Update-time table:** recompile vs. patch paths, per step.
3. **Width-sweep curve** (the model-level overhead table is deferred).
4. **Reusable scripts:** template generator, patcher, verification harness, timing logger.

## Needs hardware (not part of R0)
- Measured bitstream load time on the U50.
- Partial-reconfiguration and LUTRAM runtime-update latency.
- An end-to-end on-card demo.

## Risks
| Risk | Fallback |
|---|---|
| Vivado won't patch the routed design | RapidWright on the checkpoint |
| `LOCK_PINS` / `DONT_TOUCH` cost Fmax | Measure with and without; part of the overhead result |
| Full xcvu9p bitstream exceeds the job limits | Use a smaller part (xczu7ev) for 5a/5b |
| RapidWright can't write LUT contents in UltraScale+ bitstreams | Report it; try the prjuray bit database |
| Disk quota (20 GB, 7.1 GB used) | Keep only routed checkpoints, reports and timings |
