#!/bin/bash
# run_e2.sh <scratch dir with tmpl_t3.bit tmpl_cbt1.bit t3_A.bit t3_V2.bit cbt1_A.bit cbt1_V2.bit {t3,cbt1}_vivdiff{A,V2}.bit patch_V2_{t3,cbt1}.txt> : E2 validation, logs to results/e2_*.log
S=$1; H=$(cd $(dirname $0); pwd); R=$H/../../r2/bitmap/maps; O=$H/../../r0/lutnn; mkdir -p $H/results; cd $H
for t in t3 cbt1; do
  g=gen_openml; [ $t = cbt1 ] && g=gen_cernbox
  for s in A V2; do
    pf=$O/$g/patch_A.txt; [ $s = V2 ] && pf=$S/patch_V2_$t.txt
    L=results/e2_${t}_$s.log
    { echo "== bitdiff.py $t -> $s (default: changed frames only)"; python3.12 bitdiff.py $S/tmpl_$t.bit $R/$t.npz $pf -o $S/${t}_diff$s.bit --pads maps/$t.pads.json --verify $S/${t}_$s.bit --selftest
      echo "== keep-small variant (frame events of unchanged sections kept, as Vivado does)"; python3.12 bitdiff.py $S/tmpl_$t.bit $R/$t.npz $pf -o $S/${t}_diff${s}_keep.bit --pads maps/$t.pads.json --verify $S/${t}_$s.bit --selftest --keep-small
      echo "== check 3 vs Vivado -reference_bitfile"; python3.12 checkdiff.py $S/tmpl_$t.bit $R/$t.npz $S/${t}_diff$s.bit $S/${t}_vivdiff$s.bit
      echo "== sizes"; ls -l $S/${t}_diff$s.bit $S/${t}_diff${s}_keep.bit $S/${t}_vivdiff$s.bit $S/${t}_$s.bit | awk '{print $5, $9}'; } > $L 2>&1
    tail -3 $L | cut -c1-200
  done
done
