# Partial table update after drift (CESNET-TLS-Year22, poly_L, L template)

Question: after drift, does fine-tuning only a subset of the network's tables recover most of the lost accuracy, and does the partial update give a smaller bitstream update than a full model change?

Result figure: `partial_update.png`. Data: `results.csv` (every seed and run), `results_mean.csv` (mean, min, max over 3 seeds).

## Setup

- Architecture: `poly_L` (PolyLUT-style, wiring seed 11, the architecture of the routed L template; `train.py` and `finetune.py` check `arch.json`). 453 neurons are defined, 236 are live after `ir.prune`: 156 + 57 + 18 + 5, i.e. 231 neurons x 192 LUT6 + 5 output neurons x 256 = 45,632 LUT6 cells. Fractions are fractions of the 236 live neurons (dead neurons have no cells).
- Start point: the stored January model `Lcompat_poly_L_20220111` (stale on the December test split: balanced accuracy 0.8247). Data: December day 20221206, train split for fine-tuning, validation split for checkpoint choice (best validation accuracy, as `train.py`), test split read once per final model (5,071 flows). Reference: the from-scratch December model `Lcompat_poly_L_20221206` (0.9311 on the same split; recomputed here, equals `acc_matrix.csv`).
- Trainable: weights W and bias b of the polynomial of the chosen neurons, and the BatchNorm weight and bias of the chosen neurons. Frozen: everything else, including the per-layer quantiser scales (one scalar per layer, shared by all neurons of the layer and by the tables of the next layer), the output scale and bias, the input quantiser and all parameters of unchosen neurons. The network runs in eval mode during fine-tuning (BatchNorm running statistics fixed), so the forward pass equals the deployed integer model up to rounding. Gradients of unchosen rows are zeroed and AdamW has weight decay 0, so frozen rows stay bit-identical.
- Assertion (in `finetune.py`, passes for every fine-tuned model of the three seeds): after export, every LUT cell whose INIT differs from the January patch file belongs to a chosen neuron. Also asserted: the re-exported January model equals the stored January tables; wiring hash equals `bitpatch/L/arch.json`; cell names and order equal the template's `patch_Brand.txt`.
- Budget: 30 epochs, AdamW lr 1e-3, betas (0.5, 0.999), cosine warm restarts per batch with T_0 = 3 epochs, batch 1024. Three seeds: 1697, 1698, 1699 (seed 0 = 1697 is the single-seed experiment; seeds 1 and 2 change batch order and the random orders of the `random` and `layer` strategies). The `importance` and `frame` orders are deterministic.
- Accuracy: balanced accuracy (mean per-class recall) of the integer golden model (`ir.py`) on the December test split. `bal_acc_lo/hi` in `results.csv` are 95% stratified-bootstrap intervals over test flows (flow sampling only, 1,000 resamples; they do not contain training variation).
- Strategies (neuron sets are nested over the fractions 1, 2, 5, 10, 20, 35, 50, 75, 100%): `random` (permutation), `layer` (output layer first, then layers backwards, random inside a layer), `importance` (L2 norm of the gradient of the December training loss w.r.t. W row, b, BN weight, BN bias of the neuron, computed once on the January model, largest first), `frame` (greedy: importance divided by 1 + number of configuration frames the neuron would add to the frames already touched by the chosen set; frames of a neuron = frames of all 64 INIT bits of all its cells, from `maps/L.npz`). `unrestricted` = fine-tune all parameters (scales, BN statistics in train mode) for the same 30 epochs, reference for "everything may change".

## Update size

All sizes are for an update from the January model that is already on the chip.

- `cells_changed`: LUT cells whose INIT differs from the January patch file. `bits_changed`: INIT bits that differ.
- `frames_changed`: configuration frames whose data differ between the January-patched and the new patched bitstream. Computed with the functions of `bitpatch/bitdiff.py` (`changed_frames`: INIT delta -> mapped data bits -> ECC lanes), for the January model and for the new model, both relative to the template; a frame is counted when its content differs between the two.
- `diff_bytes`: size of a real difference bitstream written by `bitdiff.build_payload` / `bitpatch.build_output` that holds exactly those frames (padding blocks of `maps/L.pads.json`, CRC check words recomputed, header recomputed). `frame_bytes` = `frames_changed` x 372 B. The fixed part (header, command skeleton, padding blocks) is 656,000 B (row `none_0.00` of `results.csv`: a diff with no frame); a diff with every frame the L model touches is 2,075,144 B.
- `bitdiff.py` itself takes only the template as base (map checks the template sha256), and `bitpatch.py` cannot write the January model as a full bitstream (`NotImplementedError: FAR of rank 34967 unknown`; the December model fails with `patched frame may change class in section 1`; the same errors occur for the partial models). The update from January was therefore built from the template with the same `bitdiff.py` functions: frames of January and frames of the new model are both derived from the template, and the frames that differ are written as plain frame runs. `bitdiff.py` needs `--anchors maps/t3.npz maps/cbt1.npz` for frame addresses of this model (as the cluster timing script does); with them all 3,504 LUT frames have a certified address.
- Check (`checked` column, True for all 114 rows with a non-empty diff): the written diff is decoded back with `bitdiff.apply_diff` (independent frame decoder); the number of frames written equals `frames_changed`, every written frame whose content differs from the template equals the new model's frame, CRC check words (6) and header are consistent. No golden bitstream of the January model exists (Vivado was not run), and nothing was loaded on the card, so there is no end-to-end functional check of these diff files.

## Results (mean of 3 seeds; recovered = (acc - frozen) / (scratch - frozen), frozen 0.8247, scratch 0.9311)

| strategy | % neurons | cells changed | frames | diff KB | balanced acc | recovered |
|---|---|---|---|---|---|---|
| frozen January | 0 | 0 | 0 | 656 (fixed part) | 0.825 | 0.00 |
| frame-aware | 10 | 4,406 | 660 | 923 | 0.873 | 0.45 |
| frame-aware | 20 | 8,194 | 972 | 1,050 | 0.901 | 0.72 |
| frame-aware | 35 | 14,312 | 1,532 | 1,278 | 0.924 | 0.93 |
| frame-aware | 50 | 20,085 | 2,055 | 1,489 | 0.929 | 0.98 |
| importance | 5 | 2,333 | 1,116 | 1,112 | 0.869 | 0.42 |
| importance | 10 | 4,558 | 1,782 | 1,379 | 0.892 | 0.63 |
| importance | 20 | 8,458 | 2,550 | 1,695 | 0.914 | 0.84 |
| importance | 35 | 14,541 | 2,999 | 1,877 | 0.924 | 0.94 |
| importance | 50 | 20,538 | 3,235 | 1,969 | 0.932 | 1.01 |
| layer-wise | 20 | 8,629 | 2,550 | 1,693 | 0.900 | 0.71 |
| layer-wise | 50 | 20,712 | 3,252 | 1,974 | 0.923 | 0.93 |
| random | 20 | 8,234 | 2,854 | 1,817 | 0.886 | 0.57 |
| random | 50 | 20,215 | 3,397 | 2,034 | 0.920 | 0.89 |
| fine-tune all (restricted) | 100 | about 39,900 | about 3,502 | 2,075 | 0.937 to 0.941 | above 1 |
| fine-tune all parameters | 100 | 40,224 | 3,502 | 2,075 | 0.934 | 1.03 |
| from scratch December | 100 | 43,376 | 3,493 | 2,071 | 0.931 | 1.00 |

All other rows are in `results_mean.csv`.

## Findings and caveats

- Accuracy: fine-tuning 20% of the neurons recovers about 57% (random) to 84% (importance) of the lost balanced accuracy; 50% of the neurons recover 89 to 101% with every strategy, 35% recover 75 to 94%. Gradient importance is the best neuron ranking for accuracy at 2 to 20% (at 1%, 2 neurons, no strategy is above noise); random is the worst. Warm-start fine-tuning of all neurons (0.937 to 0.941) ends above the from-scratch model (0.931): the fine-tuned model gets 30 more epochs of training from a good start, so "above 1.0" is not a gain from drift adaptation alone.
- Update size: the number of cells changed is proportional to the number of neurons (about 170 to 190 cells changed per neuron retrained), but frames are not: the 64 INIT bits of a LUT lie in many frames and the cells of one neuron are spread over the die, so 5% of the neurons already touch about 1,100 of the 3,504 frames (importance, layer-wise, random: 31 to 37%), and 20% touch 73 to 82%. With these three strategies a partial update changes nearly as many frames as a full one once 35% or more of the neurons are retrained.
- Frame-aware selection is the only strategy that reduces the frames substantially (20% of the neurons: 972 frames, 28% of the full update, 1,050 KB against 2,071 KB; 10%: 660 frames) at some cost in accuracy (0.901 against 0.914 for importance at 20%; 0.873 against 0.892 at 10%). At equal accuracy it has the smallest update for accuracies up to about 0.93 (right panel). The greedy rule has no tuning parameter; no other frame-aware rule was tried.
- Difference-bitstream bytes: the fixed part (656 KB, mostly padding blocks copied from Vivado's own difference stream of the template) is about 32% of the full 2.07 MB diff and cannot be reduced by a smaller update in this tool. Half of the neurons by the frame-aware rule give 1,489 KB (72% of the full diff, 59% of the frames); the variable part alone is 833 KB against 1,415 KB for the from-scratch update.
- The January model and the new model are scored through the integer golden model; the accuracies are on one test split of 5,071 flows (balanced-accuracy 95% interval about +/- 0.008). Differences below about 0.01 between strategies at one fraction are within seed spread (band in the figure).
- One fine-tuning day (December), one start model (January), one architecture. Fractions refer to neurons (tables of one neuron), not to individual table entries.
- Constrained fine-tuning freezes quantiser scales and BatchNorm statistics; the unconstrained row shows the cost of this restriction is not visible at 100% (0.934 unconstrained against 0.937 to 0.941 restricted).
- The L template bitstream and `maps/L.npz` were used locally (template copied from `~/lutnn_r3/bitmap/work/tmpl_L.bit`, 32,987,176 B, sha256 `a0a857fc...` matches `REPRODUCE.md`; `maps/L.npz` sha256 `3943552e...`). No Slurm job and no FPGA run was needed (each diff takes about 1.5 s). The template copy is in `~/lutnn_L_local` (outside the repository).

## Files

- `finetune.py`, `update_size.py`, `make_report.py`: scripts (usage in each docstring). `importance.npz`: neuron importance scores (per layer, original neuron index).
- `patches/`: gzip of the patch files (45,632 lines each, cell order of the template's `patch_Brand.txt`) of seed 0 (seed 1697): `january`, `scratch` (from-scratch December) and `<strategy>_<fraction>` for `layer`, `importance`, `frame` at all fractions (`random_*` and `unrestricted_1.00` of every seed are in `~/cesnet_work/tls/partial_s<seed>/patches/`, uncompressed). `none_0.00` equals `january`.
- `diffs/`: three real difference bitstreams from January (gzip): `frame_0.10`, `importance_0.10`, `scratch`.
- `logs/`: training logs of the three seeds.

## Commands

```
cd drift/partial
# 1. fine-tuning (about 4 min per seed on the RTX 3070 Ti); needs ~/cesnet_work/tls (prepared data and models of drift/cesnet)
for s in 0 1 2; do
  python3.12 finetune.py --out ~/cesnet_work/tls/partial_s$s --seed $((1697+s)) --order-seed $s --epochs 30 --template-cells <patch_Brand.txt of the L template>
done
# 2. update sizes (about 1 to 3 min per seed; needs the L template bitstream, which is cluster-only)
for s in 0 1 2; do
  python3.12 update_size.py <tmpl_L.bit> --patches ~/cesnet_work/tls/partial_s$s/patches --out ~/cesnet_work/tls/partial_s$s/sizes.csv --workdir /tmp/partial_bits$s --check 100
done
# 3. results.csv, results_mean.csv, partial_update.png
python3.12 make_report.py
```
