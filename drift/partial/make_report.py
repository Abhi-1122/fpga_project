"""Merge accuracy rows (finetune.py) and update sizes (update_size.py) of the seed directories into results.csv and draw partial_update.png.
usage: python3.12 make_report.py [--work ~/cesnet_work/tls] [--seeds 0,1,2]
Reads <work>/partial_s<seed>/rows.csv and <work>/partial_s<seed>/sizes.csv; writes results.csv (one row per seed and run, plus reference rows),
results_mean.csv (mean, min, max over the seeds per strategy and fraction) and partial_update.png (curves = mean over the seeds, band = min to max)."""
import argparse, os, numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
H = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(); ap.add_argument("--work", default="~/cesnet_work/tls"); ap.add_argument("--seeds", default="0,1,2"); a = ap.parse_args()
W = os.path.expanduser(a.work); seeds = [int(s) for s in a.seeds.split(",")]; fr = []
for s in seeds:
    r = pd.read_csv(f"{W}/partial_s{s}/rows.csv"); z = pd.read_csv(f"{W}/partial_s{s}/sizes.csv"); r.insert(0, "seed", s)
    fr.append(r.merge(z.drop(columns=["cells_changed"]), on="name", how="left"))
df = pd.concat(fr, ignore_index=True)
frozen = df[df.name == "none_0.00"].bal_acc.mean(); scratch = df[df.name == "scratch"].bal_acc.mean()
df["recovered"] = (df.bal_acc - frozen) / (scratch - frozen)
df["diff_kb"] = df.diff_bytes / 1000
cols = ["seed", "strategy", "fraction", "neurons", "cells_changed", "bits_changed", "frames_changed", "frame_bytes", "diff_bytes", "bal_acc", "bal_acc_lo", "bal_acc_hi", "acc", "val_acc", "recovered", "best_epoch", "train_s", "cells_in_chosen", "checked", "diff_sha256", "name"]
df[cols].to_csv(H + "/results.csv", index=False, float_format="%.6g")
g = df.groupby(["strategy", "fraction"])
m = g.agg(neurons=("neurons", "first"), cells_changed=("cells_changed", "mean"), frames_changed=("frames_changed", "mean"), frames_min=("frames_changed", "min"), frames_max=("frames_changed", "max"),
          diff_bytes=("diff_bytes", "mean"), bal_acc=("bal_acc", "mean"), bal_acc_min=("bal_acc", "min"), bal_acc_max=("bal_acc", "max"), recovered=("recovered", "mean")).reset_index()
m.to_csv(H + "/results_mean.csv", index=False, float_format="%.6g")
print(m.to_string())
full = df[df.name == "scratch"].diff_bytes.mean() / 1000; fframes = df[df.name == "scratch"].frames_changed.mean(); empty = pd.read_csv(f"{W}/partial_s{seeds[0]}/sizes.csv").query("name=='empty'").diff_bytes.iloc[0] / 1000
col = dict(random="#7f7f7f", layer="#1f77b4", importance="#d95f02", frame="#2ca02c"); lab = dict(random="random", layer="layer-wise (output first)", importance="gradient importance", frame="frame-aware")
fig, ax = plt.subplots(1, 3, figsize=(16, 4.6))
for st in col:
    d = m[(m.strategy == st) & (m.fraction > 0)].sort_values("fraction"); x = d.fraction * 100
    ax[0].plot(x, d.bal_acc, "o-", color=col[st], label=lab[st], ms=4); ax[0].fill_between(x, d.bal_acc_min, d.bal_acc_max, color=col[st], alpha=0.15)
    ax[1].plot(x, d.frames_changed, "o-", color=col[st], ms=4); ax[1].fill_between(x, d.frames_min, d.frames_max, color=col[st], alpha=0.15)
    ax[2].plot(d.diff_bytes / 1000, d.bal_acc, "o-", color=col[st], ms=4)
for a_ in ax[:2]: a_.set_xscale("log"); a_.set_xlabel("neurons (tables) retrained, % of 236 live neurons"); a_.set_xticks([1, 2, 5, 10, 20, 50, 100]); a_.set_xticklabels(["1", "2", "5", "10", "20", "50", "100"])
ax[0].axhline(frozen, color="k", ls="--", lw=1); ax[0].text(1.0, frozen - 0.0045, "frozen January model", fontsize=8)
ax[0].axhline(scratch, color="k", ls=":", lw=1); ax[0].text(1.0, scratch + 0.002, "December model trained from scratch", fontsize=8)
ax[0].set_ylabel("balanced accuracy, December test split (integer model)"); ax[0].set_title("accuracy recovered"); ax[0].legend(loc="upper left", fontsize=8, bbox_to_anchor=(0.0, 0.88))
ax[1].axhline(fframes, color="k", ls=":", lw=1); ax[1].text(1.0, fframes * 0.93, "January to from-scratch December: %d frames" % round(fframes), fontsize=8)
ax[1].set_ylabel("configuration frames that change"); ax[1].set_title("update size (frames)")
ax[2].axvline(full, color="k", ls=":", lw=1); ax[2].axvline(empty, color="k", ls="--", lw=1)
ax[2].text(empty + 15, frozen + 0.01, "fixed part\nof a diff file", fontsize=8); ax[2].text(full - 15, frozen + 0.01, "full update", fontsize=8, ha="right")
ax[2].axhline(frozen, color="k", ls="--", lw=1); ax[2].axhline(scratch, color="k", ls=":", lw=1)
ax[2].set_xlabel("difference bitstream size, KB (from January)"); ax[2].set_ylabel("balanced accuracy"); ax[2].set_title("accuracy against update size")
for a_ in ax: a_.grid(alpha=0.25)
fig.suptitle("Partial update of CESNET-TLS poly_L after drift (January model, December data); curves: mean of %d seeds, band: min to max" % len(seeds), fontsize=10)
fig.tight_layout(); fig.savefig(H + "/partial_update.png", dpi=150)
