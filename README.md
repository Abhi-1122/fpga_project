# Fast-updatable LUT neural networks on an FPGA

A LUT neural network stores each neuron as a truth table in FPGA look-up tables, so in the standard flow each new model needs a new synthesis, placement and routing run. This repository builds a content-independent **template** once and then updates a model by rewriting only the contents of the LUT6 cells, first through Vivado and then with a Python bitstream writer that needs no Vivado. All hardware results are from an AMD Alveo U50 (`xcu50`) with Vivado 2025.1.

Authors: G Sai Abhishek, Harshil Singh.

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
| Why not keep the tables in block RAM? | One block RAM per table meets 300 MHz with almost no LUTs; at the highest clock each design reaches, inference takes 1.4 to 2.7 times as long as in the template | [REPORT 4.8](REPORT.md#48-runtime-writable-baselines-lutram-ram64m8-cfglut5) |
| Does an update have to rewrite the whole model? | After a year of drift, retraining 20% of the neurons recovers 57 to 84% of the lost accuracy; choosing them by the configuration frames they occupy cuts the frames rewritten from 2,550 to 972 of 3,504 | [REPORT 6.2](REPORT.md#62-partial-updates-after-drift) |
| Where does an update land on the chip? | Heat maps of the configuration frames each update rewrites | [REPORT 4.13](REPORT.md#413-where-an-update-lands-in-the-configuration-memory) |
| Does the template help outside neural networks? | A 64-signature string matcher built five ways: the template keeps 300 MHz at 8 to 64 bytes per cycle and updates by rewriting LUT contents, LUTRAM and block RAM lose clock as the matcher widens, and compiled-in signatures are smaller but need a build per change | [REPORT 4.14](REPORT.md#414-a-non-neural-workload-fixed-string-signature-matching) |
| When does the template pay off? | From the 4th model (OpenML kernel) | [REPORT 4.12](REPORT.md#412-amortisation-when-does-the-template-path-pay) |
| Does updating help on drifting data? | On network traffic, over 2022 a frozen classifier loses 0.25 balanced accuracy and retraining recovers it, and three weeks show no drift; a retraining test on cryptocurrency price data gave small gains only (BTC +0.0073 in Matthews correlation coefficient at hourly updates) | [REPORT 6](REPORT.md#6-rq3-does-updating-help-on-drifting-data-network-traffic) |
| Future work | Template-aware training (RQ2); an application that needs updates within seconds (the traffic drift appears over months) | [REPORT 8](REPORT.md#8-limitations-and-future-work) |

[REPORT.md](REPORT.md) is the full report, with every number linked to its evidence file. [CONCLUSIONS.md](CONCLUSIONS.md) gives each conclusion with its derivation, evidence and caveats, and [REPRODUCE.md](REPRODUCE.md) covers environment, selftests and reruns.

## Terms

| Term | Meaning |
|---|---|
| LUT6, INIT | The six-input look-up table of the FPGA and its 64-bit truth table (the `INIT` property), the bits an update rewrites |
| template | A placed and routed design in which every table input is wired and every table LUT6 can hold any contents |
| xclbin | The container that the XRT runtime loads onto the card; it holds the bitstream of the user region |
| OpenML, CERNBox | The two pretrained KANELE jet-substructure kernels used on the card (781 and 5,416 table LUT6) |
| L | The large PolyLUT-style model with 45,632 table LUT6 |
| k | Number of input bits of a table (table width) |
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
  cesnet/        network traffic, CESNET-QUIC22 (results_quic22/, logs_quic22/) and CESNET-TLS-Year22 (results_tls/, logs_tls/)
related/     refs.bib and refs_checked.csv (verified references)
reports/     final report (PDF and LaTeX source), the 31 October progress report and the original project proposal
slides/      presentation (Beamer)
```

Every script is listed with its purpose in [REPORT Appendix D](REPORT.md#appendix-d-scripts). Each component keeps its raw evidence in its own `results/` or `logs/` directory. Cluster-only artifacts (template bitstreams, xclbins, routed checkpoints) are listed with sha256 in [REPRODUCE.md](REPRODUCE.md); `*.bit`, `*.bin` and `*.dcp` are git-ignored.

## Quick start

The checks below run with `/usr/bin/python3.12`. `amortise.py` needs only the standard library (matplotlib, if present, redraws the plot); the other checks need numpy, the model checks also torch and the drift check pandas. The LUTRAM selftest of the R2 models needs the IR files in `~/rq1_work/ir`. Template bitstreams are not in the repository, so the bitstream tools need files from the cluster ([REPRODUCE.md](REPRODUCE.md)).

```
python3.12 baselines/amortise.py                          # amortisation table and self-check
python3.12 bitpatch/mkarch.py --check                     # architecture L hash
cd baselines/lutram_cfglut5 && python3.12 selftest.py poly_w6 dwn_md1 L poly_w12
cd families/faithful && python3.12 -P selftest.py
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

byteman is built and invoked from its own repository; no byteman source is in this tree. The CESNET datasets (CC BY 4.0) are not redistributed; the repository holds only derived statistics.
