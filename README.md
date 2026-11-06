# Fast-updatable LUT neural networks (FPGA course project)

A LUT neural network stores each neuron as a truth table in FPGA look-up tables, so a new model normally means a new synthesis, placement and routing run. This repository holds the experiments of a project that builds a content-independent **template** once and then updates a model by rewriting only the LUT contents, first through Vivado and then with Python tools that edit the bitstream. All hardware results are from an Alveo U50 (`xcu50`) and Vivado 2025.1.

Documents:

| File | Content |
|---|---|
| [REPORT.md](REPORT.md) | Full technical report: setup, methods, every result with a link to its evidence file, related work, limitations, deferred work. |
| [CONCLUSIONS.md](CONCLUSIONS.md) | Each conclusion, how it was reached, evidence, confidence and caveats. |
| [REPRODUCE.md](REPRODUCE.md) | Environment, selftests, cluster flow, card flow, cluster-only artifacts. |

## Headline results

| Question | Result | Detail |
|---|---|---|
| RQ0: is INIT-only patching exact? | Yes: 0 of 65,536 output mismatches in all 13 card runs; routes and placement unchanged; timing content-invariant with a dense template | REPORT 3 |
| Update time | Vivado patch path 8.7 to 9.0 min; Python `bitpatch.py` 2.1 to 3.3 s (OpenML, CERNBox) and 4.6 to 8.0 s (45,632-LUT6 model L), byte-identical to Vivado on 26 of 27 held-out sets; a full link takes 50 to 90 min | REPORT 4.1 to 4.4 |
| Difference bitstream | 0.76 MB loads on the card; swap 3.96 s to 2.39 s | REPORT 4.5, 4.9 |
| RQ1: cost of updatability | Template over trained LUTs: 1.00 to 1.02 (k = 6), 1.12 to 1.13 (k = 10), 1.16 to 1.42 (k = 12), L 1.29; no consistent timing penalty | REPORT 5 |
| Runtime-writable LUTs | RAM64M8 1.21 to 1.33x the template, CFGLUT5 about 2x; writes of 3 us to 1.4 ms; card rewrite 0.34 ms; about 2.3x less table capacity | REPORT 4.8 |
| Amortisation | Template path cheaper than per-model links from N = 4 models (OpenML) | REPORT 4.12 |
| RQ3: drift | Small gains on BTC and ETH (best +0.0073 MCC at 1 h), none on SOL, none below 6 h intervals; the earlier pilot is inconclusive | REPORT 6 |
| RQ2, end-to-end demo, motivation | Not done / open | REPORT 8 |

## Repository map

```
README.md  REPORT.md  CONCLUSIONS.md  REPRODUCE.md
template/    content-independent template generator, Vivado INIT-patch flow, first feasibility logs (template/results), gen_* inputs
hw/          U50 card kernel wrapper, HLS movers, link/pack/patch/sim scripts, gate outputs (hw/results); hw/checkpoint1 = first card run
bitpatch/    bitpatch.py, bitdiff.py, bitstream parsers, learned maps (maps/), large model L (L/), held-out checks, card folders and logs (results/)
families/    cost study across LUT-network families
  simplified/  KANELE and minimal PolyLUT/NeuraLUT/DWN-style models, 16-model cost study, clean link timings (c5/)
  faithful/    ports of the official PolyLUT/NeuraLUT/DWN code, 8-model cost study, trained large model L (L/)
baselines/   other ways to update a model
  lutram_cfglut5/  LUTRAM (RAM64M8, inferred) and CFGLUT5 variants, capacity, card kernel
  byteman/         byteman/bitman comparison with bitpatch.py
  amortise.py      total time to deploy N models
drift/       RQ3: pilot_trades/ (incomplete trade data, inconclusive), klines/ (complete 1 s data)
related/     refs.bib and refs_checked.csv (verified references)
reports/     interim report (6 Nov, PDF and LaTeX source), intermediate report (31 Oct) and the course project brief
slides/      presentation (Beamer)
```

Each component keeps its raw evidence in its own `results/` (or `logs/`) directory. Cluster-only artifacts (template bitstreams, xclbins, routed checkpoints) are listed with sha256 in [REPRODUCE.md](REPRODUCE.md); `*.bit`, `*.bin`, `*.dcp` are git-ignored.

## Quick start

Needs only `/usr/bin/python3.12` for the checks below (numpy, pandas and torch for the model and drift code). Template bitstreams are not in the repository, so the bitstream tools need them from the cluster ([REPRODUCE.md](REPRODUCE.md)).

```
python3.12 baselines/amortise.py                          # amortisation table and self-check
python3.12 bitpatch/mkarch.py --check                     # architecture L hash
cd baselines/lutram_cfglut5 && python3.12 selftest.py poly_w6 dwn_md1 L poly_w12
cd families/faithful && python3.12 -P selftest.py
cd drift/klines && python3.12 feat.py --selftest && python3.12 walk.py --selftest
```

Authors: G Sai Abhishek, Harshil Singh.
