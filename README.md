# Fast-updatable LUT neural networks on an FPGA

A LUT neural network stores each neuron as a truth table in FPGA look-up tables, so a new model normally means a new synthesis, placement and routing run. This repository builds a content-independent **template** once and then updates a model by rewriting only the contents of the LUT6 cells, first through Vivado and then with a Python bitstream writer that needs no Vivado. All hardware results are from an AMD Alveo U50 (`xcu50`) with Vivado 2025.1.

Status: complete, November 2026. Authors: G Sai Abhishek, Harshil Singh.

```mermaid
flowchart LR
  subgraph conv["Conventional flow: repeated for every model"]
    direction LR
    m1["trained model"] --> s1["synthesis"] --> p1["place and route"] --> b1["bitstream"] --> l1["load on card"]
  end
  subgraph tmpl["Template flow"]
    direction LR
    t0["template with dense random tables"] --> t1["synthesis, place and route (once)"] --> t2["routed template and bitstream map"]
    m2["each new model"] --> i2["new LUT6 INIT values"] --> bp["bitpatch.py"] --> l2["load on card"]
    t2 --> bp
  end
```

## Headline results

| Question | Result | Detail |
|---|---|---|
| Is an INIT-only update exact? | 0 mismatches in 65,536 outputs in each of 13 card runs | [REPORT 3](REPORT.md#3-rq0-exactness-of-init-only-patching) |
| How long does an update take? | `bitpatch.py` 2 to 8 s, against about 9 min for the Vivado patch path and 50 to 90 min for a full build | [REPORT 4.1 to 4.4](REPORT.md#4-update-mechanisms) |
| Can only the changed frames be loaded? | A 0.76 MB difference bitstream loads on the card | [REPORT 4.5, 4.9](REPORT.md#45-bitdiffpy-vivado-free-difference-bitstream) |
| What does updatability cost? | The template uses 1.00 to 1.42 times the LUTs of a normal build (tables of up to 12 input bits) | [REPORT 5](REPORT.md#5-rq1-cost-of-updatability) |
| How do runtime-writable LUTs compare? | LUTRAM rewrites in 0.34 ms on the card, but needs 1.21 to 1.33 times the template's LUTs and holds about 2.3 times less table data per device | [REPORT 4.8](REPORT.md#48-runtime-writable-baselines-lutram-ram64m8-cfglut5) |
| When does the template pay off? | From the 4th model (OpenML kernel) | [REPORT 4.12](REPORT.md#412-amortisation-when-does-the-template-path-pay) |
| Does updating help on drifting cryptocurrency data? | Small gains: best +0.0073 MCC at hourly updates (BTC), none below 6 h intervals | [REPORT 6.1, 6.2](REPORT.md#6-rq3-does-frequent-updating-help-on-drifting-data) |
| Does updating help on network traffic? | Over 2022 a frozen classifier loses 0.25 balanced accuracy and retraining recovers it; three weeks show no drift | [REPORT 6.3](REPORT.md#63-network-traffic-cesnet-quic22-and-cesnet-tls-year22) |
| Future work | Template-aware training (RQ2); an application that needs updates within seconds (the traffic drift appears over months) | [REPORT 8](REPORT.md#8-limitations-and-future-work) |

The full report with every number linked to its evidence file is [REPORT.md](REPORT.md); each conclusion with its derivation, evidence and caveats is in [CONCLUSIONS.md](CONCLUSIONS.md); environment, selftests and reruns are in [REPRODUCE.md](REPRODUCE.md).

## Terms

| Term | Meaning |
|---|---|
| LUT6, INIT | The six-input look-up table of the FPGA and its 64-bit truth table (the `INIT` property), which is what an update rewrites |
| template | A placed and routed design in which every table input is wired and every table LUT6 can hold any contents |
| xclbin | The container that the XRT runtime loads onto the card; it holds the bitstream of the user region |
| OpenML, CERNBox | The two pretrained KANELE jet-substructure kernels used on the card (781 and 5,416 table LUT6) |
| L | The large PolyLUT-style model with 45,632 table LUT6 |
| k | Number of input bits of a table (table width) |
| MCC | Multi-class Matthews correlation coefficient (0 is chance, 1 is perfect) |
| balanced accuracy | Mean of the per-class recalls |

## Repository map

```
README.md  REPORT.md  CONCLUSIONS.md  REPRODUCE.md  LICENSE
template/    content-independent template generator, Vivado INIT-patch flow, first feasibility logs (template/results), gen_* inputs
hw/          U50 card kernel wrapper, HLS movers, link/pack/patch/sim scripts, card outputs (hw/results); hw/checkpoint1 = first card run
bitpatch/    bitpatch.py, bitdiff.py, bitstream parsers, learned maps (maps/), large model L (L/), held-out checks, card folders and logs (results/)
families/    cost study across LUT-network families
  simplified/  KANELE and minimal PolyLUT/NeuraLUT/DWN-style models, 16-model cost study, clean link timings (c5/)
  faithful/    ports of the official PolyLUT/NeuraLUT/DWN code, 8-model cost study, trained large model L (L/)
baselines/   other ways to update a model
  lutram_cfglut5/  LUTRAM (RAM64M8, inferred) and CFGLUT5 variants, capacity, card kernel
  byteman/         byteman/bitman comparison with bitpatch.py
  amortise.py      total time to deploy N models
drift/       RQ3
  pilot_trades/  incomplete trade data, inconclusive
  klines/        complete Binance 1 s data
  cesnet/        network traffic, CESNET-QUIC22 (results_quic22/, logs_quic22/) and CESNET-TLS-Year22 (results_tls/, logs_tls/)
related/     refs.bib and refs_checked.csv (verified references)
reports/     dated progress reports (PDF and LaTeX source) and the original project proposal
slides/      presentation (Beamer)
```

Each component keeps its raw evidence in its own `results/` or `logs/` directory. Cluster-only artifacts (template bitstreams, xclbins, routed checkpoints) are listed with sha256 in [REPRODUCE.md](REPRODUCE.md); `*.bit`, `*.bin` and `*.dcp` are git-ignored.

## Quick start

The checks below run with `/usr/bin/python3.12`. `amortise.py` needs only the standard library (matplotlib, if present, redraws the plot); the other checks need numpy, and the model and drift checks also need torch (the drift checks pandas as well). The LUTRAM selftest of the R2 models needs the IR files in `~/rq1_work/ir`. Template bitstreams are not in the repository, so the bitstream tools need files from the cluster ([REPRODUCE.md](REPRODUCE.md)).

```
python3.12 baselines/amortise.py                          # amortisation table and self-check
python3.12 bitpatch/mkarch.py --check                     # architecture L hash
cd baselines/lutram_cfglut5 && python3.12 selftest.py poly_w6 dwn_md1 L poly_w12
cd families/faithful && python3.12 -P selftest.py
cd drift/klines && python3.12 feat.py --selftest && python3.12 walk.py --selftest
cd drift/cesnet && python3.12 prep.py --selftest && python3.12 fetch.py --selftest
```

## Licence

The code and documents of this repository are released under the MIT licence ([LICENSE](LICENSE)), except for the third-party parts listed below.

## Third-party code

Parts derived from other projects remain subject to the licence of the upstream project.

| Upstream project | Licence | Derived parts in this repository |
|---|---|---|
| KANELE (github.com/duchstf/KANELE) | MIT | `template/gen_openml/orig/`, `template/gen_cernbox/orig/` (KANELE firmware generated from the pretrained models: VHDL and table files); the template sources in `template/gen_*/tmpl*/`, generated from them by `template/gen_kanele.py`, keep KANELE's adders and quantisers |
| PolyLUT (github.com/MartaAndronic/PolyLUT) | Apache-2.0 | ports in `families/faithful/qnn.py`, `train.py`, `data.py` |
| NeuraLUT (github.com/MartaAndronic/NeuraLUT) | Apache-2.0 | ports in `families/faithful/qnn.py`, `train.py`, `data.py` |
| DWN (github.com/alanbacellar/DWN) | MIT | port in `families/faithful/dwn.py` |
| Brevitas (github.com/Xilinx/brevitas) | BSD-3-Clause | quantisers re-implemented in `families/faithful/qnn.py` |

byteman is built and invoked from its own repository; no byteman source is in this tree. The CESNET datasets (CC BY 4.0) and the Binance data are not redistributed; the repository holds only derived statistics.

## Citation

```
@misc{fastlutnn2026,
  title  = {Fast-updatable {LUT} neural networks on an {FPGA}},
  author = {G Sai Abhishek and Harshil Singh},
  year   = {2026},
  note   = {Research code and technical report},
  url    = {https://github.com/Abhi-1122/fpga_project}
}
```
