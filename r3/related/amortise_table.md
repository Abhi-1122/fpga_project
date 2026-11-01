| Strategy | N = 1 | N = 10 | N = 100 | N = 1000 | Break-even N vs traditional |
|---|---|---|---|---|---|
| traditional | 49.7 min | 8.28 h | 82.82 h | 828.19 h | - |
| template+map+bitpatch | 3.17 h | 3.18 h | 3.35 h | 5.01 h | 4 |
| template+Vivado patch (extra) | 62.1 min | 2.36 h | 15.56 h | 147.60 h | 2 |
| template+LUTRAM write | pending D | pending D | pending D | pending D | pending D |

| Input | Value | Source |
|---|---|---|
| link_trad_s | 2978.0 | r2/rq1/RESULTS.md:168,170 (0:49:41, 0:49:35; mean) |
| link_tmpl_s | 3199.0 | r2/rq1/RESULTS.md:167,169 (0:53:35, 0:53:03; mean) |
| map_s | 8191.0 | r2/bitmap/RESULTS.md:146 (session_total 8,191 s; includes the difference-bitstream test) |
| patch_s | 3.165 | r2/bitmap/RESULTS.md:135 (3.165 s, read-back check on) |
| load_s | 3.4732 | r2/bitmap/RESULTS.md:167 (3,473.2 ms); added to every strategy |
| vivado_patch_s | 524.7 | r1/hw/RESULTS.md:49 (524.7 s) |
| lutram_link_s | pending D | pending D |
| lutram_write_s | pending D | pending D |
