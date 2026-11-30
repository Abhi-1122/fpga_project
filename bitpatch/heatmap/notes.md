# Configuration-frame heat maps (L template, xcu50)

Commands (python3.12, numpy + matplotlib; run from this directory)
- Frame table (once, needs the 33 MB template bitstream `~/lutnn_r3/bitmap/work/tmpl_L.bit`): `python3.12 lutframes.py tmpl_L.bit ../maps/L.npz` -> `L_lut_frames.csv`
- Figures: `./make_figures.sh <dir with patch_T.txt>` (cluster: `~/lutnn_r3/bitmap/gen`) -> `L_lut_frames*.png`, `L_full_update*.png` (+ `_clean`, `_zoom`), `L_full_update_frames.csv`
- Any update, two patch files: `python3.12 heatmap.py --base A.txt --new B.txt -o fig.png [--clean] [--what frames|bits] [--csv-out f.csv]`
  (no `--base` = template contents "Brand"; patch mode needs only `../maps/L.npz` and `L_lut_frames.csv`)
- Two bitstreams: `heatmap.py --base A.bit --new B.bit [--template tmpl_L.bit] -o fig.png`
- List of changed frame addresses: `heatmap.py --frames fars.txt -o fig.png` (line: `FAR [SLR [bits]]`)

FAR decoding: block[26:24] row[23:18] column[17:8] minor[7:0] (REPORT.md 4.7). Data: block 0 only, rows 0..2, columns 3..201, minors 0..11.
SLR: frame sections at the top level of the stream are the master SLR (SLR0; Vivado reports IS_MASTER=1 for SLR0 and the stream holds CMD START).
Frames inside the register-30 payloads are SLR1 (second stream with 4 frame sections; not parsed by bitpatch/bitdiff). All 2,920,448 INIT bits are mapped
to top-level frames, so SLR1 holds no table bit.

Numbers (L): 3,504 LUT-frame writes at 3,372 distinct addresses (132 addresses are written twice: SLICEM second copy, same cell data); 281 (row, column)
units x 12 minors; 107 columns; rows 0/1/2 = 1,284/1,104/984 frames; 3,035,392 physical table bits (2,920,448 logical).
Full update Brand -> T: 1,460,227 data bits flipped, 3,372 addresses = all LUT frames. Bitstream diff tmpl_L.bit vs L_T.bit: 3,504 frame writes differ
(= bitdiff's 3,504), all table-LUT frames; patch-mode and bitstream-mode CSVs are byte-identical.

Caveats
- Row orientation (FAR row 0 = bottom clock-region row of the SLR) is assumed, not verified. `probe.tcl`/`probe.sh`/`probe.py` (LUTs at known sites,
  difference bitstreams, decode to SLICE_X/Y -> row/column) were written to settle it; the Slurm job stayed queued and was cancelled, not run to completion.
- No cell -> site data exists for L (no routed checkpoint, cells_info.txt gone), so no placement overlay. Frame columns are FAR column indices, not SLICE_X.
- Bit counts are data bits; ECC bits are not counted. The 446-column grid is the width seen in the template; the used part is columns 0..201.
- Frames outside block 0 are counted, not drawn. SLR1 differences in bitstream mode only trigger a warning.
- geom.tcl/geom_xcu50.txt: Vivado device geometry (SLRs, clock regions, tile columns).
