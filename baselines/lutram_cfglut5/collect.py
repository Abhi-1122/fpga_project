#!/usr/bin/env python3
"""collect.py [results dir]: results/<model>_<impl>/* + models meta + R2 summary (families/simplified/results_pr/summary.csv) -> results/summary.csv.
Every number is parsed from a report/log file in the results directory; R2 columns come from families/simplified/results_pr/summary.csv."""
import os, re, csv, sys, glob, json
H = os.path.dirname(os.path.abspath(__file__))
R = sys.argv[1] if len(sys.argv) > 1 else os.path.join(H, "results")
R2 = os.path.join(H, "..", "..", "families", "simplified", "results_pr", "summary.csv")
MODELS = os.path.expanduser("~/rtw_work/models")
r2 = {r["model"]: r for r in csv.DictReader(open(R2))}


def g(t, pat, default=0):
    m = re.search(pat, t); return int(m.group(1)) if m else default


def util(p):
    t = open(p).read()
    prims = re.findall(r"\|\s+(\w+)\s+\|\s+(\d+) \|\s+(?:CLB|Register|Others|Block Ram|Arithmetic)\s+\|", t.split("9. Primitives")[-1])
    return dict(lut=g(t, r"\| CLB LUTs\s+\|\s+(\d+)"), lut_logic=g(t, r"\|   LUT as Logic\s+\|\s+(\d+)"), lut_mem=g(t, r"\|   LUT as Memory\s+\|\s+(\d+)"),
                lut_dram=g(t, r"\|     LUT as Distributed RAM\s+\|\s+(\d+)"), lut_srl=g(t, r"\|     LUT as Shift Register\s+\|\s+(\d+)"),
                ff=g(t, r"\| CLB Registers\s+\|\s+(\d+)"), f7=g(t, r"\| F7 Muxes\s+\|\s+(\d+)"), f8=g(t, r"\| F8 Muxes\s+\|\s+(\d+)"),
                carry8=g(t, r"\| CARRY8\s+\|\s+(\d+)"), clbl=g(t, r"\|   CLBL\s+\|\s+(\d+)"), clbm=g(t, r"\|   CLBM\s+\|\s+(\d+)"),
                bram=float(re.search(r"\| Block RAM Tile\s+\|\s+([\d.]+)", t).group(1)) if re.search(r"\| Block RAM Tile", t) else 0, dsp=g(t, r"\| DSPs\s+\|\s+(\d+)"),
                avail_lut=g(t, r"\| CLB LUTs\s+\|\s+\d+ \|\s+\d+ \|\s+\d+ \|\s+(\d+)"), avail_mem=g(t, r"\| LUT as Memory\s+\|\s+\d+ \|\s+\d+ \|\s+\d+ \|\s+(\d+)"),
                avail_clbm=g(t, r"\| CLB \s+\|\s+\d+ \|\s+\d+ \|\s+\d+ \|\s+(\d+)"), prims=";".join(f"{a}:{b}" for a, b in prims))


def slack(p):
    L = open(p).read().split("\n")
    for i, l in enumerate(L):
        if l.strip().startswith("WNS(ns)"):
            v = L[i + 2].split(); return float(v[0]), float(v[4]), float(v[8])
    return None, None, None


def times(p):
    d = {}
    for l in open(p):
        m = re.match(r"TIMING (\w+) (\d+) ms", l)
        if m: d[m.group(1)] = int(m.group(2)) / 1000
    return d


rows = []
for d in sorted(glob.glob(f"{R}/*_*/")):
    n = os.path.basename(d.rstrip("/")); model, impl = n.rsplit("_", 1)
    if not os.path.exists(f"{d}/rw_util.rpt"): continue
    u = util(f"{d}/rw_util.rpt"); wns, whs, wpws = slack(f"{d}/rw_timing.rpt"); tm = times(f"{d}/rw_summary.txt")
    meta = json.load(open(f"{MODELS}/{n}/meta.json")) if os.path.exists(f"{MODELS}/{n}/meta.json") else json.load(open(f"{d}/meta.json"))
    sim = {}
    for l in (open(f"{d}/funcsim.log").read().split("\n") if os.path.exists(f"{d}/funcsim.log") else []):
        m = re.match(r"RESULT (\S+) compared=(\d+) mismatches=(\d+)", l)
        if m: sim[m.group(1)] = f"{m.group(3)}/{m.group(2)}"
    st = {}
    for l in (open(f"{d}/funcsim.log").read().split("\n") if os.path.exists(f"{d}/funcsim.log") else []):
        m = re.match(r"SIMTIME elaborate_s (\d+) run_s (\d+)", l)
        if m: st = dict(sim_elab_s=int(m.group(1)), sim_run_s=int(m.group(2)))
    ramg = ""
    if os.path.exists(f"{d}/rw_vivado.log.gz"):
        import gzip; m = re.search(r"^RAMGROUPS (.*)$", gzip.open(f"{d}/rw_vivado.log.gz", "rt").read(), re.M); ramg = m.group(1) if m else ""
    ref = r2.get(model, {})
    cycles = meta["load_cycles"]
    r = dict(model=model, impl=impl, neurons=meta["neurons"], table_bits=meta["table_bits"],
             lut=u["lut"], lut_logic=u["lut_logic"], lut_mem=u["lut_mem"], lut_dram=u["lut_dram"], lut_srl=u["lut_srl"], ff=u["ff"], f7=u["f7"], f8=u["f8"],
             carry8=u["carry8"], clbl=u["clbl"], clbm=u["clbm"], bram=u["bram"], dsp=u["dsp"], wns=wns, whs=whs,
             t_synth=tm.get("synth"), t_opt=tm.get("opt"), t_place=tm.get("place"), t_route=tm.get("route"), t_phys=tm.get("phys_opt"), prims=u["prims"],
             avail_lut=u["avail_lut"], avail_lut_mem=u["avail_mem"], avail_clb=u["avail_clbm"],
             r2_trained_lut=ref.get("trained_lut"), r2_template_lut=ref.get("template_lut"), r2_wns_trained=ref.get("wns_trained"), r2_wns_template=ref.get("wns_template_patched"),
             r2_template_f7=ref.get("template_f7"), r2_template_f8=ref.get("template_f8"), r2_template_ff=ref.get("template_ff"),
             lut_vs_template=round(u["lut"] / int(ref["template_lut"]), 3) if ref else None, lut_vs_trained=round(u["lut"] / int(ref["trained_lut"]), 3) if ref else None,
             load_cycles=cycles, write_ports=meta.get("P", 1), write_bus_bits=meta.get("write_bus_bits", ""), ram_groups=(ramg if impl == "lutram8" else ""), us_at_300MHz=round(cycles / 300, 2), us_at_period_minus_wns=round(cycles * (3.333 - wns) / 1000, 2) if wns is not None else None,
             bytes_payload=meta["table_bits"] // 8,
             sim_A=sim.get("A_loaded_vs_goldenA"), sim_negctl_AonB=sim.get("A_loaded_vs_goldenB_negctl"), sim_B=sim.get("B_loaded_vs_goldenB"),
             sim_negctl_BonA=sim.get("B_loaded_vs_goldenA_negctl"), **st)
    clk = float(re.search(r"CLK (\S+)", open(f"{d}/env.txt").read()).group(1)) if os.path.exists(f"{d}/env.txt") else 3.333
    if wns is not None:   # inference latency: input register + layers (+ BRAM output registers) at the achieved period,
        per = max(clk - wns, clk - wpws)   # the larger of the setup-limited period and the pulse-width limit (BRAM18 minimum period 1.569 ns)
        r.update(clk_target=clk, wpws=wpws, period_achieved=round(per, 3), infer_cycles=meta["latency"], infer_ns=round(meta["latency"] * per, 2))
    rows.append(r)
w = csv.DictWriter(open(f"{R}/summary.csv", "w", newline=""), fieldnames=list(dict.fromkeys(k for r in rows for k in r)), restval=""); w.writeheader(); w.writerows(rows)
for r in rows: print(r["model"], r["impl"], r["lut"], r["lut_mem"], r["wns"], r["sim_A"], r["sim_B"], r["sim_negctl_AonB"])
