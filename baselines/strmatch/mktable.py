#!/usr/bin/env python3.12
"""mktable.py : results/summary.csv, results_clk1/summary.csv -> markdown tables on stdout (pasted into notes.md)."""
import csv, os
H = os.path.dirname(os.path.abspath(__file__))
def rows(p): return list(csv.DictReader(open(p))) if os.path.exists(p) else []
O = {"const": 0, "constbs": 1, "tmpl": 2, "lutram": 3, "bram": 4}
srt = lambda r: (int(r["P"]), O[r["variant"]])
r3, r1 = sorted(rows(f"{H}/results/summary.csv"), key=srt), sorted(rows(f"{H}/results_clk1/summary.csv"), key=srt)
def neg(r, k): return f"{r[k].split('/')[0]} of {r['negctl_expected_mismatches']}" if r.get(k) else "-"
def mm(v): return v.split("/")[0] if v else "-"
print("**Table 1: area, clock, exactness at 3.333 ns target (post-route, OOC, single placement)**\n")
print("| P | Variant | LUT | FF | BRAM18 | WNS (ns) | Period (ns) / MHz | Gbit/s | Latency (cycles) | Mismatches A / B (vs golden) | Neg. control mismatches (expected) |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for r in r3:
    a, b = mm(r.get("sim_A")), mm(r.get("sim_B"))
    n = neg(r, "sim_A_negctl")
    print(f"| {r['P']} | {r['variant']} | {int(r['lut']):,} | {int(r['ff']):,} | {r['bram18']} | {float(r['wns']):+.3f} | {r['period_ns']} / {r['fmax_MHz']} | {r['gbps']} | {r['latency_cycles']} | {a} / {b} | {n} |")
print("\n**Table 2: same builds at 1.0 ns target (build only, no simulation; period = max(target - WNS, target - WPWS))**\n")
print("| P | Variant | LUT | FF | BRAM18 | WNS (ns) | WPWS (ns) | Period (ns) / MHz | Gbit/s |")
print("|---|---|---|---|---|---|---|---|---|")
for r in r1:
    print(f"| {r['P']} | {r['variant']} | {int(r['lut']):,} | {int(r['ff']):,} | {r['bram18']} | {float(r['wns']):+.3f} | {float(r['wpws']):+.3f} | {r['period_ns']} / {r['fmax_MHz']} | {r['gbps']} |")
print("\n**Table 3: update cost** (3.333 ns target builds; cycles at 300 MHz = 3.333 ns)\n")
print("| P | Variant | Changed signature | All 64 signatures | Measured (this study) |")
print("|---|---|---|---|---|")
for r in r3:
    P, v = int(r["P"]), r["variant"]
    if v.startswith("const"):
        print(f"| {P} | {v} | full rebuild | full rebuild | synthesis to phys_opt {float(r['t_total_s']):.0f} s ({float(r['t_total_s'])/60:.1f} min), no bitstream generation (lower bound) |")
    elif v == "tmpl":
        print(f"| {P} | tmpl | {22*P:,} LUT INITs | {1408*P:,} LUT INITs | Vivado open checkpoint {float(r['t_open_ckpt_s']):.0f} s, `set_property INIT` on all {1408*P:,} cells {float(r['t_set_init_A_s']):.1f} s / {float(r['t_set_init_B_s']):.1f} s (A / B); routes and placement identical |")
    elif v == "lutram":
        c, f = int(r["cycles_per_sig_max"]), int(r["load_cycles"])
        print(f"| {P} | lutram | <= {c} cycles ({c*3.333/1000:.2f} us) | {f:,} cycles ({f*3.333/1000:.1f} us) | cycle counts from the generator; funcsim loads A then B through the port |")
    else:
        c = int(r["load_cycles"])
        print(f"| {P} | bram | {c:,} cycles ({c*3.333/1000:.1f} us) general table, 30 cycles equality-only | {c:,} cycles ({c*3.333/1000:.1f} us) | cycle counts from the generator |")
