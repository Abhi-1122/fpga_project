#!/bin/bash
# timing.sh <workdir>: median-of-5 wall times (s) for byteman (partial output) and bitpatch.py (with and without read-back check)
W=$1; R=$(cd "$(dirname "$0")/../.." && pwd); PY=/usr/bin/python3.12
t() { local s=$(date +%s.%N); "$@" >/dev/null 2>&1; local e=$(date +%s.%N); echo "$e - $s" | bc -l; }
med() { sort -n | sed -n 3p; }
cd $W
echo "host: $(hostname) load: $(cut -d' ' -f1-3 /proc/loadavg)"
for name in "byteman load+2923 word edits+partial out (0:18 120:29)" ; do
  for i in 1 2 3 4 5; do t ./byteman XUSP -w -i tmpl_t3.bit -stdin < run_part.stdin; done | tee /tmp/bt_t1 | tr '\n' ' '; echo; echo "$name median: $(med < /tmp/bt_t1)"
done
for i in 1 2 3 4 5; do t ./byteman XUSP -w -i tmpl_t3.bit -stdin < run_full.stdin; done | tee /tmp/bt_t2 | tr '\n' ' '; echo; echo "byteman load+2923 word edits+FULL out median: $(med < /tmp/bt_t2)"
for i in 1 2 3 4 5; do t $PY -B $R/bitpatch/bitpatch.py ../bits/tmpl_t3.bit $R/bitpatch/maps/t3.npz $R/template/gen_openml/patch_A.txt -o /tmp/bt_bp.bit --no-verify; done | tee /tmp/bt_t3 | tr '\n' ' '; echo; echo "bitpatch --no-verify median: $(med < /tmp/bt_t3)"
for i in 1 2 3 4 5; do t $PY -B $R/bitpatch/bitpatch.py ../bits/tmpl_t3.bit $R/bitpatch/maps/t3.npz $R/template/gen_openml/patch_A.txt -o /tmp/bt_bp.bit; done | tee /tmp/bt_t4 | tr '\n' ' '; echo; echo "bitpatch with read-back median: $(med < /tmp/bt_t4)"
for i in 1 2 3 4 5; do t $PY -B $R/baselines/byteman/mk_byteman_cmds.py tmpl_t3.bit $R/bitpatch/maps/t3.npz $R/template/gen_openml/patch_A.txt ../bits/bp_t3A.bit bm_tmpl_full.bit bm_tmpl_full.bitasm /tmp/bt_cm; done | tee /tmp/bt_t5 | tr '\n' ' '; echo; echo "mk_byteman_cmds.py (glue: commands from map + bitpatch A) median: $(med < /tmp/bt_t5)"
