#!/usr/bin/env python3
"""tables.py [dir]: copy of families/simplified/tables.py; results/summary.csv -> markdown tables (printed) for REPORT.md"""
import csv, os
import sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), sys.argv[1] if len(sys.argv) > 1 else "results")
rows = list(csv.DictReader(open(f"{R}/summary.csv")))
order = ["kan_openml", "kan_cernbox"] + sorted([r["model"] for r in rows if not r["model"].startswith("kan")], key=lambda m: (m.split("_")[0], m))
rows.sort(key=lambda r: order.index(r["model"]))
f = lambda x, d=3: "" if x in ("", None) else f"{float(x):.{d}f}"
print("| model | family | k | test acc % | trained LUT | template LUT | ratio | trained FF | template FF | WNS trained ns | WNS template (patched) ns | dWNS ns | sim mismatches (patched vs golden) |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for r in rows:
    acc = f"{100*float(r['test_acc']):.2f}" if r["test_acc"] else "n/a"
    print(f"| {r['model']} | {r['family']} | {r['width']} | {acc} | {r['trained_lut']} | {r['template_lut']} | {r['lut_ratio']} | {r['trained_ff']} | {r['template_ff']} | {r['wns_trained']} | {r['wns_template_patched']} | {r['dwns']} | {r['sim_patched']} |")
print()
print("| model | trained F7/F8/CARRY8 | template F7/F8/CARRY8 | BRAM/DSP (trained, template) | synth s (tr/tp) | place s (tr/tp) | route s (tr/tp) | sim: trained vs golden | sim: random template vs random golden | negative control (patched vs random golden) |")
print("|---|---|---|---|---|---|---|---|---|---|")
for r in rows:
    print(f"| {r['model']} | {r['trained_f7']}/{r['trained_f8']}/{r['trained_carry']} | {r['template_f7']}/{r['template_f8']}/{r['template_carry']} | {r['trained_bram']}/{r['trained_dsp']}, {r['template_bram']}/{r['template_dsp']} | {f(r['t_synth_tr'],0)}/{f(r['t_synth_tp'],0)} | {f(r['t_place_tr'],0)}/{f(r['t_place_tp'],0)} | {f(r['t_route_tr'],0)}/{f(r['t_route_tp'],0)} | {r['sim_trained']} | {r['sim_template_random']} | {r['sim_negctl']} |")
