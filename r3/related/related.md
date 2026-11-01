# Track G1: related work notes

Date checked: 2026-11-01. Every entry below was looked up by fetching the page named in `refs_checked.csv` (arXiv abstract page, Crossref record of the DOI, publisher or AMD documentation page, or the official repository). `refs.bib` holds the same entries. Statements about other works rest on the fetched abstract, README or text; where only a record (title, authors, venue) could be fetched, that is said. The project, in one sentence: trained LUT-network tables are made updatable on a deployed Alveo U50 (xcu50) kernel by writing the INIT bits of a content-independent LUT6 template, first through Vivado (R1) and then with a Python bitstream writer (`bitpatch.py`, R2); numbers for the project are in `compare.md` and `amortise.py`.

Reading guide: "Does" is what the cited page supports. "Here" is how this project differs.

## 1. LUT-based neural networks

| Key | Does | Here |
|---|---|---|
| `logicnets` (arXiv 2020) | Quantized neurons are truth tables, so a trained quantized network becomes a netlist of truth tables; a fan-in-driven cost model guides topology; under 15 ns latency on two tasks. | Tables are baked into the netlist, so a new model means a new build. This project keeps the netlist fixed and changes only the table contents. |
| `polylut` (ICFPT 2023) | Trains networks whose neurons are multivariate polynomials, evaluated inside LUTs at little overhead. | One of the four families (PolyLUT-style) tested with the template flow in R2 (`r2/rq1/RESULTS.md:7`); the models are re-implementations, not the authors' code. |
| `polylutadd` (FPL 2024) | Adds the outputs of several PolyLUT sub-neurons to widen the effective neuron input; 2.0 to 13.9 times fewer LUTs reported. | Not evaluated here. A wider effective input means more table LUTs per neuron; the template cost curve of this project (`compare.md`) applies only to the widths measured. |
| `neuralut` (FPL 2024) | Maps a whole sub-network to one LUT, so inner precision does not change the LUT size. | Tested as the NeuraLUT-style family in R2 (`r2/rq1/RESULTS.md:7`), again as a re-implementation. |
| `dwn` (ICML 2024) | Weightless networks built from interconnected LUTs, trained with an extended finite difference and learnable mapping; evaluated on an FPGA accelerator and other targets. | DWN models were templated and patched in R2 (0 mismatches, `r2/rq1/RESULTS.md:8`); their accuracy is below published numbers (`r2/rq1/RESULTS.md:12`). |
| `kanele` (FPGA 2026) | Maps each learnable spline edge of a Kolmogorov-Arnold network to a lookup table, with quantization-aware training and pruning. | Primary model family of this project (OpenML and CERNBox models, `r2/rq1/RESULTS.md:7`). No claim is made about the authors' own deployment flow beyond what the abstract says. |
| `treelut` (FPGA 2025) | Gradient boosted decision trees implemented mainly in LUTs, with a quantization scheme and pipelining strategy. | Not evaluated. A tree ensemble also reduces to tables in LUTs, so the idea may transfer; nothing here tests it. |
| `hgqlut` (arXiv 2026) | LUT-aware training layers (LUT-Dense, LUT-Conv) reported as over 100 times faster to train, compiled to logic LUTs, with bit-exact verification of hybrid designs. | Concerns training speed. This project addresses the step after training: getting new tables onto the fabric. |
| `amigolut` (FPGA 2025) | Ensembles of small LUT-based networks so that resource use grows linearly with the number of models (workshop abstract of the same work, titled EnsembleLUT); the work exists under the name AmigoLUT. | An ensemble is several networks; each member could in principle be a template. Not evaluated. |
| `lutnet` (arXiv 2019) | Uses native FPGA LUTs as the inference operator of binarized networks, allowing heavier pruning. | Fixed-content design; no update path. |

## 2. Bitstream manipulation and reverse engineering

| Key | Does | Here |
|---|---|---|
| `jbits` (1999) | Java classes giving an API into the Xilinx bitstream, so look-up tables, routing and flip-flops can be set under software control; read back from hardware too. | Same idea (software edit of LUT contents in a bitstream) on a modern part; here the bit positions are learned from Vivado output rather than documented, and the writer also maintains ECC and CRC fields. XC4000/Virtex only in JBits. |
| `bitman` (DATE 2017) | Tool and API for generating and modifying bitstreams for partial reconfiguration; cutting and relocating modules, modifying primitives; vendor-tool independent; Virtex-6 through UltraScale+. | Closest tool in aim. Not evaluated against `bitpatch.py`; this project writes a complete, CRC-correct partial stream for one template and checks it byte for byte against Vivado. |
| `byteman` (FPT 2022) | Open-source bitstream manipulation framework for Series 7, UltraScale and UltraScale+ (assemble, blank, merge, change data). | Not evaluated. It lists Alveo parts in its README; whether it can set LUT INIT bits and fix ECC/CRC for this kernel was not tested here. |
| `bil` (FPL 2012) | Library and tool chain that reverses Xilinx bitstreams to XDL; documentation states only inter-tile PIPs are recovered. | Reverse direction (bitstream to netlist). This project needs only the map from INIT bits to frame bits. |
| `rapidwright` (FCCM 2018) | Framework reading and writing Vivado checkpoints (DCP) for custom implementations and pre-implemented modules. | Works at checkpoint level, so Vivado is still used for the bitstream. The R1 patch path (set INIT in a checkpoint, write the partial bitstream) is of this kind; `bitpatch.py` removes Vivado from the update. RapidWright was not used. |
| `prjxray` (repo) | Documents the bitstream format of Xilinx 7-series (focus Artix-7 50T). | 7-series only; not xcu50. |
| `prjuray` (repo) | Documents UltraScale, UltraScale+ and Zynq UltraScale+ bitstreams; initial targets are Kintex UltraScale(+) and ZU3EG parts. | The README names no xcu50; R2 found no xcu50, VU35P or VU37P in the repository or its database (`r2/bitmap/RESULTS.md:28-29`), so the map for xcu50 was learned from Vivado runs. |
| `icestorm`, `trellis` (repos) | Document bitstream formats of Lattice iCE40 and ECP5, with open tool flows (Trellis with Yosys and nextpnr). | Different vendor; shown as the precedent for open bitstream flows. |

## 3. Partial reconfiguration

| Key | Does | Here |
|---|---|---|
| `ug909` (AMD, 2026.1) | Describes Dynamic Function eXchange: reconfiguring modules in an active design; supported families include UltraScale+ and Versal. | The kernel partition on the U50 is replaced as a whole by the loaded xclbin. Updates here change only table bits of one fixed implementation, with no module rebuild. |
| `xapp290` (AMD, 2007) | Application note titled "Difference Based Partial Reconfiguration". Only title, version and date were retrievable; the body was not. | No claim about its content is made. This project wrote one Vivado difference bitstream (`-reference_bitfile`, 2.2 to 2.4 MB, not loaded on a card, `r2/bitmap/RESULTS.md:195,197`). |
| `goren2013` (IDT 2013) | Title: difference-based dynamic partial self reconfiguration for large differences. Only the record was retrievable. | Not evaluated. Track E tests a Vivado-free difference stream; its result is `pending E`. |
| `papadimitriou2011` (TRETS 2011) | Survey and cost model of PR performance from ICAP experiments; reports that reconfiguration time cannot be ignored even for small bitstreams. | Older devices and an ICAP path. Load times in this project (3.5 s per xclbin on the U50 through the course gate, `r2/bitmap/RESULTS.md:167`) are those of a gated flow, not an ICAP measurement, and are not comparable with that model. |
| `vipin2018` (ACM CSUR 2018) | Survey of FPGA dynamic and partial reconfiguration: architectures, device features, design flows, applications. | Background only. |

## 4. Runtime-writable LUTs

| Key | Does | Here |
|---|---|---|
| `ug974_cfglut5` (AMD) | CFGLUT5: 5-input LUT whose function is shifted in serially through CDI, chainable via CDO; UltraScale and UltraScale+; occupies one of the LUT6 sites of a SLICEM. | Track D tests it. Its 5-input limit means a k = 6 table needs two of them; D result is `pending D`. |
| `am005_lutram` (AMD, Versal manual) | LUTRAM: a LUT configured as 32- or 64-bit RAM with write enable; SLICEM context. | Cited for the concept only, as the Versal manual was the fetched page. Track D tests it on xcu50; `pending D`. |
| `swierczynski2015` (FCCM 2015) | Dynamic obfuscation of AES S-boxes: crucial parts of the primitive are configured after load, using CFGLUT5 elements. | Same primitive, used to hide logic. This project uses runtime-writable tables to change the model. |
| `roy2015` (ePrint, SPACE 2015) | Studies reconfigurable LUTs for countermeasures and for Trojan insertion. | Security view of the same primitive; not related to model updates. |
| `dyrecmul` (TRETS 2024) | Approximate multiplier for machine-learning workloads built from dynamically reconfigurable LUT primitives on AMD-Xilinx parts; 64 percent fewer LUTs for signed multiplication in the abstract. | Uses reconfigurable LUTs for arithmetic inside a network. No LUT-network table update is reported in the abstract. |

Not found: no paper using LUTRAM or CFGLUT5 to update the tables of a LUT-based neural network was found (see section 6).

## 5. Updating models in deployment

| Key | Does | Here |
|---|---|---|
| `kanonline` (ICML 2026) | Fixed-point online training of Kolmogorov-Arnold networks on FPGAs, with sparse spline-based updates; reported as sub-microsecond model-free online learning. | Learns on the device. This project trains off-device and changes the deployed tables; RQ3 (R2) found a small gain from updating on BTC and ETH and none on SOL (`CProj_research.md:534`), so the case for frequent updates is itself limited. |
| `hls4ml` (JINST 2018) | Package that turns neural networks into FPGA firmware for trigger and data acquisition; about 100 ns latency in the case study. | Fixed firmware per model; the update path is a rebuild. |
| `cmsl1ad` (ICHEP 2024) | Autoencoder for anomaly detection in the CMS Global Trigger test crate during Run 3, within a 50 ns decision window. | Shows deployed low-latency networks in trigger firmware. The abstract says nothing on how models are updated; no claim about update practice is made. |

## 6. Not found, not supported, or not retrieved

| Item | Status |
|---|---|
| A Level-1 trigger source describing how deployed network firmware is updated or retrained | Not found. Search returned design and deployment papers (`hls4ml`, `cmsl1ad`) only. No update-practice claim is made. |
| Continual or online learning on FPGAs with LUT-network table updates | Not found as such. Only `kanonline` (KAN, on-device) was verified. |
| LUTRAM or CFGLUT5 used for neural-network tables | Not found. `dyrecmul` is the nearest verified work (multipliers). |
| Use of CFGLUT5 in an FIR filter with run-time coefficients | Appeared in a search snippet; the page (ResearchGate) was not fetched, so it is not cited. |
| Content of XAPP290 | Page fetched, PDF body not retrievable; only title, version and date are used. |
| Dyer, Plessl, Platzner (FPL 2002, "Partially reconfigurable cores for Xilinx Virtex") | Search snippet suggests it is not about difference-based reconfiguration; not fetched, not cited. |
| NeuraLUT-Assemble, HGQ (2405.00645), LUTMUL (2411.11852), the survey 2506.07367 | Seen in search results only; not fetched as primary pages, not cited. The survey page was fetched and does not mention AmigoLUT. |
| "AmigoLUT" | Exists: FPGA '25, DOI 10.1145/3706628.3708874 (Crossref), repository KastnerRG/amigolut. |
| prjuray coverage of xcu50 | Not covered according to `r2/bitmap/RESULTS.md:28-29`; the README fetched on 2026-11-01 names Kintex and Zynq parts only. |
| Publisher pages | dl.acm.org returned HTTP 403 for AmigoLUT, and escholarship.org gave no readable content; Crossref and the GitHub README were used instead. dblp was blocked by a bot check. |

## 7. Claims ledger

| Claim | Evidence |
|---|---|
| 32 entries were checked; 30 have a fetched primary or record page, 2 (`xapp290`, `goren2013`) only a record | `refs_checked.csv`, column `verified_fields` |
| The JBits venue is not stated on the paper | `refs_checked.csv` row `jbits` |
| prjuray does not name xcu50 | https://github.com/f4pga/prjuray (README, fetched 2026-11-01); `r2/bitmap/RESULTS.md:28-29` |
| Project numbers cited in this file | `compare.md` and `amortise.py` carry file and line for each |
