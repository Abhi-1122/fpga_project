| link | design | node | load at start | load at end | v++ wall time | exit |
|---|---|---|---|---|---|---|
| Lt1 | L template (random Brand, 45,632 locked LUT6) | node01.local | 6.75 | 9.49 | 1:23:43 (83.7 min) | 0 |
| Ltr | trained L (traditional, neuron_rom RTL) | node01.local | 15.89 | 17.36 | 1:29:05 (89.1 min) | 0 |
| Lt2 | L template (random Brand, 45,632 locked LUT6) | node01.local | 17.36 | 12.92 | 1:23:09 (83.2 min) | 0 |

| link | link_design s | opt_design s | place_design s | phys_opt_design s | route_design s | write_bitstream s |
|---|---|---|---|---|---|---|
| Lt1 | 359 | 102 | 1297 | 45 | 605 | 419 |
| Ltr | 335 | 96 | 1236 | 43 | 597 | 414 |
| Lt2 | 355 | 104 | 1272 | 44 | 609 | 415 |

uptime samples uptime_114394.log (every 5 min): n=35, 1-min load mean 29.02, max 77.54, min 11.27
