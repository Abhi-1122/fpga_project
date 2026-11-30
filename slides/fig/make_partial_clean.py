#!/usr/bin/env python3
"""make_partial_clean.py: number-free version of the right panel of drift/partial/partial_update.png for the slides
(accuracy against difference-bitstream size per selection rule, from drift/partial/results_mean.csv)."""
import os, pandas as pd, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
H = os.path.dirname(os.path.abspath(__file__)); d = pd.read_csv(os.path.join(H, "..", "..", "drift", "partial", "results_mean.csv"))
fig, ax = plt.subplots(figsize=(6, 3.6), dpi=200)
for s, lab, c in (("frame", "frame-aware", "#0F766E"), ("importance", "gradient importance", "#D97706"), ("layer", "layer-wise", "#1B2A41"), ("random", "random", "#94A3B8")):
    x = d[d.strategy == s].sort_values("fraction"); ax.plot(x.diff_bytes / 1e3, x.bal_acc, "o-", color=c, label=lab, lw=2, ms=4)
ax.axhline(0.8247, ls="--", color="#BE123C", lw=1); ax.text(ax.get_xlim()[0], 0.8247, " frozen January model", va="bottom", color="#BE123C", fontsize=8)
ax.axhline(0.9311, ls=":", color="#1B2A41", lw=1); ax.text(ax.get_xlim()[0], 0.9311, " December model, full retrain", va="bottom", color="#1B2A41", fontsize=8)
ax.set_xlabel("size of the update sent to the chip"); ax.set_ylabel("accuracy on December traffic")
ax.set_xticklabels([]); ax.set_yticklabels([]); ax.tick_params(length=0); ax.legend(frameon=False, fontsize=8, loc="lower right")
for sp in ("top", "right"): ax.spines[sp].set_visible(False)
fig.tight_layout(); fig.savefig(os.path.join(H, "partial_clean.png"))
