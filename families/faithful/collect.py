#!/usr/bin/env python3
"""collect.py [results dir]: results/<model>/* + results/train/*.json -> results/summary.csv, cost_vs_width.png (R2 points greyed). Copy of families/simplified/collect.py."""
import os, re, json, glob, csv, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
H = os.path.dirname(os.path.abspath(__file__))
RB = sys.argv[1] if len(sys.argv) > 1 else "results"
R = os.path.join(H, RB); TR = os.path.join(H, "results", "train")
R2 = os.path.join(H, "../simplified/results_pr/summary.csv")

def util(p):
    t = open(p).read(); g = lambda pat: int(re.search(pat, t).group(1)) if re.search(pat, t) else 0
    return dict(lut=g(r"\| CLB LUTs\s+\|\s+(\d+)"), ff=g(r"\| CLB Registers\s+\|\s+(\d+)"), f7=g(r"\| F7 Muxes\s+\|\s+(\d+)"),
                f8=g(r"\| F8 Muxes\s+\|\s+(\d+)"), carry=g(r"\| CARRY8\s+\|\s+(\d+)"), bram=g(r"\| Block RAM Tile\s+\|\s+(\d+)"), dsp=g(r"\| DSPs\s+\|\s+(\d+)"))

def slack(p):
    L = open(p).read().split("\n")
    for i, l in enumerate(L):
        if l.strip().startswith("WNS(ns)"):
            v = L[i + 2].split(); return float(v[0]), float(v[4])
    return None, None

def times(p):
    d = {}
    for l in open(p):
        m = re.match(r"TIMING (\w+) (\d+) ms", l)
        if m and m.group(1) in ("synth", "opt", "place", "route", "phys_opt"): d[m.group(1)] = int(m.group(2)) / 1000
    return d

def sim(p):
    out = []
    for l in open(p):
        m = re.search(r"vs (\S+): RESULT compared=(\d+) mismatches=(\d+)", l)
        if m: out.append((m.group(1), int(m.group(2)), int(m.group(3))))
    return out

# name -> (family, plot width, widths label, published reference)
META = {}
def meta_from_json(name):
    p = f"{TR}/{name}.json"
    return json.load(open(p)) if os.path.exists(p) else {}

rows = []
for d in sorted(glob.glob(f"{R}/*/")):
    name = os.path.basename(d.rstrip("/"))
    if name == "train" or name.endswith(".csv") or not os.path.exists(f"{d}/tr_util.rpt") or not os.path.exists(f"{d}/pa_util.rpt"): continue
    tr, pa, tp = util(f"{d}/tr_util.rpt"), util(f"{d}/pa_util.rpt"), util(f"{d}/tp_util.rpt")
    wtr, htr = slack(f"{d}/tr_timing.rpt"); wtp, htp = slack(f"{d}/tp_timing.rpt"); wpa, hpa = slack(f"{d}/pa_timing.rpt")
    st = times(f"{d}/tr_summary.txt"); sp = times(f"{d}/tp_summary.txt")
    s_tr, s_tp = sim(f"{d}/tr_sim.log"), sim(f"{d}/tp_sim.log"); s_pa = sim(f"{d}/pa_sim.log")
    pa_exp = [x for x in s_pa if x[0] == "exp.hex"][0]; pa_neg = [x for x in s_pa if x[0] == "exp_tmpl.hex"][0]
    j = meta_from_json(name)
    fam = {"poly": "polylut", "neura": "neuralut", "dwn": "dwn"}[j.get("kind", j.get("arch"))] if j else name
    r = dict(model=name, family=fam, width=(j["fan"] * j["bits_in"] if "fan" in j else 6), val_acc=j.get("val_acc_int"), test_acc=j.get("test_acc_int"),
             trained_lut=tr["lut"], template_lut=pa["lut"], lut_ratio=round(pa["lut"] / tr["lut"], 3),
             trained_ff=tr["ff"], template_ff=pa["ff"], trained_f7=tr["f7"], template_f7=pa["f7"], trained_f8=tr["f8"], template_f8=pa["f8"],
             trained_carry=tr["carry"], template_carry=pa["carry"], trained_bram=tr["bram"], template_bram=pa["bram"], trained_dsp=tr["dsp"], template_dsp=pa["dsp"],
             wns_trained=wtr, wns_template_prepatch=wtp, wns_template_patched=wpa, dwns=round(wpa - wtr, 3), whs_trained=htr, whs_template_patched=hpa,
             t_synth_tr=st.get("synth"), t_place_tr=st.get("place"), t_route_tr=st.get("route"), t_synth_tp=sp.get("synth"), t_place_tp=sp.get("place"), t_route_tp=sp.get("route"),
             sim_trained=f"{s_tr[0][2]}/{s_tr[0][1]}", sim_template_random=f"{s_tp[0][2]}/{s_tp[0][1]}", sim_patched=f"{pa_exp[2]}/{pa_exp[1]}", sim_negctl=f"{pa_neg[2]}/{pa_neg[1]}")
    rows.append(r)
if not rows: sys.exit("no results")
with open(f"{R}/summary.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(f"{len(rows)} models -> {R}/summary.csv")

# ---- cost curve (R2 points grey, R3 points coloured)
import csv as _csv
r2rows = list(_csv.DictReader(open(R2)))
def xw(r, off): return r["width"] + off
fam_off = {"poly": -.08, "polylut": -.08, "neura": .08, "neuralut": .08, "dwn": 0, "kanele": 0}
fig, ax = plt.subplots(1, 2, figsize=(11, 4))
for r in r2rows:
    x = (6.5 if r["model"] == "kan_openml" else 8 if r["model"] == "kan_cernbox" else int(r["width"])) + fam_off.get(r["family"], 0)
    ax[0].plot(x, float(r["lut_ratio"]), "o", color="lightgray", ms=6); ax[1].plot(x, float(r["dwns"]), "o", color="lightgray", ms=6)
ax[0].plot([], [], "o", color="lightgray", label="R2 models (minimal ports)")
fams = sorted({r["family"] for r in rows}); mk = dict(zip(fams, "osd^vP*"))
for r in rows:
    x = r["width"] + fam_off.get(r["family"], 0)
    ax[0].plot(x, r["lut_ratio"], mk[r["family"]], label=r["family"] + " (faithful)" if r["model"] == [q for q in rows if q["family"] == r["family"]][0]["model"] else None, ms=8, color="C" + str(fams.index(r["family"])))
    ax[0].annotate(r["model"], (x, r["lut_ratio"]), fontsize=6, xytext=(3, 3), textcoords="offset points")
    ax[1].plot(x, r["dwns"], mk[r["family"]], ms=8, color="C" + str(fams.index(r["family"])))
ax[0].plot([6, 8, 10, 12], [1.14, 1.33, 1.77, 2.85], "k--", label="R0 smooth tables (synthesis only, xcvu9p)")
ax[0].axhline(1, color="gray", lw=.5); ax[0].set_xlabel("table input width k (bits)"); ax[0].set_ylabel("template / trained CLB LUTs"); ax[0].legend(fontsize=7); ax[0].set_yscale("log")
ax[1].axhline(0, color="gray", lw=.5); ax[1].set_title("clock 3.333 ns (300 MHz)", fontsize=8); ax[1].set_xlabel("table input width k (bits)"); ax[1].set_ylabel("WNS(template patched) - WNS(trained), ns")
plt.tight_layout(); plt.savefig(f"{H}/cost_vs_width.png", dpi=130)
