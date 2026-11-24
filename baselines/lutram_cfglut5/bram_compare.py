#!/usr/bin/env python3
"""bram_compare.py: block-RAM tables against the template, from results/summary.csv and results_clk1/summary.csv (collect.py output)
and the template builds of families/simplified (results_pr at 3.333 ns, results_clk1 at 1.0 ns) -> results/bram_compare.csv.
Inference latency = cycles x achieved period; the template has the same cycle count as `bram` (one register per layer),
`bram2` adds the BRAM output register (one cycle per layer). Achieved period = max(target - WNS, target - WPWS)."""
import csv, os
H = os.path.dirname(os.path.abspath(__file__)); F = os.path.join(H, "..", "..", "families", "simplified")


def rows(p): return {(r["model"], r["impl"]): r for r in csv.DictReader(open(p))} if os.path.exists(p) else {}


def slack(p):
    L = open(p).read().split("\n")
    for i, l in enumerate(L):
        if l.strip().startswith("WNS(ns)"):
            v = L[i + 2].split(); return float(v[0]), float(v[8])


r3, r1 = rows(f"{H}/results/summary.csv"), rows(f"{H}/results_clk1/summary.csv")
pr = {r["model"]: r for r in csv.DictReader(open(f"{F}/results_pr/summary.csv"))}
out = []
for (m, i), r in sorted(r3.items()) + sorted(r1.items()):
    if i not in ("bram", "bram2", "lutram8"): continue
    clk = float(r["clk_target"])
    if clk > 2 and m == "L":   # L template reference build (same OOC flow, results/Ltmpl_ref)
        tw, tp = slack(f"{H}/results/Ltmpl_ref/tp_timing.rpt"); tper = max(clk - tw, clk - tp); tlut = 48484
    elif clk > 2:   # 3.333 ns: template WNS from results_pr (patched template), pulse width not limiting at this target
        t = pr.get(m) or {}; tw = float(t["wns_template_patched"]) if t else None; tper = clk - tw if t else None; tlut = t.get("template_lut")
    else:
        tw, tp = slack(f"{F}/results_clk1/{m}/pa_timing.rpt"); tper = max(clk - tw, clk - tp); tlut = None
    base = int((r1 if clk < 2 else r3).get((m, "bram"), r)["infer_cycles"]) if (m, "bram") in (r1 if clk < 2 else r3) else None
    out.append(dict(model=m, impl=i, clk_target=clk, bram18=int(float(r["bram"]) * 2), lut=r["lut"], template_lut=tlut, wns=r["wns"], wpws=r["wpws"],
                    period_ns=r["period_achieved"], cycles=r["infer_cycles"], latency_ns=r["infer_ns"],
                    template_period_ns=round(tper, 3) if tper else None, template_cycles=base,
                    template_latency_ns=round(base * tper, 2) if (tper and base) else None,
                    latency_ratio=round(float(r["infer_ns"]) / (base * tper), 2) if (tper and base) else None,
                    funcsim_A=r.get("sim_A"), funcsim_B=r.get("sim_B"), negctl=r.get("sim_negctl_AonB")))
w = csv.DictWriter(open(f"{H}/results/bram_compare.csv", "w", newline=""), fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
for o in out: print(*o.values(), sep=",")
