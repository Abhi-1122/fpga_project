#!/usr/bin/env python3
"""tables.py: results/summary.csv -> markdown tables for RESULTS.md (main area/timing, D4, update time)."""
import csv, os, re
H = os.path.dirname(os.path.abspath(__file__))
rows = {(r["model"], r["impl"]): r for r in csv.DictReader(open(f"{H}/results/summary.csv"))}
LT = open(f"{H}/results/Ltmpl_ref/tp_util.rpt").read(); L_TMPL = int(re.search(r"\| CLB LUTs\s+\|\s+(\d+)", LT).group(1))
L_WNS = float(re.search(r"^WNS (\S+)", open(f"{H}/results/Ltmpl_ref/tp_summary.txt").read(), re.M).group(1))
models = ["poly_w6", "poly_w8", "poly_w10", "poly_w12", "poly_w12b3", "dwn_md1", "L"]
impls = [("lutram8", "LUTRAM RAM64M8 (primary)"), ("lutram", "LUTRAM inferred"), ("cfglut", "CFGLUT5")]
print("| model | impl | LUT | as logic | as memory | FF | F7 | F8 | SLICEM (CLBM) | WNS ns | place s | route s | R2 template LUT | x template | x trained | R2 template WNS ns |\n|" + "---|" * 16)
for m in models:
    for i, n in impls:
        r = rows.get((m, i))
        if not r: continue
        rt = r["r2_template_lut"]; xt = r['lut_vs_template']; xr = r['lut_vs_trained']; tw = r['r2_wns_template']
        if m == 'L': rt, xt, xr, tw = f'{L_TMPL} (Ltmpl_ref)', round(int(r['lut']) / L_TMPL, 3), 'n/a', L_WNS
        print(f"| {m} | {n} | {r['lut']} | {r['lut_logic']} | {r['lut_mem']} | {r['ff']} | {r['f7']} | {r['f8']} | {r['clbm']} | {r['wns']} | {float(r['t_place']):.0f} | {float(r['t_route']):.0f} | {rt} | {xt} | {xr} | {tw} |")
print("\n| model | impl | A vs golden A | A-loaded vs golden B (control) | B vs golden B | B-loaded vs golden A (control) |\n|---|---|---|---|---|---|")
for m in models:
    for i, n in impls:
        r = rows.get((m, i))
        if r and r["sim_A"]: print(f"| {m} | {n} | {r['sim_A']} | {r['sim_negctl_AonB']} | {r['sim_B']} | {r['sim_negctl_BonA']} |")
print("\n| model | impl | update cycles | write bus bits | us at 300 MHz | payload bytes |\n|---|---|---|---|---|---|")
for m in models:
    for i, n in impls:
        r = rows.get((m, i))
        if r: print(f"| {m} | {n} | {r['load_cycles']} | {r['write_bus_bits'] or ''} | {r['us_at_300MHz']} | {r['bytes_payload']} |")
