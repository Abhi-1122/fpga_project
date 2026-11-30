#!/usr/bin/env python3.12
"""collect.py [results dir] : results/<variant>_P<k>/{rw_util.rpt, rw_timing.rpt, rw_summary.txt, funcsim*.log, pa_summary.txt, check_patch.txt, meta.json} -> <dir>/summary.csv
(parsing as in baselines/lutram_cfglut5/collect.py; achieved period = max(target - WNS, target - WPWS))."""
import os, re, csv, sys, glob, json
H = os.path.dirname(os.path.abspath(__file__))
R = sys.argv[1] if len(sys.argv) > 1 else os.path.join(H, "results")


def g(t, pat, default=0):
    m = re.search(pat, t); return int(m.group(1)) if m else default


def util(p):
    t = open(p).read()
    return dict(lut=g(t, r"\| CLB LUTs\s+\|\s+(\d+)"), lut_logic=g(t, r"\|   LUT as Logic\s+\|\s+(\d+)"), lut_mem=g(t, r"\|   LUT as Memory\s+\|\s+(\d+)"),
                ff=g(t, r"\| CLB Registers\s+\|\s+(\d+)"), f7=g(t, r"\| F7 Muxes\s+\|\s+(\d+)"), f8=g(t, r"\| F8 Muxes\s+\|\s+(\d+)"),
                bram18=int(2 * float(re.search(r"\| Block RAM Tile\s+\|\s+([\d.]+)", t).group(1))), dsp=g(t, r"\| DSPs\s+\|\s+(\d+)"),
                avail_lut=g(t, r"\| CLB LUTs\s+\|\s+\d+ \|\s+\d+ \|\s+\d+ \|\s+(\d+)"))


def slack(p):
    L = open(p).read().split("\n")
    for i, l in enumerate(L):
        if l.strip().startswith("WNS(ns)"):
            v = L[i + 2].split(); return float(v[0]), float(v[4]), float(v[8])
    return None, None, None


def results(p):
    d = {}
    if os.path.exists(p):
        for l in open(p):
            m = re.match(r"RESULT (\S+) compared=(\d+) mismatches=(\d+)", l)
            if m: d[m.group(1)] = f"{m.group(3)}/{m.group(2)}"
    return d


def times(p):
    d = {}
    for l in open(p):
        m = re.match(r"TIMING (\w+) (\d+) ms", l)
        if m: d[m.group(1)] = int(m.group(2)) / 1000
    return d


rows = []
for d in sorted(glob.glob(f"{R}/*_P*/")):
    n = os.path.basename(d.rstrip("/"))
    if not re.fullmatch(r"\w+_P\d+", n) or not os.path.exists(f"{d}/rw_timing.rpt"): continue
    var, P = n.rsplit("_P", 1)
    u = util(f"{d}/rw_util.rpt"); wns, whs, wpws = slack(f"{d}/rw_timing.rpt"); tm = times(f"{d}/rw_summary.txt")
    meta = json.load(open(f"{d}/meta.json"))
    clk = float(re.search(r"CLK (\S+)", open(f"{d}/env.txt").read()).group(1))
    per = max(clk - wns, clk - wpws)
    r = dict(variant=var, P=int(P), clk_target=clk, **u, wns=wns, whs=whs, wpws=wpws, period_ns=round(per, 3), fmax_MHz=round(1000 / per, 1),
             latency_cycles=meta["latency"], latency_ns=round(meta["latency"] * per, 2), gbps=round(8 * int(P) / per, 1),
             t_synth_s=tm.get("synth"), t_opt_s=tm.get("opt"), t_place_s=tm.get("place"), t_route_s=tm.get("route"), t_physopt_s=tm.get("phys_opt"), t_total_s=tm.get("total_synth_to_phys_opt"))
    if var == "tmpl":
        r.update(inits_per_sig=meta["inits_per_signature"], inits_full=meta["inits_full"])
        for t in "RAB": r[f"sim_{t}"] = results(f"{d}/funcsim_{t}.log")  # filled below
        sR, sA, sB = (results(f"{d}/funcsim_{t}.log") for t in "RAB")
        r.update(sim_R=sR.get("netlist_vs_E1"), sim_R_negctl=sR.get("netlist_vs_E2_negctl"), sim_A=sA.get("netlist_vs_E1"), sim_A_negctl=sA.get("netlist_vs_E2_negctl"),
                 sim_B=sB.get("netlist_vs_E1"), sim_B_negctl=sB.get("netlist_vs_E2_negctl"))
        if os.path.exists(f"{d}/pa_summary.txt"):
            pa = open(f"{d}/pa_summary.txt").read(); tp = times(f"{d}/pa_summary.txt")
            r.update(wns_before_patch=re.search(r"WNS_BEFORE_PATCH (\S+)", pa).group(1), wns_after_A=re.search(r"WNS_AFTER_A (\S+)", pa).group(1), wns_after_B=re.search(r"WNS_AFTER_B (\S+)", pa).group(1),
                     readback=";".join(re.findall(r"READBACK \w cells=\d+ mismatches=\d+", pa)), t_open_ckpt_s=tm.get("x") or tp.get("open_checkpoint"), t_set_init_A_s=tp.get("patch_set_INIT_A"), t_set_init_B_s=tp.get("patch_set_INIT_B"))
        if os.path.exists(f"{d}/check_patch.txt"): r["check_patch"] = ";".join(l.strip() for l in open(f"{d}/check_patch.txt") if "IDENTICAL" in l or "DIFFER" in l)
    else:
        s = results(f"{d}/funcsim.log"); k = list(s)
        if var.startswith("const"):
            r.update(sim_A=s.get("netlist_vs_E1"), sim_A_negctl=s.get("netlist_vs_E2_negctl"))
        else:
            r.update(sim_A=s.get("A_loaded_vs_goldenA"), sim_A_negctl=s.get("A_loaded_vs_goldenB_negctl"), sim_B=s.get("B_loaded_vs_goldenB"), sim_B_negctl=s.get("B_loaded_vs_goldenA_negctl"),
                     load_cycles=meta["load_cycles"], cycles_per_sig_max=meta["cycles_per_signature_max"])
    r["negctl_expected_mismatches"] = meta["cycles_AB_differ"]
    rows.append(r)
rows = [{k: v for k, v in r.items() if not isinstance(v, dict)} for r in rows]
w = csv.DictWriter(open(f"{R}/summary.csv", "w", newline=""), fieldnames=list(dict.fromkeys(k for r in rows for k in r)), restval=""); w.writeheader(); w.writerows(rows)
for r in rows: print(r["variant"], r["P"], r["lut"], r["ff"], r["bram18"], r["wns"], r["period_ns"], r.get("sim_A"), r.get("sim_B"), r.get("sim_A_negctl"))
