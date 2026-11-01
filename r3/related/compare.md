# Track G2: comparison of ways to change the contents of a deployed LUT-network kernel

Date: 2026-11-01. Device for all project measurements: Alveo U50 (xcu50), Vivado 2025.1, kernel at 300 MHz. Cells marked **(cited)** come from a fetched external page listed in `refs_checked.csv`; cells marked **(here)** come from repository files, given as file and line; "not evaluated" means the project holds no number and no source was fetched. D and E cells are `pending D` or `pending E` until `r3/rtw/RESULTS.md` and `r3/bitmap/RESULTS.md` exist.

## 1. Table

| Method | What changes per update | Update time | Toolchain at deployment | Timing closure per update | Area cost | Service interruption | Device support |
|---|---|---|---|---|---|---|---|
| Trained netlist, full rebuild | whole design, tables as constants | 49.7 min mean of two `v++ -l` links, OpenML (here: `r2/rq1/RESULTS.md:168,170`); excludes HLS (about 50 s) and packaging (about 1 min) (`r1/hw/RESULTS.md:86`) | yes (Vitis/Vivado) | yes, every build; WNS +0.054 ns at 300 MHz in the four R2 links (`r2/rq1/RESULTS.md:181`) | reference (1.00) | xclbin load 3.47 s measured for the patched t3 xclbin (`r2/bitmap/RESULTS.md:167`); same container type | any part supported by the flow; only xcu50 measured |
| DFX partial reconfiguration of a rebuilt module | one reconfigurable module, rebuilt and re-implemented | not evaluated (no DFX run in this project) | not evaluated; UG909 describes a Vivado flow (cited: `ug909`) | not evaluated | not evaluated | not evaluated; the module is swapped while the rest of the design stays active (cited: `ug909` one-line description) | UltraScale+ and Versal named in UG909 supported-features page (cited: `ug909`) |
| Vivado INIT patch (R1) | INIT of 781 (OpenML) or 5,416 (CERNBox) table LUT6 in a routed checkpoint, then a partial bitstream of the ULP | 524.7 s (8.7 min) OpenML, 541.4 s (9.0 min) CERNBox (here: `r1/hw/RESULTS.md:49`) | yes (Vivado, routed checkpoint of the template) | none: routing unchanged, 0 unrouted nets, WNS +0.055 ns equal to the link value (here: `r1/hw/RESULTS.md:52-53`) | template LUTs / trained LUTs: 1.00 to 1.33 over 16 models; k = 6: 1.00 to 1.02; k = 12: 1.16 to 1.30 (here: `r2/rq1/RESULTS.md:9`) | xclbin load 3.58 s for the patched CERNBox xclbin (here: `r1/hw/RESULTS.md:65`) | xcu50 only |
| `bitpatch.py` (R2) | INIT bits, ECC, both CRCs and `SW_CRC` of the ULP partial bitstream, written from the template bitstream and a learned map | 3.165 s (t3) and 3.323 s (cbt1), patch plus `xclbinutil`, median of 5, read-back check on; 2.088 s and 2.072 s without (here: `r2/bitmap/RESULTS.md:135-138`) | no Vivado; Python standard library and `xclbinutil`. One-off map per template: 28 to 30 Vivado runs, 2.3 h (t3) and 3.1 h (cbt1) (here: `r2/bitmap/RESULTS.md:146`) | none per update (same template, routing unchanged); byte-identical to a fresh Vivado write on 17 of 17 held-out sets (here: `r2/bitmap/RESULTS.md:7,11-12`) | same as the template column above | xclbin load 3.47 s (t3) and 3.57 s (cbt1), both PASS on the card with 0 mismatches (here: `r2/bitmap/RESULTS.md:167-168`) | xcu50 only; a map is tied to one routed template; prjuray does not cover xcu50 (here: `r2/bitmap/RESULTS.md:28,209`) |
| Difference bitstream (E2) | only the frames that differ from the template | Vivado-written `-reference_bitfile` stream: 223.7 s (t3), 285.6 s (cbt1), 2.18 and 2.41 MB (here: `r2/bitmap/RESULTS.md:195`); Vivado-free writer: pending E | Vivado for the R2 stream; pending E for the Vivado-free writer | none expected (same routing); not measured: pending E | same as template | pending E (the R2 stream was not loaded on a card, `r2/bitmap/RESULTS.md:197`) | pending E |
| LUTRAM (D) | table written through the write port of a LUT used as RAM | pending D | pending D | pending D | pending D | pending D | pending D (AM005 describes LUTRAM in the Versal manual only, cited: `am005_lutram`) |
| CFGLUT5 (D) | 32 bits shifted in serially per 5-input LUT | pending D (serial load of 32 bits per LUT, cited: `ug974_cfglut5`) | pending D | pending D | pending D (a 5-input function: a k = 6 table needs two, cited: `ug974_cfglut5`) | pending D | UltraScale and UltraScale+ (cited: `ug974_cfglut5`) |
| BRAM-based tables | not evaluated | not evaluated | not evaluated | not evaluated | not evaluated | not evaluated | not evaluated |

## 2. Reading the table

- Measured here and complete: rows 1, 3 and 4. The speed ratios between them are 49.7 min / 8.7 min = 5.7 for the Vivado patch (as stated in `r2/rq1/RESULTS.md:195`) and 2,978 s / 3.165 s = 941 for `bitpatch.py` (arithmetic on the two cited rows; the 2,978 s is the mean of 2,981 s and 2,975 s).
- The update time of `bitpatch.py` excludes the one-off map. `amortise.py` adds it back and finds where it pays off (4 models against traditional links on the figures above).
- Link times are single runs on a shared, loaded node (mean load 13.9, `r2/rq1/RESULTS.md:163,179`); the 5.7 ratio is therefore not a clean-room figure.
- The area figure applies only to the model widths measured in R2; no larger model has been built yet (Track E is building the large template).
- Rows 2 and 8 are listed because the plan asks for them. No DFX or BRAM-table build exists in this project, and no external timing source for them was fetched, so no number is given.

## 3. Claims ledger

| Claim | Evidence |
|---|---|
| 49.7 min traditional link, mean of 0:49:41 and 0:49:35 | `r2/rq1/RESULTS.md:168,170` |
| Patch path 524.7 s and 541.4 s | `r1/hw/RESULTS.md:49` |
| 3.165 s and 3.323 s with read-back check | `r2/bitmap/RESULTS.md:135,137` |
| 2.3 h and 3.1 h map cost | `r2/bitmap/RESULTS.md:146` |
| Load 3,473.2 ms and 3,571.7 ms | `r2/bitmap/RESULTS.md:167,168` |
| Difference bitstream 223.7 s and 285.6 s, not loaded on a card | `r2/bitmap/RESULTS.md:195,197` |
| Template/trained LUT ratio 1.00 to 1.33 | `r2/rq1/RESULTS.md:9` |
| 17 held-out sets byte-identical | `r2/bitmap/RESULTS.md:7,11,12` |
| prjuray does not cover xcu50 | `r2/bitmap/RESULTS.md:28` |
