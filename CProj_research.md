# CProj Research Context: Fast-Updatable LUT Neural Networks for Low-Latency Inference on Drifting Data

This file is a self-contained handoff. It collects everything gathered so far: the course task, the proposal, the literature research (with verified facts and numbers), the core technical reasoning, the datasets, open questions, and the state of the presentation slides. A new chat should be able to continue from here with no other context.

---

## 0. Project status and user preferences

- **Team:** G Sai Abhishek, Harshil Singh. **Course:** FPGA (course project).
- **Current task:** a **6-minute presentation** pitching the project idea. The instructor wants:
  - **Problem:** what problem, why it's interesting, and what challenges or risks are expected.
  - **Reference papers:** which papers, and which of their ideas are relevant.
  - **Possible end objective:** tentative is fine.
  - **Open questions, and what we plan to explore next.** The discussion is meant to refine scope.
- **Files in `/home/abhishekg/Documents/FPGA_Proj/`:**
  - `FPGA Course Project.pdf`: the original written proposal (summarised in §1).
  - `slides/slides.tex`, `slides/slides.pdf`: the Beamer deck (14 pages). Built with `xelatex slides.tex` from inside `slides/`, using TinyTeX with the Metropolis theme, Fira fonts, TikZ, tcolorbox and fontawesome5. pgfplots is not installed, so charts are drawn in plain TikZ.
  - `CProj_research.md`: this file.
- **Preferences the user stated:**
  - Slides must have **no numbers, measurements or results**. It is an *open idea discussion*.
  - **No pilots or experiment plans in the slides.** They "won't be running any pilots, and even if we do, we won't put it in the slides."
  - Explanations should be in **simple terms without losing technical depth**, as prose writeups rather than slide outlines.
  - No AI co-author trailer on git commits (global preference). The project is not a git repo.

---

## 1. The original proposal

**Title:** Fast-Updatable LUT Neural Networks for Low-Latency Inference on Drifting Data.

- **Motivation:**
  - LUT-based neural networks precompute each neuron's whole input→output function and store it in FPGA lookup tables, which gives inference in tens of nanoseconds at small area.
  - The catch is that the model is baked into the netlist, so every retrain needs full synthesis, placement and routing.
  - That is a real limitation when data drifts and models need frequent updates.
  - The main demonstration is **limit-order-book (LOB) price prediction**.
- **Proposed approach:**
  1. **Fixed template:** implement the network once with a content-independent LUT decomposition, so any future truth table fits the same placed-and-routed circuit.
  2. **Fast update flow:** fine-tune on a GPU, regenerate the truth tables, write them into the routed design (Vivado ECO or RapidWright), and regenerate the bitstream, with no re-synthesis, re-placement or re-routing.
  3. **Template-aware training:** constrain training so the learned functions fit a smaller template, recovering the area overhead.
  4. **Application pipeline:** an HLS streaming feature engine computing LOB features such as order-flow imbalance incrementally from order-book updates, feeding the LUT network.
  - Training stays on the GPU. What gets faster is deployment (hours down to seconds or minutes), so fine-tuning time is measured explicitly.
- **Research questions:**
  - **RQ1:** the area, frequency and latency overhead of updatability across LogicNets, PolyLUT, NeuraLUT and KANELÉ.
  - **RQ2:** how much template-aware training recovers, and at what accuracy cost.
  - **RQ3:** on drifting data, does frequent intraday fine-tuning help enough to justify fast deployment?
- **Baselines:**
  - Full Vivado re-implementation: deployment time vs. template area.
  - LUTRAM-based tables: area, Fmax and latency vs. runtime-writable tables.
  - hls4ml MLP: latency and resources at matched accuracy.
  - Frozen model: accuracy loss on later windows.
  - DeepLOB in software: the accuracy gap to a full deep model.
- **Datasets:** Binance L2 (main drift data), FI-2010, LOBSTER sample, UNSW-NB15, jet substructure tagging. Details in §7.
- **Drift experiment:** chronological split of the Binance data; frozen vs. daily vs. hourly fine-tuning on held-out future windows. FI-2010 uses its standard day-based anchored splits.
- **Metrics:** deployment time, fine-tuning time, LUT/FF usage, Fmax, end-to-end latency (ns), and accuracy and macro-F1 over time.
- **Contributions claimed:**
  - The first characterisation of what updatability costs in LUT neural networks.
  - Template-aware training.
  - A deployment flow without re-synthesis or re-routing.
  - The first LUT-network order-book pipeline evaluated under real drift.
- **Risks listed:** large template overhead; LUT rewriting may not work smoothly on the device; frequent retraining may not help; data limitations.

---

## 2. The concept, explained from scratch

### 2.1 FPGAs

- **Three ways to compute:**
  - A **CPU** runs instructions one after another. It is flexible, but every step has overhead.
  - An **ASIC** is the computation turned into fixed wires. It is extremely fast but fixed at manufacture.
  - An **FPGA** is a chip of many tiny programmable logic blocks plus a programmable wiring network. A configuration file (the **bitstream**) makes it *become* a custom circuit, and a new bitstream can be loaded later.
- **The basic block is the LUT (lookup table).** On AMD UltraScale+ it has 6 inputs: 2⁶ = 64 combinations, so a 64-bit memory holds the truth table. One LUT can compute *any* function of 6 bits; the stored bits (part of the bitstream) decide which.
- **The compile flow (Vivado):**
  1. Synthesis: turn the design into a LUT network, simplifying the logic along the way.
  2. Placement: assign logical LUTs to physical LUTs.
  3. Routing: connect the wires while meeting timing.
  4. Bitstream generation.
  - Placement and routing are hard optimisation problems, so large designs take **hours**.

### 2.2 LUT neural networks

- **The normal FPGA approach:** a neuron computes a weighted sum and a nonlinearity, built from multiplier/adder circuits (DSP blocks) with weights in memory. Each layer costs several cycles of arithmetic.
- **The LUT-network trick:**
  - Restrict each neuron to fan-in F and bitwidth β. It then sees only 2^(F·β) possible inputs; for example F = 6 and β = 2 give 4096.
  - Enumerate every input, record the output, and store the result as a truth table, called a **logical LUT (L-LUT)**.
  - The tools map each L-LUT onto **physical LUTs (P-LUTs)**.
- **What that buys:** inference is a cascade of lookups (one per layer) with no multipliers, DSPs or BRAM. That gives nanosecond latency and small area.
- **Anything can go inside the table:** a polynomial (PolyLUT), a hidden MLP (NeuraLUT), or a spline per edge (KANELÉ).
- **The subtlety:** an L-LUT with more than 6 input bits needs several P-LUTs, and how many depends on the **contents**. Synthesis simplifies smooth, structured trained functions, so the circuit's *shape* depends on the trained values:
  - the number of P-LUTs;
  - which input pins are wired, since an input the function ignores is left unwired;
  - the timing paths.

### 2.3 The problem

Every retrain changes the tables, which changes the circuit shape, which forces synthesis, placement and routing again. That takes hours. It is fine for a model that never changes, but in drifting settings (markets, network attacks, sensors and detectors) models need frequent updates, so LUT networks end up effectively frozen.

### 2.4 The idea

Fine-tuning with the same architecture keeps connectivity fixed and changes only the table contents. So:

- Build a **template** once. Each table gets a LUT block large enough for **any** contents, with every input wired. Place and route it once.
- On each update, overwrite **only the LUT contents**.
- Analogy: a standard shelf with slots big enough for any book, instead of a custom-built shelf rebuilt for every new book.

### 2.5 The catch, and the key insight: table width decides the cost

A template that must hold *any* contents cannot use synthesis's simplification. It has to store every entry.

- **Counting argument:** a k-input, n-output table stores n·2^k bits, and a LUT6 holds 64 bits, so any arbitrary-content implementation needs **at least n·2^(k−6) LUT6s**. No layout trick avoids this, because it is the storage the table needs.
- **Template cost by table width (estimates; one UltraScale+ CLB = 8 LUT6 plus F7/F8/F9 muxes = any 9-input function):**

  | Table width k | LUT6 per output bit | Implication |
  |---|---|---|
  | ≤ 6 | 1 | Same as synthesis; overhead ≈ 0 |
  | 8 | 4 | Small |
  | 9 | 8 | One full CLB |
  | 12 | ~66 (64 storage + 2 for the final mux) | Large; synthesis is often much better on smooth functions |
  | 14 | ~260 | Prohibitive |

- **Central hypothesis:**
  - **Narrow-table architectures are naturally updatable at near-zero cost.** These are KANELÉ and HGQ-LUT (1-D table per edge plus adders) and DWN, DiffLUT-Net and FPGN (each neuron is exactly one LUT6).
  - **Wide-table architectures pay heavily.** These are LogicNets, PolyLUT and NeuraLUT, with 12–14-bit tables.
- **ReducedLUT** (Cassidy et al.) shows that LUT-network tables contain many don't-care entries (inputs never seen in data) that synthesis can exploit. A template gives that up.

### 2.6 Things that must stay frozen (template engineering)

- **Connectivity and pruning masks:**
  - SparseLUT learns connectivity and DWN learns its input mapping, so fine-tuning must freeze them.
  - A pruned edge is fine if it stays in the netlist as an all-zero table.
- **Everything outside the tables:** adder-tree widths, input quantizer thresholds (KANELÉ folds batch-norm into its input quantizer) and output saturation. These stay frozen or become register-programmable.
- **Vivado must not optimise the template away:**
  - Use `DONT_TOUCH`, and prevent LUT combining (LUT6_2 packing via LUTNM/HLUTNM properties).
  - Prevent constant propagation through all-zero tables.
  - Implement with **dense placeholder tables** so every pin gets routed.
- **Pin swapping:** Vivado may swap LUT pins during routing, so the logical→physical INIT mapping must be checked with bit-exact post-route simulation.
- **LUTRAM vs. static template:** LUTRAM stores 64 bits per LUT, the same as a static LUT, so for the same table the LUT count is similar. The real differences are:
  - write-port logic;
  - placement restricted to SLICEM LUTs (about 50% of LUTs on VU9P: ~591k of ~1.18M);
  - Fmax.

### 2.7 Ways to deliver an update (the update-latency spectrum)

| Tier | Mechanism | Update time (estimate) | Cost / caveat |
|---|---|---|---|
| 0 | Full re-synthesis, placement and routing (today's practice) | Hours | Fully optimised |
| 1 | Open the routed DCP in Vivado, `set_property INIT` on the table LUTs, `write_bitstream` | Minutes (DCP load and bitstream writing) | Template overhead. ECO flow is documented (UG904/UG986), but the pure-INIT case needs a test. |
| 2 | Patch bits directly in the bitstream: RapidWright `Bitstream`/`ConfigArray` APIs, or the prjxray/prjuray bit databases with fpga-assembler (FASM) | Seconds | **LUT INIT support is unverified.** RapidWright's public example (GitHub discussion #452) changes a *flip-flop* INIT via `configArray.updateUserStateBits(cell)` and needs the original routed DCP. Direct frame edits need the ECC/CRC fixed. |
| 3 | Partial reconfiguration of the affected frames via ICAP while the rest of the chip runs | ~0.1–1 ms for a ~5k-LUT network (estimate) | Needs an ICAP controller. UltraScale+ frames are 93 words of 32 bits (UG570); ICAP/MCAP max 200 MHz × 32 bit = 6.4 Gb/s (UG909; 125 MHz / 4.0 Gb/s on SSI devices). Ghent found reconfiguration time to be the main DCS bottleneck. |
| 4 | Runtime-writable LUTs: LUTRAM, the **CFGLUT5** primitive, or BRAM | Microseconds | CFGLUT5 is a 5-input "dynamically reconfigurable LUT" that loads a new 32-bit INIT serially (32 clocks; CDO→CDI chaining; outputs invalid during the load). It is SLICEM only, not inferred by Vivado (must be instantiated), and may have worse timing. BRAM is limited in count and has a lower clock. |

This turns RQ1 into a **Pareto curve of update latency vs. area, Fmax and latency, per architecture family**, a stronger result than one overhead number. The proposal mentioned only LUTRAM; **CFGLUT5 should be added as a baseline**.

---

## 3. LUT neural network literature (verified)

| Work | Venue | Table shape | Key facts |
|---|---|---|---|
| **LogicNets** (Umuroglu, Akhauri, Fraser, Blott) | FPL 2020 | F·β bits, often 12+ | The original: neuron = truth table. JSC: 72.0%, 37,931 LUT, 427 MHz, 13 ns. |
| **PolyLUT** (Andronic, Constantinides) | FPT 2023 (arXiv 2309.02334); structured-pruning extension arXiv 2501.08043 | Wide | Polynomial neurons. JSC: 75.0%, 246,071 LUT, 203 MHz, 25 ns. MNIST: 97.5%, 75,131 LUT. |
| **NeuraLUT** (Andronic, Constantinides) | FPL 2024 (arXiv 2403.00849) | 12–14 bits (e.g. β=2, F=6 → 2¹²; first layer β=7, F=2 → 2¹⁴) | Hidden full-precision MLP inside each L-LUT; tables written as ROMs. The paper says complex functions offer "less opportunity for logic simplification". JSC: 75.1%, 92,357 LUT, 368 MHz, 14 ns. Vivado 2020.1, xcvu9p, OOC. |
| **NeuraLUT-Assemble** (Andronic, Constantinides) | FCCM 2025 (arXiv 2504.00592) | Small tables assembled in a tree | JSC CERNBox: 75.0%, 8,539 LUT, 352 MHz, 5.7 ns. JSC OpenML: 76.0%, 1,780 LUT, 941 MHz, 2.1 ns. MNIST: 97.9%, 5,070 LUT, 863 MHz, 2.1 ns. |
| **PolyLUT-Add** (Lou, Rademacher, Boland, Leong) | arXiv 2406.04910 | Wide tables combined by an adder | JSC: 75.0%, 36,484 LUT, 315 MHz, 16 ns. |
| **SparseLUT** (Lou, Wu, Leong), "Enhancing LUT-based DNN inference through architecture and connectivity optimization" | IEEE TCAD 2026, arXiv 2601.09773 | Adder-aggregated sub-neurons plus learned connectivity | 2.0–13.9× fewer LUTs and 1.2–1.6× lower latency; up to +2.13% on MNIST and +0.94% on JSC. **Source of the "2.5 h" figure.** |
| **KANELÉ** (Hoang, Gupta, Harris; MIT) | ACM/SIGDA FPGA 2026, **Best Paper** (confirmed on TCFPGA list); arXiv 2512.12850; code: github.com/duchstf/KANELE | 1-D spline per edge (one input's bitwidth) plus pipelined adder tree | Edge splines are quantised (Brevitas QAT), pruned by ℓ2 norm, and enumerated into L-LUTs (JSON truth tables). Results below. Vivado 2024.1, xcvu9p (xczu7ev for KAN comparisons). Claims compilation "within seconds" but gives no measurement. **Future work explicitly lists "hot-swapping edge tables via partial reconfiguration or LUT updates, enabling lightweight online learning"**, which supports the gap but means this group could get there first. |
| **HGQ-LUT** (Sun, Que, Zadeh, Liu, Alvarez, Luk, Spiropulu) | FCCM 2026, arXiv 2604.22293; code in github.com/calad0i/HGQ2 | LUT-Dense: a 1-input L-LUT per input/output pair, summed; per-element learned bitwidth (0 bits = pruned) | Each L-LUT is trained as a tiny 1-hidden-layer tanh MLP, run as batched GEMM. **>100× faster training** (197× vs. NeuraLUT-Assemble). A 32×32 layer converts to tables in ~100 ms. Results below. Vivado 2025.1, xcvu13p, RTX 4090. **Best paper:** an author's homepage, the HGQ2 README and a CERN tutorial say "FCCM'26 best paper"; the official program only marks it as a candidate, and no official announcement was found. |
| **DWN**, Differentiable Weightless Neural Networks (Bacellar et al.) | ICML 2024, arXiv 2410.11112 | Neuron = one LUT (binary inputs) | Extended finite-difference training. JSC OpenML: 76.3%, 4,972 LUT. MNIST: 97.8%, 2,092 LUT. |
| **TreeLUT** (Khataei, Bazargan) | FPGA 2025, arXiv 2501.01511 | Gradient-boosted trees as LUTs | A strong non-neural baseline. JSC OpenML: 75.6%, 2,234 LUT, 2.7 ns. MNIST: 96.6%, 4,478 LUT. |
| **ReducedLUT** (Cassidy, Andronic, Coward, Constantinides) | arXiv 2412.18579 | — | Table decomposition that exploits don't-care conditions. |
| **DiffLUT-Net** (Ye et al., TU Darmstadt) | arXiv 2609.09254 (Sep 2026) | Six-input LUT neurons, 64 entries learned directly, connectivity learned | Exported as Verilog. Code: github.com/TUDa-HWAI/DiffLUT-Network. |
| **FPGN** (Liang et al.) | arXiv 2607.08427 | Hardware-aligned differentiable LUT neurons, physically aware topology | Up to 205× lower latency than BNN accelerators; up to 30× better LUT efficiency than earlier differentiable LUT networks. |
| **CascadeLUT** (Cassidy, Andronic, Constantinides) | FPL 2026, arXiv 2608.00720 | — | Streaming, information-ordered inference for bandwidth-limited inputs. |
| **AmigoLUT-NeuraLUT** | — | — | JSC: 74.4%, 42,742 LUT, 520 MHz, 9.6 ns. |
| **LUNA** (Farooq et al.) | arXiv 2512.07808 | LogicNets for superconducting qubit readout | Up to 10.95× less area. Relevant as an alternative application domain. |
| **LUT-DNN survey** (Zeyu Guo) | arXiv 2506.07367 | — | Notes that LUT methods "require full retraining for updates". |

### KANELÉ results (Table 3 of the paper)

**JSC CERNBox:**

| Model | Acc. | LUT | FF | Fmax (MHz) | Latency (ns) |
|---|---|---|---|---|---|
| **KANELÉ** | 75.1% | 5,034 | 1,917 | 870 | 8.1 |
| NeuraLUT-Assemble | 75.0% | 8,539 | 1,332 | 352 | 5.7 |
| PolyLUT-Add | 75.0% | 36,484 | 1,209 | 315 | 16 |
| NeuraLUT | 75.1% | 92,357 | 4,885 | 368 | 14 |
| PolyLUT | 75.0% | 246,071 | 12,384 | 203 | 25 |
| LogicNets | 72.0% | 37,931 | 810 | 427 | 13 |

**JSC OpenML:**

| Model | Acc. | LUT | Fmax (MHz) | Latency (ns) |
|---|---|---|---|---|
| **KANELÉ** | 76.0% | 1,232 | 987 | 7.1 |
| NeuraLUT-Assemble | 76.0% | 1,780 | 941 | 2.1 |
| TreeLUT | 75.6% | 2,234 | 735 | 2.7 |
| DWN | 76.3% | 4,972 | 827 | 7.3 |

**MNIST:**

| Model | Acc. | LUT | Fmax (MHz) | Latency (ns) |
|---|---|---|---|---|
| **KANELÉ** | 96.3% | 3,809 | 864 | 9.3 |
| NeuraLUT-Assemble | 97.9% | 5,070 | 863 | 2.1 |
| TreeLUT | 96.6% | 4,478 | 791 | 2.5 |
| DWN | 97.8% | 2,092 | 873 | 9.2 |

**Other KANELÉ results:**
- Dry Bean: 402 LUT, 842 MHz, 7.1 ns, vs. Tran et al.'s 1.68M LUT and 18,960 ns ("up to 2700× speedup" over prior KAN-on-FPGA).
- ToyADMOS: AUC 0.83 at 29,981 LUT and 0.07 µs, vs. hls4ml at 51,429 LUT and 45 µs.

### HGQ-LUT results

- **Training time (ms per batch, JSC HLF):** HGQ-LUT 0.833 vs. NeuraLUT-Assemble 164 vs. KANELÉ 112.
- **JSC HLF OpenML:**
  - 76.9% at 9.2 ns, 5,667 LUT, 650 MHz;
  - 74.2% at 3.0 ns, 226 LUT, 984 MHz.
- **JSC CERNBox:**
  - 75.4% at 10.1 ns, 6,042 LUT;
  - 73.0% at 4.2 ns, 460 LUT.
- **Other tasks:** JSC particle-level GNN, TGC muon tracking (hybrid) and CEPC particle ID. No runtime update or reconfiguration is described.
- **Resource surrogate (EBOPs):**
  - for m ≥ Y: 2^(m−X)·n;
  - otherwise: (m/Y)·2^(Y−X)·n;
  - in practice, LUTs ≈ exp(0.985·log EBOPs).

**Trend across the field:** narrower tables combined with adders win.

---

## 4. The "2.5 hours" figure, verified

From Lou, Wu, Leong (TCAD 2026, arXiv 2601.09773), Table IX. One run of a **PolyLUT (D=2) MNIST model**, Vivado 2020.1, xcvu9p-flgb2104-2-i, Flow_PerfOptimized_high, out-of-context:

| Step | Time |
|---|---|
| Connectivity search | 2.6 h |
| LUT-DNN training | 3.9 h |
| RTL generation | 1.4 h |
| Synthesis + place & route (Xeon E-2356G, 94 GB RAM) | 2.5 h |

- In total about 10.4 h end-to-end. **RTL generation plus synthesis/P&R is ~3.9 h just to turn new tables into a bitstream**, and the fixed template removes both.
- RTL generation time scales with the number of table entries; their Table II goes from 0.16 h upward depending on fan-in.
- **Caveat:** this is a single example on one large model. Measure your own baseline rather than presenting 2.5 h as universal.
- The proposal's reference [7] had no authors; add **Lou, Wu, Leong**.

---

## 5. Prior work on updating circuits, and the gap

- **Ghent dynamic circuit specialisation (DCS)** (Bruneel, Stroobandt, Heyse, Al Farisi, Kulkarni, Davidson):
  - The TMAP flow produces **tunable LUTs (TLUTs)**, whose truth-table bits are Boolean functions of slowly changing parameters. The circuit is placed and routed once and only LUT bits change.
  - TCONMAP (TRETS 2015) extends this to tunable connections.
  - Applied to FIR filters, AES and DNA alignment. Kulkarni et al. (IJRC 2016): **42% average resource reduction** for an 8-bit, 16-tap adaptive FIR, and "**reconfiguration time is the major limitation** for DCS on Xilinx FPGAs".
  - Patent US 8,347,243 (parameterised configuration).
  - A ResearchGate snippet mentions a binarised network with weights held in LUTs reconfigured at fine grain; it could not be verified.
  - This is the direct mechanical ancestor of our idea but was **never applied to modern LUT neural networks**.
- **LUTNet** (Wang, Davis, Cheung, Constantinides):
  - FCCM 2019 (arXiv 1904.00938); journal version IEEE TC 2020 (arXiv 1910.12625).
  - About 2× area efficiency over binarised baselines.
  - Its *tiled* variant lets each physical K-LUT act as one of several logical LUTs, chosen by P runtime selection bits streamed from BRAM. This is a form of runtime programmability, for **binarised networks only**.
  - Follow-up: Logic Shrinkage (FPGA 2022).
- **Hoang, Gupta, Harris, "Ultrafast On-Chip Online Learning via Spline Locality in KANs"** (ICML 2026, arXiv 2602.02056), the closest recent work:
  - Fully online single-sample SGD on chip, updating only the S+1 active spline coefficients per input. Basis and derivative LUTs sit in LUTRAM ROM.
  - **Post-route forward + backward latency:**
    - function approximation: 50 ns, 430 LUT, 4 DSP, ~329 MHz;
    - qubit readout: 140 ns, 10,592 LUT, 84 DSP, ~258 MHz;
    - Acrobot control: 70 ns, 7,666 LUT, 106 DSP, ~257 MHz.
  - XCVU13P, Vitis HLS plus Vivado 2024.1.
  - **All benchmarks drift:**
    - regime-switching regression, cumulative regret 13.2 (KAN) vs. 97.6/48.3 (MLPs);
    - qubit readout with rotating IQ, 92.8% vs. ~50%;
    - randomised Acrobot, return −104 vs. −500;
    - rotating MNIST, ~80% online vs. ~20% frozen.
  - Limitations: single-sample SGD only, no Adam, HLS-based.
  - **How we differ:**
    - training stays on a GPU, so any optimiser, batch size or architecture;
    - no DSPs or gradient logic on chip;
    - we keep the speed and density of LUT-network inference;
    - we cover multiple LUT-network families.
  - **Framing: complementary.** They do continuous per-sample adaptation in hardware; we do periodic, full-quality retraining deployed quickly.
- **Tooling:**
  - RapidWright (Lavin, Kaviani, FCCM 2018): manipulates placed-and-routed designs and has incremental bitstream APIs.
  - Vivado ECO flow on routed checkpoints (UG904, UG986, UG892).
  - Project X-Ray and prjuray bit databases, and gatecat/fpga-assembler (FASM→bitstream).
  - AMD CFGLUT5 (UG974).
  - Intel's ECO flow also supports modifying LUT masks.
- **Gap check:** arXiv and web searches for "LUT network + partial reconfiguration / hot-swap / runtime update" found nothing. **No prior work makes LUT-based neural networks updatable without recompilation, or measures what that costs.** KANELÉ names it as future work.

---

## 6. Order-book prediction background

- **Task:**
  - The LOB lists resting bids and asks at each price level; mid-price = (best bid + best ask) / 2.
  - Standard task: predict mid-price up, flat or down over the next k events (3 classes, macro-F1).
  - Inputs are the top ~10 levels plus engineered features.
- **Order-flow imbalance (OFI)** (Cont, Kukanov, Stoikov, "The Price Impact of Order Book Events", J. Financial Econometrics 2014): net pressure from changes in bid and ask queues, which explains short-term price changes roughly linearly. It can be computed incrementally in hardware.
- **FI-2010** (Ntakaris et al., J. Forecasting 2018, arXiv 1705.03233) and **DeepLOB** (Zhang, Zohren, Roberts, IEEE TSP 2019; CNN + Inception + LSTM).
- **LOBCAST** (Prata et al., AI Review 2024, arXiv 2308.01915; github.com/FilipAlexander/LOBCAST):
  - Re-ran **15** deep LOB models.
  - **All show a significant performance drop on new data, and most overfit FI-2010.** Generalisation was tested on LOBSTER data.
  - Example: DeepLOB at 83.4 F1 on FI-2010 k=1 vs. 71.1 in the reproduction column (column semantics not fully confirmed).
- **Briola, Bartolucci, Aste, "Deep Limit Order Book Forecasting"** (arXiv 2403.09267; LOBFrame code):
  - Microstructure (e.g. tick size) decides predictability.
  - **High forecasting accuracy doesn't necessarily mean actionable trading signals.**
  - Proposes evaluating on the probability of forecasting complete transactions.
- **Sirignano & Cont, "Universal features of price formation"** (Quant. Finance 2019, arXiv 1803.06917):
  - A "**universal and stationary**" price formation mechanism.
  - "Remarkably stable out-of-sample prediction accuracy across time"; a model trained on all stocks beats stock-specific models and works on unseen stocks.
  - **Counterpoint to the drift hypothesis.**
- **Others:**
  - DSLOB (arXiv 2211.11513): a synthetic LOB dataset for benchmarking under distribution shift.
  - TLOB (arXiv 2502.15757): dual-attention transformer.
  - LOB-Bench (arXiv 2502.09172).
  - Hedges, "Inference-compute frontier for LOB prediction" (arXiv 2606.25986): predictive loss vs. compute follows a power law (R²=0.941 extrapolation), latency much less so; proposes FastBiNLOB.
  - T-KAN (Makinde, arXiv 2601.02310): KAN-LSTM on FI-2010, +19.1% F1 at k=100. It is a **single-author student-journal paper** (BILT Student Research Journal) with large backtest claims, so cite it lightly.
- **Hardware and trading:**
  - LightTrader (HPCA 2023): conventional FPGA tick-to-trade ≈ 1 µs; AI inference without an accelerator can take ms.
  - LOBIN (Hong, Zheng, Lilley, Zohren, Zilberman; arXiv 2608.02424): LOB construction plus ML inside programmable switches, microsecond latency, >10% lower latency than a Nasdaq order-matching server benchmark.
  - "High Frequency Trading Acceleration using FPGAs" (UCSC): FPGA offload of market-data decoding.
  - **No LUT-network work on LOB data was found.**
- **Is drift real?** The evidence is split: Sirignano–Cont say stationary; LOBCAST, DSLOB and "alpha decay" point the other way. That makes RQ3 a genuine two-sided question, and either answer is reportable.
- **Latency honesty:**
  - For a crypto venue reached over the internet (Binance), network round trips are milliseconds, so ns vs. µs inference doesn't matter economically.
  - Nanosecond inference matters for **co-located** equities and futures.
  - **Framing:** crypto is the **drift testbed**; co-located markets (represented by LOBSTER/Nasdaq) are the **latency case**.
- **Alternative domains with real ns needs plus real drift:** qubit readout (LUNA; Hoang's ICML benchmark) and LHC trigger/detector calibration.

---

## 7. Datasets: what we actually have

| Dataset | Type | Coverage | Role | Issues |
|---|---|---|---|---|
| **Binance L2** (HF `Goooddy/crypto-lob-stream`, doi:10.57967/hf/9645, MIT licence) | **L2, price-level aggregated**: `depth` diffs where quantity = new total and 0.0 = remove the level; `trades`; periodic full-book `snapshots`; futures venues also have funding, liquidations and open interest. Snappy Parquet, `{prefix}/{exchange}/{asset}/YYYY-MM.parquet`. ~721M rows, ~2.49 GB. `timestamp_ms` / `exchange_ts`. | Binance BTC/ETH/SOL-USDT from 2026-06-01. From 2026-09-01: XRP, DOGE, LINK, AVAX, DOT, LTC, ADA on Binance, plus binance_futures, coinbase, okx, okx_swap, kraken, bybit, bybit_linear. Monthly releases. | Main drift testbed | **Flush-naming bug (v1 pipeline, Jun–Aug 2026, BTC/ETH/SOL depth and trades):** later flushes in the same hour overwrote earlier ones. Retained ≈ **93% Jun, 88% Jul, 52% Aug**; snapshots unaffected; the current pipeline (v0.9.2+) never had the bug. **43-min capture gap on 2026-07-05, ~20:56–21:39 UTC** (hard reset; don't replay diffs across it). Reconstruction: load the nearest snapshot, discard diffs at or before its `last_update_id`, apply diffs, prune to depth after each update; or use `crypto_lob_stream.reconstruct(...)`. Binance's public diff-depth stream is batched (100 ms or 1 s, per Binance API docs; not stated on the card). **No order IDs, so no L3 / queue dynamics.** |
| **LOBSTER sample** (HF `totalorganfailure/lobster-data`; source lobsterdata.com, derived from NASDAQ TotalView-ITCH) | **Message-level** (event-by-event): `message` files with time, event_type (1 New, 2 Cancel, 3 Delete, 4 Exec visible, 5 Exec hidden, 7 Halt), order_id, size, price, direction; plus `orderbook` snapshots at every event (ask/bid price and size per level; prices × 10⁻⁴). CSV, 3.86 GB. | **One trading day, 2012-06-21.** AAPL (1/5/10/30/50 levels), AMZN, GOOG, INTC (1/5/10), MSFT (1/5/10/30/50), SPY (30/50). | Validate the streaming feature engine on real equity data; stands in for the co-located/latency case | Only one day, so **not usable for multi-day drift**. Licence not stated on the HF page. The viewer errors on the AAPL 10-level orderbook file (column mismatch). |
| **FI-2010** | **Pre-processed** features from 10 levels, already normalised and labelled (5 Finnish stocks, Nasdaq Nordic, June 2010) | 10 trading days | Comparison with published LOB results | Not raw events, so it can't drive a streaming feature engine. Small and overused; LOBCAST found widespread overfitting. Standard day-based anchored splits. |
| **UNSW-NB15** (Moustafa, Slay, MilCIS 2015) | Network intrusion detection | — | Second drifting domain | Qubit readout is a stronger alternative (real ns need plus drift). |
| **Jet substructure tagging** (hls4ml LHC jet dataset; CERNBox and OpenML versions) | Physics classification | — | Compare area and speed cost against published LUT-network results | Not on the slides currently. |

### Do we have "proper" order-book data?

Partly.

- **Binance** is genuine, continuous **L2** data (full price-level book reconstructable from snapshots plus diffs) over months, which is good for drift. It is **not L3**: no order IDs, so no order-by-order queue dynamics. It is batched, not tick-by-tick. June–August is damaged, so **use September 2026 onward**, or re-anchor at every snapshot and drop gap windows.
- **LOBSTER sample** is **proper message-level (L3-style) Nasdaq data** with order IDs and event types, but **only one day**. It is fine for validating the feature engine and for intraday experiments, not for multi-day drift.
- **FI-2010** is not raw order-book data at all; it is a pre-processed feature benchmark.
- **Missing:** multi-day message-level equity data. Full LOBSTER is paid (sometimes available through academic access). This is worth raising as an open question if the latency and equity story matters.

---

## 8. Corrections to the original proposal

1. Reference [7] → **Lou, Wu, Leong, IEEE TCAD 2026**. Give the 2.5 h context (PolyLUT MNIST, xcvu9p, Vivado 2020.1, one example).
2. **Awards:** KANELÉ FPGA'26 best paper is confirmed. HGQ-LUT FCCM'26 best paper rests on secondary sources only (author page, README, CERN tutorial; the program marks it as a candidate).
3. Cite **KANELÉ's future-work sentence** on hot-swapping tables.
4. **Add to related work:**
   - DWN, DiffLUT-Net, FPGN (one LUT6 per neuron), ReducedLUT, TreeLUT, CascadeLUT, LUNA;
   - **AMD CFGLUT5**;
   - LOBCAST, Briola et al., Sirignano–Cont, LOBIN.
5. State the **Binance June–August data loss**, not only the 43-minute gap, and choose September 2026 onward.
6. **Baselines:** add **CFGLUT5** next to LUTRAM, and **TreeLUT** next to hls4ml.
7. **T-KAN** is a student-journal paper; cite it lightly.
8. **RQ2 risk:** "constrain training to fit a smaller template" largely means using narrow (≤6–8-bit) tables, which NeuraLUT-Assemble, PolyLUT-Add, KANELÉ and HGQ-LUT already do for other reasons. A distinct angle is needed:
   - (a) the accuracy cost of capping table width at the template size, at a fixed LUT budget;
   - (b) a regulariser that decides which tables get wide vs. narrow templates;
   - (c) training that stays compatible with a frozen template across many fine-tuning rounds (no connectivity changes).
9. **Device and licence:** every paper uses xcvu9p or xcvu13p out-of-context. Large Virtex parts need a paid Vivado licence, and bit-database coverage varies by family. The team hasn't said what board or licence they have.

---

## 9. Sharpened research questions (used on the slides, phrased without numbers)

- **Feasible? (RQ0):** can LUT contents be rewritten on a routed design and still give a bit-exact network?
- **Cost? (RQ1):** what does updatability cost (area, Fmax, latency) across LUT-network families and update methods? Hypothesis: near-free for narrow tables, expensive for wide ones. The answer is a Pareto curve.
- **Recover? (RQ2):** can training be shaped so the network fits a cheaper template, and at what accuracy cost? It must be distinct from NeuraLUT-Assemble.
- **Worth it? (RQ3):** on drifting data, do frequent fine-tunes beat a frozen model, and is fine-tuning time plus deployment time shorter than the drift timescale? HGQ-LUT's fast training makes minute-scale fine-tuning plausible; KANELÉ's training is ~135× slower per batch than HGQ-LUT's.

**Possible end objective (tentative):**
1. A deployment flow that updates a LUT network without re-synthesis or re-routing.
2. A clear picture of what updatability costs and which architectures suit it.
3. An end-to-end demo on drifting order-book data.

## 10. Open questions for the instructor discussion

1. Focus on the **naturally updatable** families (KANELÉ, HGQ-LUT, DWN) rather than all five?
2. Is a **design-flow study** enough, or is a live hardware update (ICAP or CFGLUT5) expected?
3. How to judge "worth it" on drifting data: **accuracy or macro-F1 over time**, or a cost-aware trading backtest (per Briola)?
4. Is order-book prediction the right showcase, or is a domain with **stricter latency** (qubit readout, physics triggers) a better fit?
5. Which **device and tool constraints** to plan around?
6. If the data turns out stationary (Sirignano–Cont), is a negative RQ3 acceptable?
7. Why prefer periodic GPU retraining over on-chip online learning (Hoang)? Because it allows more expressive models, any optimiser and no learning hardware on chip.
8. Do we need multi-day message-level equity data, and how would we get it?

## 11. What we plan to explore next (qualitative, as on the slides)

- **Updating circuits:** how dynamic circuit specialisation dealt with reconfiguration cost.
- **Inside the architectures:** how KANELÉ and HGQ-LUT build their tables, and what must stay fixed.
- **Tooling:** what Vivado, RapidWright and partial reconfiguration allow after routing.
- **Drift:** evidence for drift in order-book data, and other drifting domains.

---

## 12. Slide deck (current state: `slides/slides.pdf`, 14 pages, no numbers)

1. Title: "Fast-Updatable LUT Neural Networks: nanosecond FPGA inference that can keep up with drifting data". Idea discussion.
2. LUT neural networks: a neuron → truth table → physical LUTs diagram; "how the family evolved" timeline (LogicNets → PolyLUT/NeuraLUT → Assemble/Add → KANELÉ/HGQ-LUT → DWN/DiffLUT-Net); trend: narrower tables plus adders.
3. The problem: the model *is* the netlist. Flow boxes Train → Generate RTL → Synthesis → Place & route → Bitstream, braced as "long tool runs, repeated after every retrain". Cards: why it matters, why it's slow, challenges.
4. The idea: a fixed wiring template built ONCE; on EVERY UPDATE, fine-tune → regenerate tables → patch LUT contents. Cards: goal; what must stay fixed.
5. Key insight: a qualitative bar chart of template size vs. table width (narrow: KANELÉ/HGQ-LUT/DWN; wide: LogicNets/PolyLUT/NeuraLUT), the exponential-storage argument, and the hypothesis box.
6. The spectrum of update options from faster to slower: runtime-writable LUTs, partial reconfiguration, patch bitstream, edit routed design, full recompile. Cards: trade-off; architecture fit.
7. Reference papers in three columns (LUT neural nets / updating circuits / order-book prediction), plus the gap statement.
8. Application: order-book picture, why this setting, pipeline, data being considered, honest caveats.
9. Research questions (Feasible? / Cost? / Recover? / Worth it?) and possible end objective.
10. Open questions, and what we plan to explore next.
11. Thank you.
12. Backup: Hoang on-chip learning vs. this idea (qualitative table).
13. Backup: building a template that fits any contents.
14. References (venues only, no years).

**Design:** Metropolis theme, 16:9, 10pt, top-aligned frames. Palette: navy #1B2A41, teal #0F766E, amber #D97706, rose #BE123C, slate #64748B, paper #F8FAFC. Macros: `\card{color}{icon}{title}{body}`, `\hl`, `\warn`, `\amb`, `\muted`.

---

## 13. Source links

**LUT neural networks**
- LogicNets: https://www.researchgate.net/publication/346203949
- PolyLUT: https://arxiv.org/abs/2309.02334
- NeuraLUT: https://arxiv.org/abs/2403.00849
- NeuraLUT-Assemble: https://arxiv.org/abs/2504.00592
- PolyLUT-Add: https://arxiv.org/abs/2406.04910
- SparseLUT (Lou et al., TCAD): https://arxiv.org/html/2601.09773
- KANELÉ: https://arxiv.org/html/2512.12850 · code https://github.com/duchstf/KANELE · award list https://tcfpga.org/books/community-awards/page/fpga-best-paper-awards/export/html
- HGQ-LUT: https://arxiv.org/html/2604.22293 · code https://github.com/calad0i/HGQ2 · FCCM'26 program https://www.fccm.org/fccm-26-program/ · Z. Que homepage https://walkieq.github.io/
- DWN: https://arxiv.org/abs/2410.11112
- DiffLUT-Net: https://arxiv.org/abs/2609.09254
- FPGN: https://arxiv.org/abs/2607.08427
- TreeLUT: https://arxiv.org/abs/2501.01511
- ReducedLUT: https://arxiv.org/abs/2412.18579
- CascadeLUT: https://arxiv.org/abs/2608.00720
- LUT-DNN survey: https://arxiv.org/pdf/2506.07367
- LUNA: https://arxiv.org/abs/2512.07808

**Updating circuits**
- Hoang et al., on-chip online learning for KANs: https://arxiv.org/html/2602.02056
- LUTNet: https://arxiv.org/abs/1904.00938 and https://arxiv.org/pdf/1910.12625
- Kulkarni et al., TLUT reconfiguration (2016): https://onlinelibrary.wiley.com/doi/10.1155/2016/5340318
- Ghent DCS flow figure: https://www.researchgate.net/figure/Dynamic-Circuit-Specialization-tool-flow-TLUT-tool-flow_fig1_299347630

**AMD documentation and tools**
- CFGLUT5: https://docs.amd.com/r/en-US/ug974-vivado-ultrascale-libraries/CFGLUT5
- UG570 frame size: https://docs.amd.com/r/en-US/ug570-ultrascale-configuration/Differences-Between-UltraScale-FPGA-Families
- UG909 configuration time: https://docs.amd.com/r/2021.2-English/ug909-vivado-partial-reconfiguration/Configuration-Time
- ECO flow, UG892: https://docs.amd.com/r/en-US/ug892-vivado-design-flows-overview/Implementing-Engineering-Change-Orders
- RapidWright bitstream discussion: https://GitHub.com/Xilinx/RapidWright/discussions/452
- fpga-assembler: https://github.com/gatecat/fpga-assembler

**Order-book prediction**
- LOBCAST: https://arxiv.org/abs/2308.01915
- Briola et al.: https://arxiv.org/abs/2403.09267
- Sirignano & Cont: https://arxiv.org/abs/1803.06917
- Hedges: https://arxiv.org/abs/2606.25986
- T-KAN: https://arxiv.org/abs/2601.02310
- LOBIN: https://arxiv.org/abs/2608.02424
- DSLOB: https://arxiv.org/abs/2211.11513
- TLOB: https://arxiv.org/abs/2502.15757
- FI-2010: https://arxiv.org/abs/1705.03233
- DeepLOB: https://arxiv.org/abs/1808.03668
- LightTrader: https://rebellions.ai/wp-content/uploads/2023/11/RebellionsIONHPCA23_LightTrader.pdf

**Datasets**
- Binance (crypto-lob-stream): https://huggingface.co/datasets/Goooddy/crypto-lob-stream
- LOBSTER sample: https://huggingface.co/datasets/totalorganfailure/lobster-data

---

## 14. Compute environment and R0 plan (added 13 Oct 2026)

- **Cluster:** `ssh fpga` (rce.iiit.ac.in, user cs2401.13).
  - Vitis/Vivado 2025.1 at `/home/Xilinx/2025.1/`; licence `2100@rce.iiit.ac.in`.
  - Parts installed: xcvu9p, xcvu13p, xcu50, xczu7ev and others.
  - Slurm `debug` partition, `-A cs2401`, 8 cores / 32 GB per job. Never run tools on the login node.
  - Vivado bundles JRE 21 and Python 3.13; system Python is 3.6; no conda.
  - Quota 20 GB (7.1 GB used).
- **U50 host node08 is DOWN+DRAIN ("upgrade").** The card is only reachable through the GEMM grader, which we must not use for this. R0 is verified by post-route simulation and bitstream equivalence.
- **Course kit** on the cluster: `~/MiniProject_FPGA/mini1-gemm-final-starter/mini1-gemm/` (README, `env.sh`, `slurm.sh`, Makefile; U50 platform `xilinx_u50_gen3x16_xdma_5_202210_1`, part `xcu50-fsvh2104-2-e`); smoke test in `~/hello-hls`.
- **KANELÉ ships pretrained firmware:**
  - JSC_OpenML `official`: 16→8→5, 83 tables, 6→7-bit and 7→6-bit.
  - JSC_CERNBox: 16→12→5, 184 tables, 8→8-bit and 8→6-bit.
  - Each table is an `xpm_memory_sprom` (distributed, optimised) from a `.mem` file. xsim testbench with 10 golden vectors; `build_ooc.tcl` targets xcvu9p at 1.0 ns.
- **Local laptop:** RTX 3070 Ti, Python 3.10, no conda.
- **Full R0 feasibility plan:** `R0_plan.md`.

---

## 15. R0 feasibility results (13 Oct 2026). Full details: `feasibility_study.md`, code in `r0/lutnn`, logs in `r0/results`

- **Feasible (Vivado flow, no hardware run).** A content-independent template (explicit LUT6/MUXF cells, `DONT_TOUCH`, `LOCK_PINS`) built once on KANELÉ's pretrained models can have all table contents replaced after routing: all INITs read back correctly (781/781 OpenML, 5,416/5,416 CERNBox), placement/routing/utilization unchanged, post-route netlist matches the original KANELÉ RTL on 20,040 words for every target model, and the patched bitstream is byte-identical to a fresh compile (real OpenML network and synthetic networks up to 98,304 table LUTs).
- **Template must be built with dense (random) contents:** built from the trained sparse tables, slack went +0.012 → −0.299 ns after patching (Vivado's timing ignores paths through logically irrelevant LUT inputs). Dense template: slack content-invariant (−0.012 ns OpenML, −0.069 ns CERNBox at a 1.0 ns target).
- **Update time (xcvu9p, full-chip, with bitstream):** patch path 79–192 s (open checkpoint 20–58 s, set INIT 0.2–28 s, write 80 MB bitstream 58–106 s) vs. traditional recompile 224–1,639 s: 2.9× (2k LUT6) → 3.1× (OpenML) → 7.5× (25k) → 8.5× (98k). Difference-based partial bitstream for OpenML: ≈103 KB (253 of ~215k frames), generation 41.9 s; loading not tested.
- **Cost:** template LUT cost doubles per address bit; synthesis does not for smooth contents. Smooth tables template/plain: 1.14× (k=6), 1.33× (k=8), 1.77× (k=10), 2.85× (k=12); random contents ≈ 1× or better; real KANELÉ tables 1.06–1.33×.
- **RapidWright 2026.1.1:** `updateUserStateBits` does not write LUT contents (patched output identical to its own round trip, 0 bytes differ), so bitstream-level patching is not available through it.
- **Not done:** no run on a real FPGA (U50 host node08 drained; grader runs only GEMM), loading bitstreams, partial reconfiguration, LUTRAM/CFGLUT5 variants, real fine-tuning, KANELÉ baseline compiles of the trained models (deferred), RQ3 (drift benefit).
- Cluster notes: run jobs with `-x node04,node05` (GPU nodes fail for Vivado jobs); set `LM_LICENSE_FILE=2100@rce.iiit.ac.in`; `rce.iiit.ac.in` only resolves on campus network/VPN.

---

## 16. Hardware run (Checkpoint 1, 23 Oct 2026). Full report: `r0/hw/hw_checkpoint1.md`, code and results in `r0/hw`

- **The patched design ran on a real Alveo U50.** The OpenML KANELÉ template (781 pin-locked table LUT6, AXI-stream wrapper, HLS data movers, 300 MHz kernel clock) was built once with v++. Run 1 (template contents "Brand"): 0 mismatches in 65,536 words against the golden RTL simulation, 65,533 against model A. Run 2 (same routed design, 781 INITs rewritten to model A, bitstream swapped into the xclbin, no synthesis/place/route): 0 mismatches against golden A, 65,533 against Brand.
- **Patch path 453 s versus link 2,441 s (5.4x; 3,694 s on the first build, 8.1x).** Open checkpoint 136 s, set INIT 0.5 s, write partial bitstream 316 s, xclbinutil 0.4 s. The partial-bitstream writing dominates; the INIT change itself is negligible.
- **Routed-design checks:** INIT readback 781/781, 0 unrouted nets, WNS +0.055 ns at 300 MHz. Re-writing the unpatched checkpoint reproduced the v++ bitstream except 4 header (timestamp) bytes.
- **Card metrics:** xclbin load 3.47 s, kernel 0.27-0.33 ms for 65,536 samples (about 200-240 Msample/s, includes XRT launch overhead).
- **Not done / caveats:** v++ deletes the routed checkpoint unless `--save-temps` (the first build was lost, the link was repeated), hw_emu skipped, one card submission failed for a host argument error (gate names the xclbin `design.xclbin`). Difference-based (small) partial bitstreams were not tried on the card. Kernel-time variation between loads (0.27-0.33 ms) was not investigated.


---

## 17. R1: RQ3 drift pilot and hardware baselines (26 Oct 2026). Reports: `r1/drift/RESULTS.md`, `r1/hw/RESULTS.md`; code and results in `r1/`

- **RQ3 pilot (Binance spot trades, BTC/ETH/SOL, 82 live days after a 7-day initial window): inconclusive on this data.** The pilot found no gain from updating but could not have shown one: the frozen model showed no decay (per-day MCC trend CIs contain 0), the 15 min and 1 h policies made identical updates because the data comes in hourly chunks, and only about 7% of trades were retained. A frozen-connectivity, 6-bit table-based net (48 hidden units, fan-in 6) was fine-tuned every 1 d to 5 min on a trailing 24 h window, or retrained daily on 7 d, and compared with never updating, all strictly causal. MCC (never): 0.232 / 0.196 / 0.169 (BTC / ETH / SOL); every update policy was lower or equal (17 of 18 significantly lower, paired day-bootstrap 95% CI), with the loss largest at 5 min (BTC 0.168, ETH 0.150, SOL 0.145). Accuracy is the only metric that rises (+0.3 to +4.2 points at 6 h to 1 d) and it follows the models predicting "flat" more often. A never-updated logistic regression is as good (MCC 0.239 / 0.196 / 0.203). A gentler fine-tune (7 d window, lr 1e-4) does not beat never either.
- **Drift is real but the model does not decay measurably:** mean KS distance of the 17 features to the initial window rises from about 0.21 to 0.27 between the first and second half of the live period, and the flat-label share (threshold fixed on the initial window) moves between 0.22 and 0.97 per day, but the never-updated model's daily MCC has no significant trend (CIs include 0).
- **Data caveat (important):** the Binance files contain only about 5 contiguous minutes per hour (trade-id gaps in 2,135 of 2,136 hours, 93% of trade ids missing; the dataset's "damaged hours" list covers only the narrowest hours). So about 4,000 usable samples per day, intervals of 1 h or shorter are effectively one update per hourly chunk, and the pilot cannot say anything about sub-hourly updating. Top-of-book reconstruction (A1b) was dropped for the same data problem. GPU fine-tune takes 57-80 ms per update (retrain 1-1.6 s), so training time is not the limit; the FPGA patch path (about 9 min) is.
- **Hardware baselines (OpenML, U50 flow of §16):** template link 73.8 min, traditional links of model A (original KANELÉ ROM RTL, same wrapper) 69.4 and 69.9 min, all on the same loaded node, so template and traditional links are not distinguishable in time; earlier template builds took 40.7 and 61.6 min. Patch path on a new build 8.7 min (7.5 min in Checkpoint 1). Speed-up of patch path over link: 5.4x to 8.4x for OpenML.
- **CERNBox scaling (5,416 table LUT6, 128-bit input):** latency D=7 confirmed (two-seed xsim); template RTL equals golden Brand (0/65,536), golden A differs from Brand in 65,531 words; template link 59.4 min; patch path 9.0 min (set INIT 4.9 s, partial bitstream 383 s); INIT readback 5,416/5,416, 0 unrouted, WNS +0.055 ns. Patch path is nearly flat in model size (+3% for 6.9x more LUTs); link time did not grow measurably (one build, contended node), ratio 6.6x.
- **CERNBox card runs (done 31 Oct, after the gate was fixed):** template 0/65,536 mismatches vs Brand, patched `kan_cbA.xclbin` (no recompile) 0/65,536 vs A; load 3.58 s, kernel median 0.265 / 0.311 ms (`r1/hw/RESULTS.md` B2a). The original 26 Oct gate rejections (`bwrap` namespace limit) are kept in `r1/hw/results/gate_rejected/`.

## 18. R2: Vivado-free updates, RQ3 on complete data, RQ1 across families (31 Oct to 1 Nov 2026). Plan: `R2_plan.md`; reports: `r2/bitmap/RESULTS.md`, `r2/drift/RESULTS.md`, `r2/rq1/RESULTS.md`

- **Seconds-scale updates without Vivado (Track A):** `r2/bitmap/bitpatch.py` (Python, standard library) writes the patched ULP partial bitstream from the template bitstream, a per-template map of LUT INIT bits to frame bits, per-frame ECC and both CRCs. Output is byte-identical to a fresh Vivado `write_bitstream -cell level0_i/ulp` on all 17 content sets never used for learning (9 OpenML, 8 CERNBox), header date/time excepted, and identical to R1's Vivado-patched bitstreams. A layout-independent read-back check (on by default) refuses to write any stream whose frames differ from template plus mapped bits. Time per update: about 1.5 s patch plus `xclbinutil` on a quiet node, 2 to 3 s with the read-back check, against 8.7 to 9.0 min for the Vivado patch path. Both bitpatch-built xclbins (OpenML and CERNBox, model A) ran on the U50 on 1 Nov with 0/65,536 mismatches. One-off cost of a map: about 30 Vivado runs (2.3 h and 3.1 h). prjuray does not cover xcu50. Persistent Vivado session: 278 to 353 s per update; a difference bitstream (`-reference_bitfile`) can be written (2.2 to 2.4 MB) but was not loaded on a card.
- **RQ3 on complete Binance 1 s klines (Track B), BTC/ETH/SOL 2024 to 2025, 731/731 days, no gaps:** a frozen model shows no practical decay (BTC 10 s weekly MCC trend CI contains 0). Updating gives a small, significant gain on BTC and ETH: BTC 10 s fine-tune every 1 h (fixed on validation) +0.0073 [0.0063, 0.0082] MCC over never (0.273), 6 h +0.0103, 1 d +0.0088, 15 min +0.0046, 5 min +0.0023. SOL: no gain. The gain falls as the interval shrinks below 6 h (confounded with steps per update), so this data gives no case for sub-hourly updates. The accumulating shuffled-label placebo destroys the model (-0.136) rather than reading 0; a reset-each-update placebo gives +0.0028. The other venues listed in the HF dataset README were never published.
- **RQ1 across families (Track C), xcu50 out of context, 3.333 ns:** 16 models (KANELÉ, PolyLUT, NeuraLUT, DWN), each built as a trained netlist and as a dense-random template patched to the trained contents; every patched template matches its integer golden model on 10k to 15k vectors with 0 mismatches, with routing and placement unchanged. Template/trained LUT ratio by table input width: k = 6: 1.00 to 1.02 (DWN 1.01 to 1.02), k = 8: 1.03 to 1.05, k = 10: 1.12 to 1.13, k = 12: 1.16 to 1.30; KANELÉ 1.06 (OpenML) and 1.33 (CERNBox). Learned tables have full support, so the cost stays well under R0's smooth-table curve (1.77 at k = 10, 2.85 at k = 12). No consistent timing penalty. Neurons unreachable from an output are removed structurally from both netlists; without that the ratio is 2.2 to 3.6.
- **Clean link timings (OpenML, one node, sequential, load mean 13.9):** template 53.6 and 53.0 min, traditional 49.7 and 49.6 min; the template is about 7% slower (place and route). Against these, the Vivado patch path is about 6x faster and `bitpatch.py` about 1,000x faster.
- **Out of scope:** runtime-writable LUTs (CFGLUT5/LUTRAM) and template-aware training (RQ2). **Next (R3):** end-to-end demo, a difference-bitstream load attempt on the card, the paper.
