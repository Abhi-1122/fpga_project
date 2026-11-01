#!/usr/bin/env python3
"""capacity.py: D5 from results/summary.csv (the L rows) and the R2 template numbers for L (results/Ltmpl_ref/tp_util.rpt).
Capacity = the largest number of table bits the whole xcu50 holds, extrapolating linearly from the L build of each kind:
  bits_max = min over resources r of  available_r / (used_r / table_bits)      resources: CLB LUTs (all kinds), LUT as Memory (LUTRAM, CFGLUT5 only).
Upper bound: whole device (OOC report), not the Vitis dynamic region; no routing/congestion limit; the mux logic grows with k in reality.
Writes results/capacity.csv and prints a table."""
import os, re, csv, sys
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.join(H, "results")
M = sys.argv[1] if len(sys.argv) > 1 else "L"          # model whose per-bit costs are extrapolated (L needs results/Ltmpl_ref; R2 models use r2_template_lut from summary.csv)
rows = {r["impl"]: r for r in csv.DictReader(open(f"{R}/summary.csv")) if r["model"] == M}
t = open(f"{R}/Ltmpl_ref/tp_util.rpt").read() if M == "L" else open(f"{R}/poly_w6_lutram/rw_util.rpt").read()   # t: only for the device totals when M != L
g = lambda pat: int(re.search(pat, t).group(1))
bits = int(next(iter(rows.values()))["table_bits"])
tmpl = dict(lut=g(r"\| CLB LUTs\s+\|\s+(\d+)") if M == "L" else int(next(iter(rows.values()))["r2_template_lut"]), lut_mem=0)
avail_lut, avail_mem = g(r"\| CLB LUTs\s+\|\s+\d+ \|\s+\d+ \|\s+\d+ \|\s+(\d+)"), g(r"\| LUT as Memory\s+\|\s+\d+ \|\s+\d+ \|\s+\d+ \|\s+(\d+)")
out = []
def U(i): return {k: int(rows[i][k]) for k in ("lut", "lut_mem")} if i in rows else None
for kind, u in (("template (LUT6 INIT)", tmpl), ("LUTRAM RAM64M8 (primary)", U("lutram8")), ("LUTRAM inferred (dual-port RAMD64E)", U("lutram")), ("CFGLUT5 (SRLC32E)", U("cfglut"))):
    if u is None: continue
    lim = {"CLB LUTs": avail_lut * bits / u["lut"]}
    if u["lut_mem"]: lim["LUT as Memory"] = avail_mem * bits / u["lut_mem"]
    bind = min(lim, key=lim.get)
    out.append(dict(model=M, kind=kind, L_lut=u["lut"], L_lut_mem=u["lut_mem"], L_table_bits=bits, lut_per_kbit=round(1000 * u["lut"] / bits, 2),
                    max_table_bits=int(lim[bind]), max_vs_L=round(lim[bind] / bits, 2), binding_resource=bind, avail_lut=avail_lut, avail_lut_mem=avail_mem))
w = csv.DictWriter(open(f"{R}/capacity_{M}.csv", "w", newline=""), fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
for o in out: print(o)
