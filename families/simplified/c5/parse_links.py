#!/usr/bin/env python3
"""parse_links.py res_dir -> markdown tables: wall time, load, phase times (from the Vivado logs) per link"""
import re, sys, glob, os
R = sys.argv[1]
def hms(s): h, m, x = s.split(":"); return int(h) * 3600 + int(m) * 60 + float(x)
rows = []
for tag in ("t1", "o1", "t2", "o2"):
    p = f"{R}/time_{tag}.txt"
    if not os.path.exists(p): continue
    t = open(p).read()
    st = int(re.search(r"START (\d+)", t).group(1)); m = re.search(r"END (\d+) (\d+)", t)
    wall = (int(m.group(2)) - st) if m else None
    ups = re.findall(r"load average: ([\d.]+)", t)
    ph = {}
    pf = f"{R}/phases_{tag}.txt"
    if os.path.exists(pf):
        for l in open(pf):
            mm = re.match(r"(\w+): Time \(s\): cpu = [\d:.]+ ; elapsed = ([\d:.]+)", l)
            if mm and mm.group(1) in ("link_design", "opt_design", "place_design", "phys_opt_design", "route_design", "write_bitstream"):
                ph[mm.group(1)] = ph.get(mm.group(1), 0) + hms(mm.group(2))
    # v++ internal synthesis time of the kernel IP: from the vpl log if present
    node = re.search(r"NODE (\S+)", t).group(1); exitc = m.group(1) if m else "?"
    rows.append((tag, node, re.search(r"START \d+ (.*)", t).group(1), ups[0] if ups else "", ups[-1] if len(ups) > 1 else "", wall, exitc, ph))
f = lambda s: "" if s is None else f"{int(s)//3600}:{int(s)%3600//60:02d}:{int(s)%60:02d}"
print("| link | design | node | start | load at start | load at end | v++ wall time | exit |"); print("|---|---|---|---|---|---|---|---|")
for tag, node, start, l0, l1, wall, ex, ph in rows:
    print(f"| {tag} | {'template (Brand, 781 locked LUT6)' if tag[0]=='t' else 'traditional (model A, original RTL)'} | {node} | {start} | {l0} | {l1} | {f(wall)} ({(wall or 0)/60:.1f} min) | {ex} |")
print()
print("| link | link_design s | opt_design s | place_design s | phys_opt_design s | route_design s | write_bitstream s |"); print("|---|---|---|---|---|---|---|")
for tag, node, start, l0, l1, wall, ex, ph in rows:
    print(f"| {tag} | " + " | ".join(f"{ph.get(k, 0):.0f}" for k in ("link_design", "opt_design", "place_design", "phys_opt_design", "route_design", "write_bitstream")) + " |")
ul = glob.glob(f"{R}/uptime_*.log")
if ul:
    ld = [float(re.search(r"load average: ([\d.]+)", l).group(1)) for l in open(ul[0]) if "load average" in l]
    print(f"\nuptime samples (every 5 min): n={len(ld)}, 1-min load mean {sum(ld)/len(ld):.2f}, max {max(ld):.2f}, min {min(ld):.2f}")
