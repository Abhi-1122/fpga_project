#!/usr/bin/env python3
"""parse_link_pair.py <res_pair dir> : wall time, load and per-phase times of the E5.9 links (Lt1 = first template link, Ltr = traditional trained-L link, Lt2 = second template link).
Phase times are summed from the 'elapsed' field of the Vivado runme.log lines (as families/simplified/c5/parse_links.py)."""
import re, sys, os, glob
R = sys.argv[1]
def hms(s): h, m, x = s.split(':'); return int(h) * 3600 + int(m) * 60 + float(x)
PH = ('link_design', 'opt_design', 'place_design', 'phys_opt_design', 'route_design', 'write_bitstream')
rows = []
for tag in ('Lt1', 'Ltr', 'Lt2'):
    p = '%s/time_%s.txt' % (R, tag)
    if not os.path.exists(p): continue
    t = open(p).read(); st = int(re.search(r'START (\d+)', t).group(1)); m = re.search(r'END (\d+) (\d+)', t)
    wall = int(m.group(2)) - st if m else None
    ups = re.findall(r'load average: ([\d.]+)', t)
    ph = {}
    pf = '%s/phases_%s.txt' % (R, tag)
    if os.path.exists(pf):
        for l in open(pf):
            mm = re.match(r'(\w+): Time \(s\): cpu = [\d:.]+ ; elapsed = ([\d:.]+)', l)
            if mm and mm.group(1) in PH: ph[mm.group(1)] = ph.get(mm.group(1), 0) + hms(mm.group(2))
    rows.append((tag, re.search(r'NODE (\S+)', t).group(1), ups[0] if ups else '', ups[-1] if len(ups) > 1 else '', wall, m.group(1) if m else '?', ph))
f = lambda s: '' if s is None else '%d:%02d:%02d (%.1f min)' % (s // 3600, s % 3600 // 60, s % 60, s / 60)
print('| link | design | node | load at start | load at end | v++ wall time | exit |'); print('|---|---|---|---|---|---|---|')
for tag, node, l0, l1, wall, ex, ph in rows:
    print('| %s | %s | %s | %s | %s | %s | %s |' % (tag, 'trained L (traditional, neuron_rom RTL)' if tag == 'Ltr' else 'L template (random Brand, 45,632 locked LUT6)', node, l0, l1, f(wall), ex))
print(); print('| link | ' + ' | '.join(k + ' s' for k in PH) + ' |'); print('|---|' + '---|' * len(PH))
for tag, node, l0, l1, wall, ex, ph in rows: print('| %s | ' % tag + ' | '.join('%.0f' % ph.get(k, 0) for k in PH) + ' |')
ul = glob.glob('%s/uptime_*.log' % R)
for u in ul:
    ld = [float(re.search(r'load average: ([\d.]+)', l).group(1)) for l in open(u) if 'load average' in l]
    print('\nuptime samples %s (every 5 min): n=%d, 1-min load mean %.2f, max %.2f, min %.2f' % (os.path.basename(u), len(ld), sum(ld) / len(ld), max(ld), min(ld)))
