#!/usr/bin/python3.12
"""G3: total time to deploy N models, three (plus one extra) strategies.

stdlib only for the numbers; matplotlib is used for the plot only if importable.
Every constant carries its source (file:line, repo-relative to the repo root).
Run: /usr/bin/python3.12 amortise.py   (writes amortise_table.txt and amortise.png here)
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))

# name: (seconds, source). None = not delivered yet ("not built for OpenML").
K = {
    # R2 C5, OpenML, one node, v++ -l wall time, rows t1,t2 / o1,o2 (h:mm:ss)
    "link_trad_s":  ((49*60+41 + 49*60+35) / 2, "families/simplified/c5/res/time_o1.txt, time_o2.txt (0:49:41, 0:49:35; mean)"),
    "link_tmpl_s":  ((53*60+35 + 53*60+3) / 2,  "families/simplified/c5/res/time_t1.txt, time_t2.txt (0:53:35, 0:53:03; mean)"),
    # R2 A: one-off map for the OpenML template t3 (28+4 Vivado write_bitstream runs)
    "map_s":        (8191.0, "bitpatch/results/vivado_session_t3.log (TIMING session_total 8,191 s; includes the difference-bitstream test)"),
    # R2 A5.3: bitpatch.py + xclbinutil, median of 5, read-back check on, t3
    "patch_s":      (3.165, "bitpatch/results/bp_time_cluster.log (t3, read-back check on, median of 5 total_s)"),
    # R2 card run, t3 to A: xclbin load on the U50
    "load_s":       (3.4732, "bitpatch/results/card/fpga-results-20261101-001410-53e4b18ca4b0349308525a6f56ebb83e/out/metrics.txt (3,473.2 ms); added to every strategy"),
    # R1 Vivado patch path, OpenML (extra row)
    "vivado_patch_s": (524.7, "hw/results/patch_t3A.log (R1 patch path: open 150.4 s, set INIT 0.8 s, write 373.0 s, xclbinutil 0.5 s)"),
    # runtime-writable (LUTRAM) variant: no OpenML LUTRAM link exists, so the row stays empty
    "lutram_link_s":  (None, "not built for OpenML"),
    "lutram_write_s": (None, "not built for OpenML"),
}
v = {k: x[0] for k, x in K.items()}
NS = [1, 10, 100, 1000]

def totals(n):
    """Seconds to deploy n models. None where an input is pending."""
    ld = v["load_s"]
    out = {
        "traditional": n * (v["link_trad_s"] + ld),
        "template+map+bitpatch": v["link_tmpl_s"] + v["map_s"] + n * (v["patch_s"] + ld),
        "template+Vivado patch (extra)": v["link_tmpl_s"] + n * (v["vivado_patch_s"] + ld),
    }
    if v["lutram_link_s"] is None or v["lutram_write_s"] is None:
        out["template+LUTRAM write"] = None
    else:
        out["template+LUTRAM write"] = v["lutram_link_s"] + n * (v["lutram_write_s"] + ld)
    return out

def breakeven(name):
    """Smallest n at which strategy `name` is no slower than traditional."""
    n = 1
    while totals(n)[name] > totals(n)["traditional"]:
        n += 1
        assert n < 10**6
    return n

def fmt(s):
    if s is None: return "not built for OpenML"
    return f"{s:.1f} s" if s < 600 else f"{s/3600:.2f} h" if s >= 7200 else f"{s/60:.1f} min"

def self_check():
    t1, t10, t1000 = totals(1), totals(10), totals(1000)
    # N=1: traditional is one link plus one load; template route pays link + map + patch
    assert abs(t1["traditional"] - (2978 + v["load_s"])) < 1e-6, t1["traditional"]
    assert abs(t1["template+map+bitpatch"] - (3199 + 8191 + 3.165 + v["load_s"])) < 1e-6
    assert t1["template+map+bitpatch"] > t1["traditional"]            # one model: map does not pay
    assert t1["template+Vivado patch (extra)"] > t1["traditional"]    # 8.7 min patch > 3.7 min link saving at N=1
    assert t1["template+LUTRAM write"] is None                        # D not delivered
    # crossovers (hand-computed: 11390 / (2978 - 3.165) = 3.83 -> 4 ; (3199 - 0) / (2978 - 524.7) = 1.30 -> 2)
    assert breakeven("template+map+bitpatch") == 4
    assert breakeven("template+Vivado patch (extra)") == 2
    # large N: bitpatch cost per model ~ patch+load, so total/N tends to 6.64 s
    assert abs(t1000["template+map+bitpatch"] / 1000 - 18.0282) < 1e-3, t1000["template+map+bitpatch"] / 1000
    assert t1000["template+map+bitpatch"] < t10["template+map+bitpatch"] * 100  # sub-linear in N
    # ordering at N=1000
    assert t1000["template+map+bitpatch"] < t1000["template+Vivado patch (extra)"] < t1000["traditional"]
    return True

def table():
    names = ["traditional", "template+map+bitpatch", "template+Vivado patch (extra)", "template+LUTRAM write"]
    rows = ["| Strategy | " + " | ".join(f"N = {n}" for n in NS) + " | Break-even N vs traditional |",
            "|---|" + "---|" * (len(NS) + 1)]
    for nm in names:
        be = "-" if nm == "traditional" else ("not built for OpenML" if totals(1)[nm] is None else str(breakeven(nm)))
        rows.append(f"| {nm} | " + " | ".join(fmt(totals(n)[nm]) for n in NS) + f" | {be} |")
    src = ["", "| Input | Value | Source |", "|---|---|---|"]
    for k, (val, s) in K.items():
        src.append(f"| {k} | {'not built for OpenML' if val is None else val} | {s} |")
    return "\n".join(rows + src)

def plot():
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as e:
        print("matplotlib not importable, plot skipped:", e); return
    ns = [1, 2, 4, 10, 30, 100, 300, 1000]
    fig, ax = plt.subplots(figsize=(6.4, 4))
    for nm, st in [("traditional", "-"), ("template+map+bitpatch", "-"),
                   ("template+Vivado patch (extra)", "--")]:
        ax.loglog(ns, [totals(n)[nm] / 3600 for n in ns], st, marker="o", ms=3, label=nm)
    ax.set_xlabel("models deployed, N"); ax.set_ylabel("total time (h)")
    ax.set_title("One build, N models (OpenML, xcu50; LUTRAM not built for OpenML)")
    ax.grid(True, which="both", alpha=.3); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(os.path.join(HERE, "amortise.png"), dpi=150)

if __name__ == "__main__":
    self_check()
    md = table()
    print(md)
    open(os.path.join(HERE, "amortise_table.txt"), "w").write(md + "\n")
    plot()
    print("self-check OK")
