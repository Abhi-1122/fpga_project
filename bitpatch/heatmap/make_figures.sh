#!/bin/bash
# Regenerates the figures and per-frame CSVs in this directory.
# usage: make_figures.sh GEN_DIR     (GEN_DIR holds patch_T.txt, the trained-model INIT file; cluster: ~/lutnn_r3/bitmap/gen)
# L_lut_frames.csv (frame table) comes from lutframes.py and needs the template bitstream (see notes.md); it is kept in this directory.
set -e
cd "$(dirname "$0")"; GEN=${1:?GEN_DIR}
PY=${PY:-python3.12}
for c in "" "--clean"; do
  s=${c:+_clean}
  $PY heatmap.py $c -o L_lut_frames$s.png
  $PY heatmap.py $c --new $GEN/patch_T.txt --what bits -o L_full_update$s.png --csv-out L_full_update_frames.csv
  $PY heatmap.py $c --xlim 0 215 -o L_lut_frames_zoom$s.png
  $PY heatmap.py $c --xlim 0 215 --new $GEN/patch_T.txt --what bits -o L_full_update_zoom$s.png
done
